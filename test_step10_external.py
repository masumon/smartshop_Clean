"""Step 10 external services tests: real clients, honest pending,
offline queue, never fake success. No network: transports are fakes
that record requests and return provider-shaped responses.

Run: ENVIRONMENT=development python -m unittest test_step10_external -v
"""
import base64
import json
import os
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager
from pathlib import Path

os.environ.setdefault('ENVIRONMENT', 'development')
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# backup_module/__init__ imports settings, which needs python-dotenv;
# shim it in this test env only (real installs have the dependency).
if 'dotenv' not in sys.modules:
    try:
        import dotenv  # noqa: F401
    except ImportError:
        stub = types.ModuleType('dotenv')
        stub.load_dotenv = lambda *a, **k: False
        sys.modules['dotenv'] = stub

ENV_KEYS = [
    'BKASH_APP_KEY', 'BKASH_APP_SECRET', 'BKASH_USERNAME', 'BKASH_PASSWORD',
    'BKASH_MODE', 'BKASH_API_URL', 'BKASH_CALLBACK_URL',
    'NAGAD_MERCHANT_ID', 'NAGAD_MERCHANT_NUMBER', 'NAGAD_PUBLIC_KEY',
    'NAGAD_PRIVATE_KEY', 'NAGAD_PUBLIC_KEY_PATH', 'NAGAD_PRIVATE_KEY_PATH',
    'NAGAD_MODE', 'NAGAD_API_URL',
    'ROCKET_API_URL', 'ROCKET_MERCHANT_ID', 'ROCKET_API_KEY', 'ROCKET_MODE',
    'STRIPE_API_SECRET', 'STRIPE_API_KEY', 'STRIPE_API_URL',
    'SMS_PROVIDER', 'SMS_API_URL', 'SMS_API_KEY', 'SMS_API_SECRET',
    'SMS_SENDER_ID',
    'EMAIL_SMTP_HOST', 'SMTP_HOST', 'EMAIL_SMTP_PORT', 'SMTP_PORT',
    'EMAIL_USERNAME', 'SMTP_USER', 'EMAIL_PASSWORD', 'SMTP_PASSWORD',
    'EMAIL_FROM_ADDRESS', 'EMAIL_SMTP_SSL',
    'AI_API_KEY', 'AI_BASE_URL', 'AI_MODEL', 'AI_ENABLED',
    'FEATURE_AI_ENABLED',
    'CLOUD_BACKUP_BUCKET', 'AWS_S3_BUCKET', 'CLOUD_BUCKET_NAME',
    'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_REGION',
    'CLOUD_REGION', 'CLOUD_BACKUP_ENDPOINT', 'CLOUD_BACKUP_PREFIX',
    'EXTERNAL_QUEUE_PATH',
]


@contextmanager
def clean_env(**values):
    saved = {k: os.environ.pop(k, None) for k in ENV_KEYS}
    os.environ.update(values)
    try:
        yield
    finally:
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value


class FakeTransport:
    """Records calls; routes by URL substring to (status, body) or raises."""

    def __init__(self, routes):
        self.routes = routes  # list of (substring, result-or-exception)
        self.calls = []

    def __call__(self, method, url, headers=None, json_body=None,
                 form_body=None, raw_body=None, timeout=20):
        self.calls.append({'method': method, 'url': url,
                           'headers': headers or {}, 'json': json_body,
                           'form': form_body, 'raw': raw_body})
        for substring, result in self.routes:
            if substring in url:
                if isinstance(result, Exception):
                    raise result
                return result
        raise AssertionError(f'unrouted URL: {method} {url}')


def network_down():
    from notification_module.external_core import ExternalNetworkError
    return ExternalNetworkError('offline')


