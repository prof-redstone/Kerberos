"""Serveur unique regroupant l'AS, le TGS et le service de fichiers.

Les trois rôles sont séparés en classes : chaque classe ne reçoit que les clés
dont elle a besoin. C'est la séparation cryptographique de Kerberos, même si le
déploiement tient dans un seul processus pour rester simple.
"""

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cryptography.exceptions import InvalidTag

from config import (
    ALLOWED_CLIENTS,
    CLIENT_PASSWORDS,
    MAX_CLOCK_SKEW,
    SERVICE_ID,
    SERVICE_SECRET,
    TGS_ID,
    TGS_SECRET,
    TICKET_LIFETIME,
)
from crypto import ReplayCache, decrypt, derive_key, encrypt, new_session_key


def now():
    """Horodatage UNIX en secondes, utilisé pour les tickets et leur fraîcheur."""
    return int(time.time())


# Le KDC ne stocke jamais les mots de passe en clair au moment du protocole :
# il ne garde que les clés de longue durée dérivées.
CLIENT_KEYS = {
    client_id: derive_key(password, client_id)
    for client_id, password in CLIENT_PASSWORDS.items()
}
TGS_KEY = derive_key(TGS_SECRET, TGS_ID)
SERVICE_KEY = derive_key(SERVICE_SECRET, SERVICE_ID)


class ApiError(Exception):
    """Erreur contrôlée, convertie en réponse HTTP avec un statut et un message."""

    def __init__(self, status, message, **extra):
        self.status = status
        self.payload = {"error": message, **extra}
        super().__init__(message)


class AuthenticationServer:
    """Première porte du KDC.

    Elle possède les clés des clients et la clé du TGS, mais pas celle du
    service : elle ne peut donc pas lire les tickets de service.
    """

    def __init__(self, client_keys, tgs_key):
        self.client_keys = client_keys
        self.tgs_key = tgs_key

    def issue_tgt(self, client_id):
        """Authentifie le client et délivre un TGT.

        Le TGT est chiffré avec la clé du TGS : le client le transporte mais ne
        peut pas le lire. La clé de session qu'il contient est renvoyée
        séparément, chiffrée avec la clé du client.
        """
        print(f"[AS] request from {client_id!r}", flush=True)
        client_key = self.client_keys.get(client_id)
        if client_key is None:
            raise ApiError(403, "unknown client")

        session_key = new_session_key()
        tgt = {
            "kind": "TGT",
            "session_key": session_key,
            "client_id": client_id,
            "tgs_id": TGS_ID,
            "issued_at": now(),
            "lifetime": TICKET_LIFETIME,
        }
        reply = {
            "ticket": encrypt(self.tgs_key, tgt),
            "encrypted_session_key": encrypt(
                client_key,
                {
                    "kind": "SESSION_KEY",
                    "session_key": session_key,
                    "tgs_id": TGS_ID,
                    "issued_at": now(),
                },
            ),
        }
        print(f"[AS] TGT issued for {client_id}", flush=True)
        return reply


class TicketGrantingServer:
    """Deuxième porte du KDC.

    Elle vérifie le TGT avec la clé du TGS et délivre le ticket du service. Elle
    ne connaît aucun mot de passe client : l'authenticator est déchiffré avec la
    clé de session contenue dans le TGT.
    """

    def __init__(self, tgs_key, service_key):
        self.tgs_key = tgs_key
        self.service_key = service_key
        self.replay = ReplayCache(MAX_CLOCK_SKEW)

    def issue_service_ticket(self, ticket, authenticator, service_id):
        """Vérifie le TGT et l'authenticator, puis émet un ticket de service.

        Le contrôle du nonce et du timestamp empêche de rejouer un authenticator
        déjà utilisé. Le ticket retourné est chiffré avec la clé du service.
        """
        tgt = decrypt(self.tgs_key, ticket)
        print(f"[TGS] TGT for {tgt.get('client_id')!r}", flush=True)
        if tgt.get("kind") != "TGT":
            raise ApiError(400, "not a TGT")
        if tgt.get("tgs_id") != TGS_ID:
            raise ApiError(400, "wrong TGS in ticket")
        if abs(now() - tgt["issued_at"]) > tgt["lifetime"]:
            raise ApiError(400, "expired TGT")

        session_key = tgt["session_key"]
        auth = decrypt(session_key, authenticator)
        if auth.get("client_id") != tgt["client_id"]:
            raise ApiError(400, "authenticator does not match the ticket")
        if abs(now() - auth["timestamp"]) > MAX_CLOCK_SKEW:
            raise ApiError(400, "stale authenticator")
        replay_key = (auth["client_id"], auth["timestamp"], auth.get("nonce", ""))
        if not self.replay.check_and_store(replay_key):
            raise ApiError(403, "replay detected")
        if service_id != SERVICE_ID:
            raise ApiError(403, "unknown service")

        service_session_key = new_session_key()
        service_ticket = {
            "kind": "SERVICE_TICKET",
            "session_key": service_session_key,
            "client_id": tgt["client_id"],
            "service_id": SERVICE_ID,
            "issued_at": now(),
            "lifetime": TICKET_LIFETIME,
        }
        reply = {
            "ticket": encrypt(self.service_key, service_ticket),
            "encrypted_session_key": encrypt(
                session_key,
                {
                    "kind": "SESSION_KEY",
                    "session_key": service_session_key,
                    "service_id": SERVICE_ID,
                    "issued_at": now(),
                },
            ),
        }
        print(f"[TGS] service ticket issued for {tgt['client_id']}", flush=True)
        return reply


