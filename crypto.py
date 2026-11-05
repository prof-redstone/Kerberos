"""Primitives cryptographiques partagées par le serveur et le client."""

import base64
import json
import secrets
import threading
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from config import REALM

# Coût volontairement élevé : ralentit une attaque par dictionnaire sur les mots
# de passe. 200 000 itérations restent supportables pour une démo.
PBKDF2_ITERATIONS = 200_000
KEY_LENGTH = 32
NONCE_LENGTH = 12


def derive_key(password, principal):
    """Dérive la clé de longue durée d'un principal depuis son mot de passe.

    Le sel contient le realm et le nom du principal : deux comptes qui
    choisiraient le même mot de passe obtiennent donc des clés différentes.
    PBKDF2 est lent par construction, ce qui rend la force brute coûteuse.
    """
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LENGTH,
        salt=f"{REALM}{principal}".encode(),
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode())


def new_session_key():
    """Génère une clé de session AES-256 aléatoire, encodée en base64.

    L'encodage base64 permet de transporter la clé dans du JSON ; ce n'est pas
    une protection, seulement un format.
    """
    return base64.b64encode(secrets.token_bytes(KEY_LENGTH)).decode()


def new_nonce():
    """Génère un identifiant aléatoire à usage unique pour un authenticator.

    Deux requêtes, même identiques, n'auront jamais le même nonce : c'est ce qui
    permet au cache anti-rejeu de reconnaître un authenticator réutilisé.
    """
    return secrets.token_hex(8)


def _to_bytes(key):
    """Normalise une clé : longue durée en bytes, session en base64."""
    return key if isinstance(key, bytes) else base64.b64decode(key)


def encrypt(key, value):
    """Chiffre une valeur JSON avec AES-GCM.

    Le nonce aléatoire est préfixé au ciphertext, puis l'ensemble est encodé en
    base64. GCM apporte confidentialité et intégrité : toute modification du
    jeton fera échouer decrypt avec InvalidTag.
    """
    nonce = secrets.token_bytes(NONCE_LENGTH)
    data = json.dumps(value, sort_keys=True).encode()
    ciphertext = AESGCM(_to_bytes(key)).encrypt(nonce, data, None)
    return base64.b64encode(nonce + ciphertext).decode()


def decrypt(key, token):
    """Déchiffre un jeton produit par encrypt.

    Lève cryptography.exceptions.InvalidTag si la clé est fausse ou si les
    données ont été altérées en transit.
    """
    raw = base64.b64decode(token)
    nonce = raw[:NONCE_LENGTH]
    ciphertext = raw[NONCE_LENGTH:]
    data = AESGCM(_to_bytes(key)).decrypt(nonce, ciphertext, None)
    return json.loads(data.decode())


class ReplayCache:
    """Mémorise les authenticators déjà acceptés pendant une fenêtre de temps.

    Sans ce cache, un authenticator volé pourrait être renvoyé tel quel tant que
    son timestamp reste dans la tolérance d'horloge.
    """

    def __init__(self, window):
        self.window = window
        self.seen = {}
        self.lock = threading.Lock()

    def check_and_store(self, key):
        """Renvoie True si la clé est nouvelle, False si elle a déjà été vue.

        La purge des entrées expirées évite une croissance infinie de la mémoire.
        """
        current = time.time()
        with self.lock:
            for old_key, seen_at in list(self.seen.items()):
                if current - seen_at > self.window:
                    del self.seen[old_key]
            if key in self.seen:
                return False
            self.seen[key] = current
            return True
