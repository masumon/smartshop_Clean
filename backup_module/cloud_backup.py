"""Cloud backup upload (Step 10) -- S3-compatible, stdlib SigV4.

Uploads a local backup file (created by backup_module.backup) to the
owner's own S3-compatible bucket (AWS S3, Cloudflare R2, MinIO, ...).
Signing is AWS Signature Version 4 implemented with hashlib/hmac --
no boto3 dependency for the EXE.

Owner configuration (environment; nothing hard-coded):
    CLOUD_BACKUP_BUCKET / AWS_S3_BUCKET
    AWS_ACCESS_KEY_ID
    AWS_SECRET_ACCESS_KEY
    AWS_REGION / CLOUD_REGION          default ap-south-1
    CLOUD_BACKUP_ENDPOINT              S3-compatible endpoint override,
                                       e.g. https://<acct>.r2.cloudflarestorage.com
    CLOUD_BACKUP_PREFIX                object key prefix, default smartshop-backups/

Without bucket+keys every call returns ``connection_pending`` and the
local backup remains the only copy (stated plainly, never implied
uploaded). When configured but offline, the upload is queued
(``status='queued'``) with only the file path -- no credentials in the
queue -- and drained by the external queue when back online.
"""
import hashlib
import hmac
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from notification_module.external_core import (
    ExternalNetworkError, env, error_result, http_request, invalid_result,
    pending, provider_error_detail, queued_result)
from notification_module import external_queue


def _sign(key, message):
    return hmac.new(key, message.encode('utf-8'), hashlib.sha256).digest()


class CloudBackupUploader:
    def __init__(self, transport=None, queue_db_path=None):
        self.transport = transport or http_request
        self.queue_db_path = queue_db_path
        self.bucket = env('CLOUD_BACKUP_BUCKET', 'AWS_S3_BUCKET',
                          'CLOUD_BUCKET_NAME')
        self.access_key = env('AWS_ACCESS_KEY_ID')
        self.secret_key = env('AWS_SECRET_ACCESS_KEY')
        self.region = env('AWS_REGION', 'CLOUD_REGION', default='ap-south-1')
        self.endpoint = env('CLOUD_BACKUP_ENDPOINT').rstrip('/')
        self.prefix = env('CLOUD_BACKUP_PREFIX',
                          default='smartshop-backups/').lstrip('/')

    def missing_config(self):
        required = [('CLOUD_BACKUP_BUCKET', self.bucket),
                    ('AWS_ACCESS_KEY_ID', self.access_key),
                    ('AWS_SECRET_ACCESS_KEY', self.secret_key)]
        return [name for name, value in required if not value]

    def is_configured(self):
        return not self.missing_config()

    @property
    def enabled(self):
        return self.is_configured()

    def _object_url(self, object_key):
        quoted_key = quote(object_key, safe='/')
        if self.endpoint:
            return f'{self.endpoint}/{self.bucket}/{quoted_key}', \
                self.endpoint.split('://', 1)[-1]
        host = f'{self.bucket}.s3.{self.region}.amazonaws.com'
        return f'https://{host}/{quoted_key}', host

    def _signed_headers(self, method, object_key, payload_hash, host,
                        content_length=None):
        now = datetime.now(timezone.utc)
        amz_date = now.strftime('%Y%m%dT%H%M%SZ')
        date_stamp = now.strftime('%Y%m%d')
        canonical_uri = '/' + quote(object_key, safe='/')
        if self.endpoint:  # path-style: bucket is part of the path
            canonical_uri = f'/{self.bucket}' + canonical_uri
        headers = {'host': host, 'x-amz-content-sha256': payload_hash,
                   'x-amz-date': amz_date}
        if content_length is not None:
            headers['content-length'] = str(content_length)
        signed_headers = ';'.join(sorted(headers))
        canonical_headers = ''.join(
            f'{name}:{headers[name].strip()}\n' for name in sorted(headers))
        canonical_request = '\n'.join([
            method, canonical_uri, '', canonical_headers, signed_headers,
            payload_hash])
        scope = f'{date_stamp}/{self.region}/s3/aws4_request'
        string_to_sign = '\n'.join([
            'AWS4-HMAC-SHA256', amz_date, scope,
            hashlib.sha256(canonical_request.encode()).hexdigest()])
        k_date = _sign(('AWS4' + self.secret_key).encode(), date_stamp)
        k_region = _sign(k_date, self.region)
        k_service = _sign(k_region, 's3')
        k_signing = _sign(k_service, 'aws4_request')
        signature = hmac.new(k_signing, string_to_sign.encode(),
                             hashlib.sha256).hexdigest()
        headers['Authorization'] = (
            f'AWS4-HMAC-SHA256 Credential={self.access_key}/{scope}, '
            f'SignedHeaders={signed_headers}, Signature={signature}')
        return headers

    def upload_backup(self, file_path, object_key=None,
                      queue_if_offline=True):
        path = Path(file_path)
        if not path.is_file():
            return invalid_result(f'Backup file not found: {file_path}')
        if not self.is_configured():
            return pending('Cloud backup', self.missing_config())
        key = object_key or f'{self.prefix}{path.name}'
        data = path.read_bytes()
        payload_hash = hashlib.sha256(data).hexdigest()
        url, host = self._object_url(key)
        headers = self._signed_headers('PUT', key, payload_hash, host,
                                       content_length=len(data))
        try:
            status, body = self.transport('PUT', url, headers=headers,
                                          raw_body=data)
        except ExternalNetworkError:
            if not queue_if_offline:
                return error_result('Cloud backup', 'network unreachable')
            queue_id = external_queue.enqueue(
                'cloud_backup_upload',
                {'file_path': str(path), 'object_key': key},
                idempotency_key=f'cloud_backup_upload:{key}:{payload_hash}',
                db_path=self.queue_db_path)
            return queued_result('Cloud backup upload', queue_id)
        if status in (200, 201, 204):
            return {'success': True, 'status': 'ok', 'bucket': self.bucket,
                    'object_key': key, 'size_bytes': len(data),
                    'sha256': payload_hash,
                    'message': 'Backup uploaded to cloud bucket'}
        return error_result('Cloud backup upload',
                            provider_error_detail(body), status)

    def verify_upload(self, object_key):
        """HEAD the object; success only if the bucket confirms it."""
        if not self.is_configured():
            return pending('Cloud backup', self.missing_config())
        empty_hash = hashlib.sha256(b'').hexdigest()
        url, host = self._object_url(object_key)
        headers = self._signed_headers('HEAD', object_key, empty_hash, host)
        try:
            status, body = self.transport('HEAD', url, headers=headers)
        except ExternalNetworkError as exc:
            return error_result('Cloud backup verify',
                                f'network unreachable: {exc}')
        if status == 200:
            return {'success': True, 'status': 'ok',
                    'object_key': object_key,
                    'message': 'Cloud backup object exists'}
        return {'success': False,
                'status': 'not_found' if status == 404 else 'error',
                'object_key': object_key, 'http_status': status,
                'message': f'Cloud backup object check: HTTP {status}'}
