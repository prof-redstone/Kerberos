"""Mini Kerberos KDC: one process exposing the AS and TGS endpoints."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common.config import (
    CLIENT_PASSWORDS,
    MAX_CLOCK_SKEW,
    REALM,
    SERVICE_ID,
    SERVICE_SECRET,
    TGS_ID,
    TGS_SECRET,
    TICKET_LIFETIME,
)
from common.crypto import decrypt, derive_key, encrypt
from common.protocol import new_session_key, now
from common.replay import ReplayCache

CLIENT_KEYS = {
    client_id: derive_key(password, f"{REALM}{client_id}")
    for client_id, password in CLIENT_PASSWORDS.items()
}
TGS_KEY = derive_key(TGS_SECRET, f"{REALM}{TGS_ID}")
SERVICE_KEY = derive_key(SERVICE_SECRET, f"{REALM}{SERVICE_ID}")

TGS_REPLAY_CACHE = ReplayCache(MAX_CLOCK_SKEW)


class KdcHandler(BaseHTTPRequestHandler):
    server_version = "MiniKDC/0.2"

    def log_message(self, fmt, *args):
        print(f"[KDC] {fmt % args}", flush=True)

    def _send(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "service": "kdc"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        try:
            payload = self._read_json()
            if self.path == "/as":
                self._handle_as(payload)
            elif self.path == "/tgs":
                self._handle_tgs(payload)
            else:
                self._send(404, {"error": "not found"})
        except Exception as exc:  # noqa: BLE001 - demo: return the error to the caller
            print(f"[KDC] error: {exc}", flush=True)
            self._send(400, {"error": str(exc)})

    # -- Phase 1: Authentication Server ----------------------------------
    def _handle_as(self, payload):
        client_id = payload.get("client_id")
        print(f"[AS] request from {client_id!r}", flush=True)
        client_key = CLIENT_KEYS.get(client_id)
        if client_key is None:
            self._send(403, {"error": "unknown client"})
            return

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
            "ticket": encrypt(TGS_KEY, tgt),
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
        print(f"[AS] issued a TGT for {client_id}", flush=True)
        self._send(200, reply)

    # -- Phase 2: Ticket Granting Server ---------------------------------
    def _handle_tgs(self, payload):
        tgt = decrypt(TGS_KEY, payload["ticket"])
        print(f"[TGS] TGT for {tgt.get('client_id')!r}", flush=True)
        if tgt.get("kind") != "TGT":
            raise ValueError("not a TGT")
        if tgt.get("tgs_id") != TGS_ID:
            raise ValueError("wrong TGS in ticket")
        if abs(now() - tgt["issued_at"]) > tgt["lifetime"]:
            raise ValueError("expired TGT")

        session_key = tgt["session_key"]
        authenticator = decrypt(session_key, payload["authenticator"])
        if authenticator.get("client_id") != tgt["client_id"]:
            raise ValueError("authenticator does not match the ticket")
        if abs(now() - authenticator["timestamp"]) > MAX_CLOCK_SKEW:
            raise ValueError("stale authenticator (possible replay)")

        replay_key = (
            authenticator["client_id"],
            authenticator["timestamp"],
            authenticator.get("nonce", ""),
        )
        if not TGS_REPLAY_CACHE.check_and_store(replay_key):
            self._send(403, {"error": "replay detected"})
            return

        service_id = payload.get("service_id")
        if service_id != SERVICE_ID:
            self._send(403, {"error": "unknown service"})
            return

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
            "ticket": encrypt(SERVICE_KEY, service_ticket),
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
        print(f"[TGS] issued a service ticket to {tgt['client_id']}", flush=True)
        self._send(200, reply)


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), KdcHandler)
    print(f"[KDC] listening on 0.0.0.0:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
