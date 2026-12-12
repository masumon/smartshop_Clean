"""Nagad merchant checkout client (Step 10).

Real Nagad flow (RSA-encrypted ``sensitiveData`` + SHA256withRSA
signature, per Nagad merchant integration docs):
  1. initialize  POST {base}/api/dfs/checkout/initialize/{merchantId}/{orderId}
                 sensitiveData = RSA-encrypt(JSON{merchantId, datetime,
                 orderId, challenge}) with Nagad's PG public key;
                 signature = sign(that JSON) with merchant private key.
                 Response sensitiveData (encrypted to the merchant) is
                 decrypted locally -> {paymentReferenceId, challenge}.
  2. complete    POST {base}/api/dfs/checkout/complete/{paymentReferenceId}
                 sensitiveData = encrypt(JSON{merchantId, orderId,
                 currencyCode:'050', amount, challenge}) -> {callBackUrl}
                 (customer approves on Nagad's page).
  3. verify      GET  {base}/api/dfs/verify/payment/{paymentReferenceId}

RSA is implemented with the stdlib only (pow() + a minimal DER reader,
PKCS#1 v1.5) so the EXE needs no extra dependency. Keys are the owner's,
supplied via environment -- never hard-coded, never logged:
    NAGAD_MERCHANT_ID
    NAGAD_MERCHANT_NUMBER     merchant account number (accountNumber)
    NAGAD_PUBLIC_KEY          Nagad PG public key PEM (or *_PATH file)
    NAGAD_PRIVATE_KEY         merchant private key PEM (or *_PATH file)
    NAGAD_MODE=sandbox|live   (default sandbox)
    NAGAD_API_URL             explicit base URL override

Sandbox base: http://sandbox.mynagad.com:10080/remote-payment-gateway-1.0
Live base:    https://api.mynagad.com
Without merchant ID + both keys every call returns
``connection_pending``. Network failure on create returns
``status='unknown'`` and is never auto-replayed.
"""
import base64
import hashlib
import json
import os
import secrets
from datetime import datetime

from notification_module.external_core import (
    ExternalNetworkError, env, error_result, http_request, invalid_result,
    pending, provider_error_detail, unknown_result, valid_amount)

SANDBOX_BASE = 'http://sandbox.mynagad.com:10080/remote-payment-gateway-1.0'
LIVE_BASE = 'https://api.mynagad.com'
_SHA256_DIGEST_INFO = bytes.fromhex('3031300d060960864801650304020105000420')


# --------------------------------------------------------------------------
# Minimal DER / RSA (PKCS#1 v1.5), stdlib only.
# --------------------------------------------------------------------------
def _read_tlv(data, offset):
    tag = data[offset]
    offset += 1
    length = data[offset]
    offset += 1
    if length & 0x80:
        count = length & 0x7F
        length = int.from_bytes(data[offset:offset + count], 'big')
        offset += count
    return tag, data[offset:offset + length], offset + length


def _sequence_ints(data):
    """Integers of a DER SEQUENCE (skipping nested non-integer items)."""
    tag, body, _ = _read_tlv(data, 0)
    if tag != 0x30:
        raise ValueError('expected DER SEQUENCE')
    ints, offset = [], 0
    while offset < len(body):
        item_tag, item, offset = _read_tlv(body, offset)
        if item_tag == 0x02:
            ints.append(int.from_bytes(item, 'big'))
    return ints


def _pem_to_der(pem_text):
    lines = [line.strip() for line in str(pem_text).splitlines()
             if line.strip() and '-----' not in line]
    return base64.b64decode(''.join(lines))


def parse_public_key(pem_text):
    """(n, e) from SPKI 'PUBLIC KEY' or PKCS#1 'RSA PUBLIC KEY' PEM."""
    der = _pem_to_der(pem_text)
    tag, body, _ = _read_tlv(der, 0)
    offset = 0
    first_tag, _first, offset = _read_tlv(body, offset)
    if first_tag == 0x30:  # SPKI: algorithm SEQUENCE then BIT STRING
        bit_tag, bit_string, _ = _read_tlv(body, offset)
        if bit_tag != 0x03:
            raise ValueError('invalid public key')
        ints = _sequence_ints(bit_string[1:])  # skip unused-bits byte
    else:  # PKCS#1: SEQUENCE of n, e directly
        ints = _sequence_ints(der)
    if len(ints) < 2:
        raise ValueError('invalid public key')
    return ints[0], ints[1]