# Throwaway RSA keypair generated only for these tests (not a real secret).
NAGAD_TEST_PUBLIC = """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAvobdwcd+Wtvcz+kk7u/z
z4pxEqYhJQRIrFMAs7JaVe/jsPY2z78UORWBtD96CvNF7CORhucbleh8x1WYUjgU
A6GRp30g7NTD/7ZKsHoVZq2p6IFfNUffV9OregbtAUwHtG3/zPIeOMeBk0N1ibuH
RjH2Gg8N4aG9CIKbkAmqdSHT4yxo30wB5eZn+juH9vjaBcnbfVnLyEJ6gk+GkthB
HB1U1gx3kt2GIxkz8qbv2a9XRgqWmLYF1md6UqOpv8PrdN9HQcRvBldgW6Q02HzG
48IAvwpKE31lniF6cOrJDxWFP9gVX6oEclCZJtFHz0fmMDw5l4MjIc3XaW0kGwQH
PwIDAQAB
-----END PUBLIC KEY-----"""
NAGAD_TEST_PRIVATE = """-----BEGIN PRIVATE KEY-----
MIIEvgIBADANBgkqhkiG9w0BAQEFAASCBKgwggSkAgEAAoIBAQC+ht3Bx35a29zP
6STu7/PPinESpiElBEisUwCzslpV7+Ow9jbPvxQ5FYG0P3oK80XsI5GG5xuV6HzH
VZhSOBQDoZGnfSDs1MP/tkqwehVmranogV81R99X06t6Bu0BTAe0bf/M8h44x4GT
Q3WJu4dGMfYaDw3hob0IgpuQCap1IdPjLGjfTAHl5mf6O4f2+NoFydt9WcvIQnqC
T4aS2EEcHVTWDHeS3YYjGTPypu/Zr1dGCpaYtgXWZ3pSo6m/w+t030dBxG8GV2Bb
pDTYfMbjwgC/CkoTfWWeIXpw6skPFYU/2BVfqgRyUJkm0UfPR+YwPDmXgyMhzddp
bSQbBAc/AgMBAAECggEARCfSpENM/Auyjd2FDMRhn1iS4mzzZl6F8L8wfRfMIPnT
pbYuHVrpTRJYd7ZNXiVwWezPXkbGI3YrTNNdzeupnTLq+9NTN+VUx+DaDw9dIIH3
Sekdud2gE7bwnJJlrhUYnH7NBu+FyCH2REvZfA/NcFrnAqNn/9Lv4F94bqpGg+eb
lPc5aGZobgUGFNXHZDIwaubAtJdWzutT53M+OaJ9sftRjreLVp3NHSyFGnrIxp1B
Zte7j3rHW50tWsZbjcs8/XhNwCbW+geyHCTa+KoQBZ+/GNQRBaMENfeSmE924FDB
dlj90i1RBz6450znSttC2ymsja4Zdb6+a1/zldJv4QKBgQDsux03f/KhhYh0VwHL
mpEfK12JDze5kDtomkYyTCe37z/G4l1deztTqOs7TLqTrb2CCM89XMaBj4MIanWh
sJzYJ/iMQpx7Btg3MNMAhgyW1+Nn4GgBiQ0v49s5UAtS52Pwz4ENm+M3woTt/ho8
11jp2aCzV0qwXXg7JndNhAn7SwKBgQDOCPknJ+Eez2z53QOHOezxWiX1y4+foBcc
4g/RquyOt58DCCg+aMagxtx8ZMGQLXODsLSeH7GX3MqToJgDjwNQ4SHWB1x22Xea
VxMrLTZ7Fuw3jC2N1wzSLGiqvpLbtci1xn2vGzr+QXdeC1fh9PqsP8ICIVq+0CAa
NRabx3AXXQKBgQDhFdRk1dH0BAxHWgcJ+TAs68WmsQJx/JKQFcfSwRguylvglZDi
dm5lUEJBguYPzm1Wu1uY46KWw8Z59Qddspie6fpoGlnAnDRu3YxyfgJwVlsRhIw/
nXkpZMQnjVUHAZ3D9Pim4Oa9OMW9qBJ4cOVIjDVA8CnC4UyVKTDcUkRPWwKBgQwn
JbK6KmAj/k6DB/EaJRjke3y1KGVgggF1YVxsXtTj6qKKy6VHFs0a1m6t7TWjxjlg
rs86T90p12T7LhDgJ5tzMnHJV25D5ZatErDdgPXIKKNYACmus1o4WZEXjLushvl0
glFC+AqzjtddGPrRwCxfI5Y+sAXt9owLRhzr6hk5AoGBAJV8x676VMBrH1BdmjZ9
VVXtrt164Ac8Ko3O4YbZoKq/pfwULpCgFPP7TzkQns8DZYMuxJbzbMnXQ7YNAL2U
UL2LOiFWR15NCOLnkPHPyo1J0EbvrrYk1UjqVKNGsVrC3faoo99mQtOhQlR+a8JC
xi5LpNlgUwwreMUqN5lTC4TQ
-----END PRIVATE KEY-----"""


