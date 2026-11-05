"""Real crypto primitives for the mini-Kerberos demo (AES-GCM + PBKDF2)."""

import base64
import json
import secrets

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

PBKDF2_ITERATIONS = 200_000
KEY_LENGTH = 32
NONCE_LENGTH = 12


def derive_key(password: str, salt: str) -> bytes:
    """Derive a 256-bit key from a password and a principal-specific salt."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LENGTH,
        salt=salt.encode("utf-8"),
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))


def _key_bytes(key) -> bytes:
    if isinstance(key, bytes):
        return key
    return base64.b64decode(key.encode("ascii"), validate=True)


def encrypt(key, value) -> str:
    """Encrypt a JSON value with AES-GCM, return base64(nonce + ciphertext)."""
    aes = AESGCM(_key_bytes(key))
    nonce = secrets.token_bytes(NONCE_LENGTH)
    plaintext = json.dumps(value, sort_keys=True).encode("utf-8")
    ciphertext = aes.encrypt(nonce, plaintext, None)
    return base64.b64encode(nonce + ciphertext).decode("ascii")


def decrypt(key, token: str):
    """Decrypt a value produced by encrypt()."""
    raw = base64.b64decode(token.encode("ascii"), validate=True)
    nonce, ciphertext = raw[:NONCE_LENGTH], raw[NONCE_LENGTH:]
    aes = AESGCM(_key_bytes(key))
    plaintext = aes.decrypt(nonce, ciphertext, None)
    return json.loads(plaintext.decode("utf-8"))