def parse_private_key(pem_text):
    """(n, d) from PKCS#8 'PRIVATE KEY' or PKCS#1 'RSA PRIVATE KEY' PEM."""
    der = _pem_to_der(pem_text)
    tag, body, _ = _read_tlv(der, 0)
    offset = 0
    _ver_tag, _ver, offset = _read_tlv(body, offset)
    next_tag, next_body, _ = _read_tlv(body, offset)
    if next_tag == 0x30:  # PKCS#8: algorithm SEQUENCE, then OCTET STRING
        _alg_tag, _alg, offset = _read_tlv(body, offset)
        oct_tag, octets, _ = _read_tlv(body, offset)
        if oct_tag != 0x04:
            raise ValueError('invalid private key')
        ints = _sequence_ints(octets)
    else:  # PKCS#1 directly: version, n, e, d, ...
        ints = _sequence_ints(der)
    if len(ints) < 4:
        raise ValueError('invalid private key')
    return ints[1], ints[3]  # n, d


def _key_bytes(n):
    return (n.bit_length() + 7) // 8


def rsa_encrypt(public_key, plaintext_bytes):
    n, e = public_key
    size = _key_bytes(n)
    if len(plaintext_bytes) > size - 11:
        raise ValueError('plaintext too long for RSA key')
    padding = b''
    while len(padding) < size - len(plaintext_bytes) - 3:
        chunk = secrets.token_bytes(size)
        padding += bytes(b for b in chunk if b != 0)
    padding = padding[:size - len(plaintext_bytes) - 3]
    block = b'\x00\x02' + padding + b'\x00' + plaintext_bytes
    return pow(int.from_bytes(block, 'big'), e, n).to_bytes(size, 'big')


def rsa_decrypt(private_key, ciphertext_bytes):
    n, d = private_key
    size = _key_bytes(n)
    block = pow(int.from_bytes(ciphertext_bytes, 'big'), d, n) \
        .to_bytes(size, 'big')
    if not block.startswith(b'\x00\x02'):
        raise ValueError('invalid RSA padding')
    separator = block.index(b'\x00', 2)
    return block[separator + 1:]


def rsa_sign_sha256(private_key, message_bytes):
    n, d = private_key
    size = _key_bytes(n)
    digest_info = _SHA256_DIGEST_INFO + hashlib.sha256(message_bytes).digest()
    block = b'\x00\x01' + b'\xff' * (size - len(digest_info) - 3) \
        + b'\x00' + digest_info
    return pow(int.from_bytes(block, 'big'), d, n).to_bytes(size, 'big')


def _load_key(env_name):
    """PEM text from env var (\\n escapes allowed) or <name>_PATH file."""
    value = env(env_name)
    if value:
        return value.replace('\\n', '\n')
    path = env(env_name + '_PATH')
    if path and os.path.isfile(path):
        with open(path, 'r', encoding='utf-8') as handle:
            return handle.read()
    return ''