class TestPendingWithoutKeys(unittest.TestCase):
    def test_all_services_pending_and_name_missing_vars(self):
        with clean_env():
            from payment_gateway.bkash import bKashPayment
            from payment_gateway.gateway_core import PaymentGateway
            from payment_gateway.nagad import NagadPayment
            from payment_gateway.rocket import RocketPayment
            from payment_gateway.stripe import StripePayment
            from notification_module.email_notifier import send_email
            from notification_module.sms_notifier import SMSNotifier
            from ai_module.ai_assistant import AIAssistant
            from ai_module.ai_sales_insights import get_sales_prediction
            from ai_module.ai_stock_prediction import predict_stock_demand
            from backup_module.cloud_backup import CloudBackupUploader

            results = [
                bKashPayment().create_payment(100, 'INV-1'),
                bKashPayment().execute_payment('x'),
                NagadPayment().create_payment(100, 'o1'),
                NagadPayment().verify_payment('x'),
                RocketPayment().create_payment(100, 'r1'),
                StripePayment().create_payment_intent(100),
                PaymentGateway().process_payment(100, 'bkash', {}),
                SMSNotifier().send_sms('01712345678', 'hi'),
                send_email('a@example.com', 's', 'b'),
                AIAssistant().get_recommendation('q'),
                AIAssistant().analyze_sales([]),
                get_sales_prediction([]),
                predict_stock_demand(1),
            ]
            for result in results:
                self.assertFalse(result['success'], result)
                self.assertEqual(result['status'], 'connection_pending',
                                 result)
                self.assertTrue(result['missing'], result)
            with tempfile.NamedTemporaryFile(delete=False) as tmp:
                tmp.write(b'backup')
            try:
                result = CloudBackupUploader().upload_backup(tmp.name)
                self.assertEqual(result['status'], 'connection_pending')
            finally:
                os.unlink(tmp.name)
            status = PaymentGateway().gateway_status()
            self.assertEqual(set(status),
                             {'bkash', 'nagad', 'rocket', 'stripe'})
            self.assertTrue(all(not s['configured']
                                for s in status.values()))


class TestBkash(unittest.TestCase):
    ENV = dict(BKASH_APP_KEY='k', BKASH_APP_SECRET='s',
               BKASH_USERNAME='u', BKASH_PASSWORD='p')

    def test_create_execute_query_flow(self):
        from payment_gateway.bkash import bKashPayment
        transport = FakeTransport([
            ('token/grant', (200, {'id_token': 'tok', 'expires_in': 3600})),
            ('checkout/create', (200, {'paymentID': 'PAY1',
                                       'bkashURL': 'https://bkash/pay',
                                       'transactionStatus': 'Initiated'})),
            ('checkout/execute', (200, {'paymentID': 'PAY1',
                                        'trxID': 'TRX1', 'amount': '100.00',
                                        'transactionStatus': 'Completed'})),
            ('payment/status', (200, {'paymentID': 'PAY1', 'trxID': 'TRX1',
                                      'transactionStatus': 'Completed',
                                      'amount': '100.00'})),
        ])
        with clean_env(**self.ENV):
            client = bKashPayment(transport=transport)
            self.assertEqual(client.mode, 'sandbox')
            created = client.create_payment(100, 'INV-1')
            self.assertTrue(created['success'], created)
            self.assertEqual(created['payment_id'], 'PAY1')
            create_call = transport.calls[1]
            self.assertEqual(create_call['headers']['Authorization'], 'tok')
            self.assertEqual(create_call['json']['amount'], '100.00')
            self.assertEqual(create_call['json']['merchantInvoiceNumber'],
                             'INV-1')
            executed = client.execute_payment('PAY1')
            self.assertTrue(executed['success'], executed)
            self.assertEqual(executed['trx_id'], 'TRX1')
            queried = client.query_payment('PAY1')
            self.assertTrue(queried['success'], queried)
            # token cached: only one grant call for three operations
            grants = [c for c in transport.calls if 'token/grant' in c['url']]
            self.assertEqual(len(grants), 1)

    def test_network_failure_is_unknown_not_success(self):
        from payment_gateway.bkash import bKashPayment
        transport = FakeTransport([
            ('token/grant', (200, {'id_token': 'tok', 'expires_in': 3600})),
            ('checkout/create', network_down()),
        ])
        with clean_env(**self.ENV):
            result = bKashPayment(transport=transport).create_payment(
                100, 'INV-1')
            self.assertFalse(result['success'])
            self.assertEqual(result['status'], 'unknown')

    def test_provider_error_surfaced(self):
        from payment_gateway.bkash import bKashPayment
        transport = FakeTransport([
            ('token/grant', (401, {'errorMessage': 'invalid credentials'})),
        ])
        with clean_env(**self.ENV):
            result = bKashPayment(transport=transport).create_payment(
                100, 'INV-1')
            self.assertFalse(result['success'])
            self.assertIn('invalid credentials', result['message'])


