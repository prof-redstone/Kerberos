"""Toy encryption used only to make the Kerberos workflow visible.

WARNING: this is NOT secure. It is a repeating-key XOR hidden in base64.
Replace it with real AES (for example the `cryptography` package) later.
"""

import base64
import hashlib
import json


def derive_key(password: str) -> str:
    """Stand-in for the long-term key derived from the user's password."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _xor(data: bytes, key: bytes) -> bytes:
    return bytes(byte ^ key[index % len(key)] for index, byte in enumerate(data))


def encrypt(key: str, value) -> str:
    plaintext = json.dumps(value, sort_keys=True).encode("utf-8")
    ciphertext = _xor(plaintext, key.encode("utf-8"))
    return base64.b64encode(ciphertext).decode("ascii")


def decrypt(key: str, token: str):
    ciphertext = base64.b64decode(token.encode("ascii"))
    plaintext = _xor(ciphertext, key.encode("utf-8"))
    return json.loads(plaintext.decode("utf-8"))