class NagadPayment:
    def __init__(self, transport=None):
        self.transport = transport or http_request
        self.merchant_id = env('NAGAD_MERCHANT_ID')
        self.merchant_number = env('NAGAD_MERCHANT_NUMBER')
        self.public_key_pem = _load_key('NAGAD_PUBLIC_KEY')
        self.private_key_pem = _load_key('NAGAD_PRIVATE_KEY')
        self.mode = env('NAGAD_MODE', default='sandbox').lower()
        self.base_url = env('NAGAD_API_URL', default=(
            LIVE_BASE if self.mode == 'live' else SANDBOX_BASE)).rstrip('/')
        self._public_key = None
        self._private_key = None

    def missing_config(self):
        required = [('NAGAD_MERCHANT_ID', self.merchant_id),
                    ('NAGAD_PUBLIC_KEY', self.public_key_pem),
                    ('NAGAD_PRIVATE_KEY', self.private_key_pem)]
        return [name for name, value in required if not value]

    def is_configured(self):
        return not self.missing_config()

    @property
    def enabled(self):
        return self.is_configured()

    def _keys(self):
        if self._public_key is None:
            self._public_key = parse_public_key(self.public_key_pem)
            self._private_key = parse_private_key(self.private_key_pem)
        return self._public_key, self._private_key

    def _signed_payload(self, data):
        public_key, private_key = self._keys()
        plaintext = json.dumps(data, separators=(',', ':')).encode()
        return {
            'sensitiveData': base64.b64encode(
                rsa_encrypt(public_key, plaintext)).decode(),
            'signature': base64.b64encode(
                rsa_sign_sha256(private_key, plaintext)).decode(),
        }

    def _headers(self):
        return {'X-KM-IP-V4': env('NAGAD_CLIENT_IP', default='127.0.0.1'),
                'X-KM-Client-Type': 'PC_WEB'}

    def create_payment(self, amount, order_id):
        value = valid_amount(amount)
        if value is None:
            return invalid_result(f'Invalid amount: {amount}')
        if not str(order_id or '').strip():
            return invalid_result('order_id is required')
        if not self.is_configured():
            return pending('Nagad', self.missing_config())
        try:
            self._keys()
        except Exception:
            return invalid_result(
                'Nagad RSA keys could not be parsed -- check '
                'NAGAD_PUBLIC_KEY / NAGAD_PRIVATE_KEY PEM format')
        now = datetime.now().strftime('%Y%m%d%H%M%S')
        challenge = secrets.token_hex(20)
        init_body = self._signed_payload({
            'merchantId': self.merchant_id, 'datetime': now,
            'orderId': str(order_id), 'challenge': challenge})
        init_body['accountNumber'] = self.merchant_number
        init_body['dateTime'] = now
        try:
            status, body = self.transport(
                'POST',
                f'{self.base_url}/api/dfs/checkout/initialize/'
                f'{self.merchant_id}/{order_id}',
                headers=self._headers(), json_body=init_body)
        except ExternalNetworkError as exc:
            return unknown_result('Nagad initialize', exc)
        if status != 200 or not isinstance(body, dict) \
                or not body.get('sensitiveData'):
            return error_result('Nagad initialize',
                                provider_error_detail(body), status)
        try:
            _public, private_key = self._keys()
            decrypted = json.loads(rsa_decrypt(
                private_key, base64.b64decode(body['sensitiveData'])))
        except Exception:
            return error_result(
                'Nagad initialize',
                'could not decrypt Nagad response with merchant key')
        payment_reference = decrypted.get('paymentReferenceId')
        if not payment_reference:
            return error_result('Nagad initialize',
                                'Nagad response has no paymentReferenceId')
        complete_body = self._signed_payload({
            'merchantId': self.merchant_id, 'orderId': str(order_id),
            'currencyCode': '050', 'amount': f'{value:.2f}',
            'challenge': decrypted.get('challenge', challenge)})
        try:
            status, body = self.transport(
                'POST',
                f'{self.base_url}/api/dfs/checkout/complete/'
                f'{payment_reference}',
                headers=self._headers(), json_body=complete_body)
        except ExternalNetworkError as exc:
            result = unknown_result('Nagad complete', exc)
            result['payment_reference_id'] = payment_reference
            return result
        if status == 200 and isinstance(body, dict) \
                and str(body.get('status', '')).lower() == 'success':
            return {'success': True, 'status': 'created', 'mode': self.mode,
                    'payment_reference_id': payment_reference,
                    'callback_url': body.get('callBackUrl'),
                    'message': 'Nagad payment created; customer approves '
                               'at callback_url, then verify_payment'}
        return error_result('Nagad complete',
                            provider_error_detail(body), status)

    def verify_payment(self, payment_id):
        """payment_id is the paymentReferenceId from create_payment."""
        if not self.is_configured():
            return pending('Nagad', self.missing_config())
        try:
            status, body = self.transport(
                'GET',
                f'{self.base_url}/api/dfs/verify/payment/{payment_id}',
                headers=self._headers())
        except ExternalNetworkError as exc:
            return error_result('Nagad verify',
                                f'network unreachable: {exc}')
        if status == 200 and isinstance(body, dict):
            completed = str(body.get('status', '')).lower() == 'success'
            return {'success': completed,
                    'status': 'ok' if completed else 'not_completed',
                    'mode': self.mode, 'payment_reference_id': payment_id,
                    'provider_status': body.get('status'),
                    'amount': body.get('amount'),
                    'issuer_payment_ref': body.get('issuerPaymentRefNo'),
                    'message': f'Nagad status: {body.get("status")}'}
        return error_result('Nagad verify',
                            provider_error_detail(body), status)