class TestStripeRocket(unittest.TestCase):
    def test_stripe_intent_minor_units_and_idempotency(self):
        from payment_gateway.stripe import StripePayment
        transport = FakeTransport([
            ('payment_intents', (200, {'id': 'pi_1',
                                       'client_secret': 'pi_1_secret',
                                       'status': 'requires_payment_method'})),
        ])
        with clean_env(STRIPE_API_SECRET='sk_test_123'):
            client = StripePayment(transport=transport)
            self.assertEqual(client.mode, 'test')
            result = client.create_payment_intent(10.50, 'usd',
                                                  reference='INV-9')
            self.assertTrue(result['success'], result)
            call = transport.calls[0]
            self.assertEqual(call['form']['amount'], 1050)
            self.assertEqual(call['headers']['Idempotency-Key'],
                             'smartshop:INV-9')

    def test_stripe_rejects_publishable_key(self):
        from payment_gateway.stripe import StripePayment
        with clean_env(STRIPE_API_SECRET='pk_test_123'):
            result = StripePayment().create_payment_intent(10)
            self.assertFalse(result['success'])
            self.assertEqual(result['status'], 'invalid')

    def test_rocket_create_and_verify(self):
        from payment_gateway.rocket import RocketPayment
        transport = FakeTransport([
            ('/payment/create', (200, {'payment_id': 'R1',
                                       'status': 'pending'})),
            ('/payment/status/', (200, {'status': 'completed',
                                        'amount': '50.00'})),
        ])
        env = dict(ROCKET_API_URL='https://rocket.example/api',
                   ROCKET_MERCHANT_ID='M1', ROCKET_API_KEY='key')
        with clean_env(**env):
            client = RocketPayment(transport=transport)
            self.assertTrue(client.create_payment(50, 'REF1')['success'])
            verified = client.verify_payment('R1')
            self.assertTrue(verified['success'], verified)


