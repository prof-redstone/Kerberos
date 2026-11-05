"""Mini Kerberos KDC: one process exposing the AS and TGS endpoints."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common.fake_crypto import decrypt, derive_key, encrypt
from common.protocol import new_session_key, now

CLIENT_ID = "alice"
CLIENT_KEY = derive_key("alice-password")

TGS_ID = "tgs"
TGS_KEY = derive_key("tgs-secret")

SERVICE_ID = "fileserver"
SERVICE_KEY = derive_key("fileserver-secret")

TICKET_LIFETIME = 300  # seconds
MAX_CLOCK_SKEW = 300   # seconds


class KdcHandler(BaseHTTPRequestHandler):
    server_version = "MiniKDC/0.1"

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
        if client_id != CLIENT_ID:
            self._send(403, {"error": "unknown client"})
            return

        session_key = new_session_key()
        tgt = {
            "kind": "TGT",
            "session_key": session_key,
            "client_id": CLIENT_ID,
            "tgs_id": TGS_ID,
            "issued_at": now(),
            "lifetime": TICKET_LIFETIME,
        }
        reply = {
            "ticket": encrypt(TGS_KEY, tgt),
            "encrypted_session_key": encrypt(
                CLIENT_KEY,
                {
                    "kind": "SESSION_KEY",
                    "session_key": session_key,
                    "tgs_id": TGS_ID,
                    "issued_at": now(),
                },
            ),
        }
        print("[AS] issued a TGT", flush=True)
        self._send(200, reply)

    # -- Phase 2: Ticket Granting Server ---------------------------------
    def _handle_tgs(self, payload):
        tgt = decrypt(TGS_KEY, payload["ticket"])
        print(f"[TGS] TGT for {tgt.get('client_id')!r}", flush=True)
        if tgt.get("kind") != "TGT":
            raise ValueError("not a TGT")
        if now() - tgt["issued_at"] > tgt["lifetime"]:
            raise ValueError("expired TGT")

        session_key = tgt["session_key"]
        authenticator = decrypt(session_key, payload["authenticator"])
        if authenticator.get("client_id") != tgt["client_id"]:
            raise ValueError("authenticator does not match the ticket")
        if now() - authenticator["timestamp"] > MAX_CLOCK_SKEW:
            raise ValueError("stale authenticator (possible replay)")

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
        print("[TGS] issued a service ticket", flush=True)
        self._send(200, reply)


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), KdcHandler)
    print(f"[KDC] listening on 0.0.0.0:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
