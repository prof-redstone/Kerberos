"""Client de démonstration : exécute les trois phases Kerberos.

Le client ne connaît que son mot de passe. Il ne voit jamais les clés du TGS ni
du service, et les tickets qu'il transporte restent opaques pour lui.
"""

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

from config import SERVICE_ID, TGS_ID
from crypto import decrypt, derive_key, encrypt, new_nonce

CLIENT_ID = os.environ.get("CLIENT_ID", "alice")
PASSWORD = os.environ.get("PASSWORD", "alice-password")
SERVER_URL = os.environ.get("SERVER_URL", "http://localhost:8000")
DEMO = os.environ.get("DEMO", "").strip().lower()


class HttpError(Exception):
    """Réponse HTTP d'erreur, conservée pour que les phases puissent réagir."""

    def __init__(self, status, payload):
        self.status = status
        self.payload = payload
        super().__init__(f"HTTP {status}: {payload}")


def now():
    """Horodatage UNIX en secondes, placé dans les authenticators."""
    return int(time.time())


def post(path, body):
    """Envoie un POST JSON et transforme un statut d'erreur en HttpError.

    Les phases 2 et 3 ont besoin de distinguer un refus d'ACL, un rejeu et une
    altération : le statut et le corps JSON sont donc conservés tels quels.
    """
    request = urllib.request.Request(
        SERVER_URL + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        try:
            payload = json.loads(detail)
        except json.JSONDecodeError:
            payload = {"error": detail}
        raise HttpError(exc.code, payload)


def wait_for(url, attempts=30, delay=1.0):
    """Attend que le serveur réponde sur /health avant de commencer.

    depends_on garantit seulement que le conteneur est démarré, pas que le
    serveur HTTP est prêt à recevoir des requêtes.
    """
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                response.read()
                return
        except Exception:
            time.sleep(delay)
    raise RuntimeError(f"server not reachable at {url}")


def tamper(token):
    """Modifie un octet d'un ticket pour tester l'intégrité AES-GCM.

    Le ticket reste un base64 valide, mais son contenu ne correspond plus au tag
    d'authentification : le serveur doit refuser de le déchiffrer.
    """
    raw = bytearray(base64.b64decode(token))
    raw[-1] ^= 0x01
    return base64.b64encode(bytes(raw)).decode()


def banner(title):
    """Affiche un titre de phase lisible au milieu des logs du serveur."""
    print()
    print("=" * 72)
    print(title)
    print("=" * 72, flush=True)


def main():
    """Déroule authentification, autorisation et accès au service.

    Le client dérive sa clé depuis son mot de passe, déchiffre uniquement les
    messages qui lui sont destinés, et vérifie la preuve du service à la fin.
    """
    print(f"Waiting for {SERVER_URL} ...", flush=True)
    wait_for(f"{SERVER_URL}/health")

    client_key = derive_key(PASSWORD, CLIENT_ID)

    banner(f"PHASE 1 - Authentication ({CLIENT_ID} -> Authentication Server)")
    as_reply = post(
        "/as",
        {"client_id": CLIENT_ID, "tgs_id": TGS_ID, "timestamp": now()},
    )
    tgt = as_reply["ticket"]
    session = decrypt(client_key, as_reply["encrypted_session_key"])
    k_c_tgs = session["session_key"]
    print("  1. sent: client id, TGS id, timestamp")
    print("  2. received: TGT (opaque) + encrypted session key")
    print(f"     K_c_tgs = {k_c_tgs[:8]}...")

    banner(f"PHASE 2 - Authorization ({CLIENT_ID} -> Ticket Granting Server)")
    authenticator = encrypt(
        k_c_tgs,
        {"client_id": CLIENT_ID, "timestamp": now(), "nonce": new_nonce()},
    )
    tgs_reply = post(
        "/tgs",
        {
            "ticket": tgt,
            "authenticator": authenticator,
            "service_id": SERVICE_ID,
        },
    )
    service_session = decrypt(k_c_tgs, tgs_reply["encrypted_session_key"])
    k_c_s = service_session["session_key"]
    service_ticket = tgs_reply["ticket"]
    print("  3. sent: TGT + authenticator + service id")
    print("  4. received: service ticket (opaque) + encrypted session key")
    print(f"     K_c_s = {k_c_s[:8]}...")

    banner(f"PHASE 3 - Service access ({CLIENT_ID} -> File Service)")
    timestamp = now()
    authenticator = encrypt(
        k_c_s,
        {"client_id": CLIENT_ID, "timestamp": timestamp, "nonce": new_nonce()},
    )
    request_body = {"ticket": service_ticket, "authenticator": authenticator}

    if DEMO == "tamper":
        print()
        print("DEMO - modifying one byte of the service ticket")
        request_body["ticket"] = tamper(service_ticket)

    try:
        access_reply = post("/files", request_body)
    except HttpError as exc:
        if (
            exc.status == 403
            and exc.payload.get("error") == "access denied by application policy"
        ):
            print()
            print(f"Access denied: {exc.payload.get('error')}")
            print(f"Authenticated principal: {exc.payload.get('client_id')}")
            print(
                "Kerberos authentication succeeded, "
                "but the application ACL refused this user."
            )
            return
        if DEMO == "tamper" and exc.status == 400:
            print()
            print("Tampered ticket rejected (expected).")
            print(f"Server response: {exc.payload.get('error')}")
            print("The AES-GCM integrity check detected the modification.")
            print("Workflow complete.")
            return
        raise

    print("  5. sent: service ticket + authenticator")
    print("  6. received: encrypted server proof")

    proof = decrypt(k_c_s, access_reply["server_proof"])
    if proof["timestamp"] != timestamp + 1:
        raise RuntimeError("invalid server proof")
    print("     server proof verified (timestamp + 1)")

    print()
    print("Access granted.")
    print("Files:", ", ".join(access_reply["files"]))

    if DEMO == "replay":
        print()
        print("DEMO - resending the exact same request")
        try:
            post("/files", request_body)
        except HttpError as exc:
            if exc.status == 403 and exc.payload.get("error") == "replay detected":
                print("Replay rejected (expected).")
                print("Workflow complete.")
                return
            raise
        print("ERROR: replay was accepted!", file=sys.stderr)
        sys.exit(1)

    print("Workflow complete.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[client] FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
