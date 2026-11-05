import base64
import json
import secrets
import threading
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from config import REALM

PBKDF2_ITERATIONS = 200_000
KEY_LENGTH = 32
NONCE_LENGTH = 12


def derive_key(password, principal):
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LENGTH,
        salt=f"{REALM}{principal}".encode(),
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode())


def new_session_key():
    return base64.b64encode(secrets.token_bytes(KEY_LENGTH)).decode()


def new_nonce():
    return secrets.token_hex(8)


def _to_bytes(key):
    return key if isinstance(key, bytes) else base64.b64decode(key)


def encrypt(key, value):
    nonce = secrets.token_bytes(NONCE_LENGTH)
    data = json.dumps(value, sort_keys=True).encode()
    ciphertext = AESGCM(_to_bytes(key)).encrypt(nonce, data, None)
    return base64.b64encode(nonce + ciphertext).decode()


def decrypt(key, token):
    raw = base64.b64decode(token)
    nonce = raw[:NONCE_LENGTH]
    ciphertext = raw[NONCE_LENGTH:]
    data = AESGCM(_to_bytes(key)).decrypt(nonce, ciphertext, None)
    return json.loads(data.decode())


class ReplayCache:
    def __init__(self, window):
        self.window = window
        self.seen = {}
        self.lock = threading.Lock()

    def check_and_store(self, key):
        current = time.time()
        with self.lock:
            for old_key, seen_at in list(self.seen.items()):
                if current - seen_at > self.window:
                    del self.seen[old_key]
            if key in self.seen:
                return False
            self.seen[key] = current
            return True