class FileService:
    """Service protégé.

    Il ne possède que la clé du service et applique sa propre politique d'accès.
    L'ACL est une décision d'autorisation, séparée de l'authentification : Bob
    peut prouver son identité sans avoir le droit d'ouvrir les fichiers.
    """

    def __init__(self, service_key, allowed_clients):
        self.service_key = service_key
        self.allowed_clients = allowed_clients
        self.replay = ReplayCache(MAX_CLOCK_SKEW)

    def access(self, ticket, authenticator):
        """Contrôle le ticket de service puis renvoie les fichiers et une preuve.

        La preuve est le timestamp de l'authenticator incrémenté et chiffré avec
        la clé de session : elle prouve au client que le service connaît cette
        clé (authentification mutuelle).
        """
        service_ticket = decrypt(self.service_key, ticket)
        print(
            f"[FILES] ticket for {service_ticket.get('client_id')!r}",
            flush=True,
        )
        if service_ticket.get("kind") != "SERVICE_TICKET":
            raise ApiError(400, "not a service ticket")
        if service_ticket.get("service_id") != SERVICE_ID:
            raise ApiError(400, "wrong service in ticket")
        if abs(now() - service_ticket["issued_at"]) > service_ticket["lifetime"]:
            raise ApiError(400, "expired service ticket")

        session_key = service_ticket["session_key"]
        auth = decrypt(session_key, authenticator)
        if auth.get("client_id") != service_ticket["client_id"]:
            raise ApiError(400, "authenticator does not match the ticket")
        if abs(now() - auth["timestamp"]) > MAX_CLOCK_SKEW:
            raise ApiError(400, "stale authenticator")
        replay_key = (auth["client_id"], auth["timestamp"], auth.get("nonce", ""))
        if not self.replay.check_and_store(replay_key):
            raise ApiError(403, "replay detected")

        if auth["client_id"] not in self.allowed_clients:
            print(f"[FILES] denied by policy: {auth['client_id']}", flush=True)
            raise ApiError(
                403,
                "access denied by application policy",
                client_id=auth["client_id"],
            )

        reply = {
            "ok": True,
            "message": "Access granted",
            "files": ["budget.xlsx", "notes.txt", "photo.png"],
            "server_proof": encrypt(
                session_key,
                {"timestamp": auth["timestamp"] + 1},
            ),
        }
        print(f"[FILES] access granted to {auth['client_id']}", flush=True)
        return reply


# Chaque objet ne reçoit que ses propres clés : le service ne peut pas déchiffrer
# un TGT, et l'AS ne peut pas déchiffrer un ticket de service.
AS = AuthenticationServer(CLIENT_KEYS, TGS_KEY)
TGS = TicketGrantingServer(TGS_KEY, SERVICE_KEY)
FILES = FileService(SERVICE_KEY, set(ALLOWED_CLIENTS))


class Handler(BaseHTTPRequestHandler):
    """Expose les trois services sous forme de trois endpoints JSON."""

    server_version = "MiniKerberos/1.0"

    def log_message(self, fmt, *args):
        print(f"[HTTP] {fmt % args}", flush=True)

    def _send(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length).decode())

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        """Route /as, /tgs et /files, puis traduit les erreurs en JSON.

        InvalidTag est traité à part : c'est le signal AES-GCM qu'un ticket ou
        un authenticator a été altéré, ou qu'une clé ne correspond pas.
        """
        try:
            body = self._read_json()
            if self.path == "/as":
                result = AS.issue_tgt(body["client_id"])
            elif self.path == "/tgs":
                result = TGS.issue_service_ticket(
                    body["ticket"],
                    body["authenticator"],
                    body["service_id"],
                )
            elif self.path == "/files":
                result = FILES.access(body["ticket"], body["authenticator"])
            else:
                self._send(404, {"error": "not found"})
                return
            self._send(200, result)
        except ApiError as exc:
            self._send(exc.status, exc.payload)
        except InvalidTag:
            print("[SERVER] decryption failed (tampered data or wrong key)", flush=True)
            self._send(
                400,
                {"error": "decryption failed (tampered data or wrong key)"},
            )
        except Exception as exc:
            print(f"[SERVER] error: {exc}", flush=True)
            self._send(400, {"error": str(exc)})


def main():
    """Démarre le serveur HTTP sur le port défini par PORT (8000 par défaut)."""
    port = int(os.environ.get("PORT", "8000"))
    print(f"[SERVER] listening on 0.0.0.0:{port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