class TestNagad(unittest.TestCase):
    def test_rsa_roundtrip_and_signature(self):
        from payment_gateway.nagad import (
            parse_private_key, parse_public_key, rsa_decrypt, rsa_encrypt,
            rsa_sign_sha256)
        public = parse_public_key(NAGAD_TEST_PUBLIC)
        private = parse_private_key(NAGAD_TEST_PRIVATE)
        ciphertext = rsa_encrypt(public, b'{"merchantId":"M1"}')
        self.assertEqual(rsa_decrypt(private, ciphertext),
                         b'{"merchantId":"M1"}')
        signature = rsa_sign_sha256(private, b'hello')
        # Verify by public-exponent decrypting the signature block.
        n, e = public
        block = pow(int.from_bytes(signature, 'big'), e, n).to_bytes(
            (n.bit_length() + 7) // 8, 'big')
        self.assertTrue(block.startswith(b'\x00\x01\xff'))
        import hashlib
        self.assertTrue(block.endswith(hashlib.sha256(b'hello').digest()))

    def test_create_and_verify_flow(self):
        from payment_gateway.nagad import (
            NagadPayment, parse_public_key, rsa_encrypt)
        # Nagad's response sensitiveData is encrypted to the merchant;
        # simulate with the test public key.
        response_plain = json.dumps(
            {'paymentReferenceId': 'PR1', 'challenge': 'CH1'}).encode()
        encrypted = base64.b64encode(rsa_encrypt(
            parse_public_key(NAGAD_TEST_PUBLIC), response_plain)).decode()
        transport = FakeTransport([
            ('checkout/initialize', (200, {'sensitiveData': encrypted,
                                           'signature': 'sig'})),
            ('checkout/complete', (200, {'status': 'Success',
                                         'callBackUrl': 'https://nagad/pay'})),
            ('verify/payment', (200, {'status': 'Success', 'amount': '75.00',
                                      'issuerPaymentRefNo': 'NREF1'})),
        ])
        # Long unique merchant ID: a short one (e.g. 'M1') can occur in
        # base64 ciphertext by chance (~8% flake), so it cannot prove
        # the sensitiveData is encrypted rather than plaintext.
        merchant_id = 'MERCHANT-UNIQUE-7f3a9c1e-do-not-leak'
        env = dict(NAGAD_MERCHANT_ID=merchant_id,
                   NAGAD_MERCHANT_NUMBER='01700000000',
                   NAGAD_PUBLIC_KEY=NAGAD_TEST_PUBLIC,
                   NAGAD_PRIVATE_KEY=NAGAD_TEST_PRIVATE)
        with clean_env(**env):
            client = NagadPayment(transport=transport)
            created = client.create_payment(75, 'ORD-1')
            self.assertTrue(created['success'], created)
            self.assertEqual(created['payment_reference_id'], 'PR1')
            init_call = transport.calls[0]
            self.assertIn('sensitiveData', init_call['json'])
            self.assertIn('signature', init_call['json'])
            # sensitiveData must be encrypted, not plaintext: neither
            # the merchant ID nor the plaintext field names may appear
            # in the base64 text or in the decoded ciphertext bytes.
            sensitive = init_call['json']['sensitiveData']
            self.assertNotIn(merchant_id, sensitive)
            decoded = base64.b64decode(sensitive, validate=True)
            self.assertTrue(decoded)
            self.assertNotIn(merchant_id.encode(), decoded)
            self.assertNotIn(b'"merchantId"', decoded)
            self.assertNotIn(b'"challenge"', decoded)
            verified = client.verify_payment('PR1')
            self.assertTrue(verified['success'], verified)


class TestSmsEmailAi(unittest.TestCase):
    def test_sms_generic_and_phone_normalization(self):
        from notification_module.sms_notifier import (
            SMSNotifier, normalize_bd_phone)
        self.assertEqual(normalize_bd_phone('01712345678'), '+8801712345678')
        self.assertEqual(normalize_bd_phone('8801712345678'), '+8801712345678')
        self.assertIsNone(normalize_bd_phone('123'))
        transport = FakeTransport([('gateway', (200, {'message_id': 'm1'}))])
        env = dict(SMS_PROVIDER='generic',
                   SMS_API_URL='https://gateway.example/send',
                   SMS_API_KEY='k', SMS_SENDER_ID='SmartShop')
        with clean_env(**env):
            result = SMSNotifier(transport=transport).send_sms(
                '01712345678', 'hello')
            self.assertTrue(result['success'], result)
            self.assertEqual(transport.calls[0]['json']['to'],
                             '+8801712345678')

    def test_sms_offline_queued_then_sent_by_queue(self):
        from notification_module import external_queue
        from notification_module.sms_notifier import SMSNotifier
        # Long unique key: asserting a 1-char key is absent proves
        # nothing and breaks if any payload field contains that letter.
        api_key = 'sms-api-key-unique-9b2e-do-not-queue'
        env = dict(SMS_PROVIDER='generic',
                   SMS_API_URL='https://gateway.example/send',
                   SMS_API_KEY=api_key, SMS_SENDER_ID='SmartShop')
        with tempfile.TemporaryDirectory() as tmp, clean_env(**env):
            queue_path = str(Path(tmp) / 'q.db')
            down = FakeTransport([('gateway', network_down())])
            result = SMSNotifier(transport=down,
                                 queue_db_path=queue_path).send_sms(
                '01712345678', 'hello')
            self.assertEqual(result['status'], 'queued')
            self.assertFalse(result['success'])
            rows = external_queue.list_queue(db_path=queue_path)
            self.assertEqual(len(rows), 1)
            self.assertNotIn(api_key, json.dumps(rows[0]['payload']))
            up = FakeTransport([('gateway', (200, {'message_id': 'm2'}))])
            summary = external_queue.process_queue(
                external_queue.default_handlers(transport=up),
                db_path=queue_path)
            self.assertEqual(summary['done'], 1, summary)
            self.assertEqual(
                external_queue.queue_counts(db_path=queue_path), {'done': 1})

    def test_email_smtp_and_offline_queue(self):
        from notification_module.email_notifier import EmailNotifier

        class FakeSMTP:
            sent = []

            def __init__(self, *a, **k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def starttls(self, context=None):
                pass

            def login(self, user, password):
                self.user = user

            def send_message(self, message):
                FakeSMTP.sent.append(message)
                return {}

        env = dict(EMAIL_SMTP_HOST='smtp.example.com',
                   EMAIL_USERNAME='shop@example.com',
                   EMAIL_PASSWORD='app-pass')
        with clean_env(**env):
            notifier = EmailNotifier(
                smtp_factory=lambda *a, **k: FakeSMTP())
            result = notifier.send_email('c@example.com', 'Invoice', 'body')
            self.assertTrue(result['success'], result)
            self.assertEqual(FakeSMTP.sent[0]['To'], 'c@example.com')

            def down_factory(*a, **k):
                raise OSError('offline')

            with tempfile.TemporaryDirectory() as tmp:
                queue_path = str(Path(tmp) / 'q.db')
                result = EmailNotifier(
                    smtp_factory=down_factory,
                    queue_db_path=queue_path).send_email(
                    'c@example.com', 'Invoice', 'body')
                self.assertEqual(result['status'], 'queued')

    def test_ai_chat_and_offline_queue(self):
        from ai_module.ai_assistant import AIAssistant
        transport = FakeTransport([('chat/completions', (200, {
            'model': 'gpt-4o-mini',
            'choices': [{'message': {'content': 'উত্তর'}}],
            'usage': {'total_tokens': 10}}))])
        with clean_env(AI_API_KEY='sk-ai-test'):
            result = AIAssistant(transport=transport).get_recommendation('q')
            self.assertTrue(result['success'], result)
            self.assertEqual(result['answer'], 'উত্তর')
            self.assertEqual(
                transport.calls[0]['headers']['Authorization'],
                'Bearer sk-ai-test')
        with tempfile.TemporaryDirectory() as tmp, \
                clean_env(AI_API_KEY='sk-ai-test'):
            queue_path = str(Path(tmp) / 'q.db')
            down = FakeTransport([('chat/completions', network_down())])
            result = AIAssistant(transport=down,
                                 queue_db_path=queue_path
                                 ).get_recommendation('q')
            self.assertEqual(result['status'], 'queued')

    def test_ai_master_switch_off_is_pending(self):
        from ai_module.ai_assistant import AIAssistant
        with clean_env(AI_API_KEY='sk-ai-test', AI_ENABLED='false'):
            result = AIAssistant().get_recommendation('q')
            self.assertEqual(result['status'], 'connection_pending')


class TestCloudBackupAndQueue(unittest.TestCase):
    def test_cloud_upload_signed_and_verify(self):
        from backup_module.cloud_backup import CloudBackupUploader
        transport = FakeTransport([('amazonaws.com', (200, ''))])
        # Long unique secret so its absence from the signed header
        # (which contains a hex signature) is a meaningful check.
        aws_secret = 'aws-secret-unique-4d7a-do-not-leak'
        env = dict(CLOUD_BACKUP_BUCKET='mybucket',
                   AWS_ACCESS_KEY_ID='AKID',
                   AWS_SECRET_ACCESS_KEY=aws_secret,
                   AWS_REGION='ap-south-1')
        with tempfile.TemporaryDirectory() as tmp, clean_env(**env):
            backup = Path(tmp) / 'backup_1.db'
            backup.write_bytes(b'sqlite-bytes')
            uploader = CloudBackupUploader(transport=transport)
            result = uploader.upload_backup(str(backup))
            self.assertTrue(result['success'], result)
            self.assertEqual(result['object_key'],
                             'smartshop-backups/backup_1.db')
            call = transport.calls[0]
            self.assertEqual(call['method'], 'PUT')
            self.assertTrue(call['headers']['Authorization'].startswith(
                'AWS4-HMAC-SHA256 Credential=AKID/'))
            self.assertNotIn(aws_secret, call['headers']['Authorization'])
            verified = uploader.verify_upload(result['object_key'])
            self.assertTrue(verified['success'], verified)

    def test_cloud_offline_queued_without_secrets(self):
        from backup_module.cloud_backup import CloudBackupUploader
        from notification_module import external_queue
        transport = FakeTransport([('amazonaws.com', network_down())])
        aws_secret = 'aws-secret-unique-4d7a-do-not-queue'
        env = dict(CLOUD_BACKUP_BUCKET='mybucket',
                   AWS_ACCESS_KEY_ID='AKID',
                   AWS_SECRET_ACCESS_KEY=aws_secret)
        with tempfile.TemporaryDirectory() as tmp, clean_env(**env):
            backup = Path(tmp) / 'backup_1.db'
            backup.write_bytes(b'x')
            queue_path = str(Path(tmp) / 'q.db')
            result = CloudBackupUploader(
                transport=transport, queue_db_path=queue_path
            ).upload_backup(str(backup))
            self.assertEqual(result['status'], 'queued')
            rows = external_queue.list_queue(db_path=queue_path)
            self.assertNotIn(aws_secret, json.dumps(rows))

    def test_queue_idempotency_backoff_and_failure_cap(self):
        from notification_module import external_queue
        with tempfile.TemporaryDirectory() as tmp:
            queue_path = str(Path(tmp) / 'q.db')
            first = external_queue.enqueue(
                'sms', {'phone': '+8801', 'message': 'm'},
                idempotency_key='k1', db_path=queue_path)
            again = external_queue.enqueue(
                'sms', {'phone': '+8801', 'message': 'm'},
                idempotency_key='k1', db_path=queue_path)
            self.assertEqual(first, again)
            failing = {'sms': lambda p: {'success': False,
                                         'status': 'error',
                                         'message': 'nope'}}
            import time as _time
            now = _time.time() + 10
            # Not due yet at an earlier clock: untouched.
            summary = external_queue.process_queue(
                failing, db_path=queue_path, now=now - 10**7)
            self.assertEqual(summary['processed'], 0)
            for attempt in range(external_queue.MAX_ATTEMPTS):
                summary = external_queue.process_queue(
                    failing, db_path=queue_path, now=now)
                now += 7200  # past any backoff
            self.assertEqual(summary['failed'], 1)
            rows = external_queue.list_queue(db_path=queue_path)
            self.assertEqual(rows[0]['status'], 'failed')
            self.assertEqual(rows[0]['attempts'],
                             external_queue.MAX_ATTEMPTS)

    def test_notification_center_honest_channels(self):
        from notification_module.notification_center import NotificationCenter
        with clean_env():
            center = NotificationCenter()
            result = center.notify('Low stock', 'Rice low',
                                   sms_to='01712345678')
            self.assertFalse(result['success'])
            self.assertEqual(result['status'], 'connection_pending')
            self.assertEqual(center.unread_count(), 1)
            local_only = center.notify('Info', 'hello')
            self.assertTrue(local_only['success'])


if __name__ == '__main__':
    unittest.main()
