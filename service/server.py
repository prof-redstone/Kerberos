"""Protected service: checks a service ticket and an authenticator."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common.fake_crypto import decrypt, derive_key, encrypt
from common.protocol import now

SERVICE_ID = "fileserver"
SERVICE_KEY = derive_key("fileserver-secret")
MAX_CLOCK_SKEW = 300  # seconds

FILES = ["budget.xlsx", "notes.txt", "photo.png"]


class ServiceHandler(BaseHTTPRequestHandler):
    server_version = "MiniFileServer/0.1"

    def log_message(self, fmt, *args):
        print(f"[SERVICE] {fmt % args}", flush=True)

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
            self._send(200, {"status": "ok", "service": "fileserver"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/access":
            self._send(404, {"error": "not found"})
            return
        try:
            self._handle_access(self._read_json())
        except Exception as exc:  # noqa: BLE001 - demo: return the error to the caller
            print(f"[SERVICE] error: {exc}", flush=True)
            self._send(400, {"error": str(exc)})

    def _handle_access(self, payload):
        ticket = decrypt(SERVICE_KEY, payload["ticket"])
        print(f"[SERVICE] ticket for {ticket.get('client_id')!r}", flush=True)
        if ticket.get("kind") != "SERVICE_TICKET":
            raise ValueError("not a service ticket")
        if now() - ticket["issued_at"] > ticket["lifetime"]:
            raise ValueError("expired service ticket")

        session_key = ticket["session_key"]
        authenticator = decrypt(session_key, payload["authenticator"])
        if authenticator.get("client_id") != ticket["client_id"]:
            raise ValueError("authenticator does not match the ticket")
        if now() - authenticator["timestamp"] > MAX_CLOCK_SKEW:
            raise ValueError("stale authenticator (possible replay)")

        reply = {
            "ok": True,
            "message": "Access granted",
            "files": FILES,
            "server_proof": encrypt(
                session_key,
                {"timestamp": authenticator["timestamp"] + 1},
            ),
        }
        print("[SERVICE] access granted", flush=True)
        self._send(200, reply)


def main():
    port = int(os.environ.get("PORT", "8081"))
    server = ThreadingHTTPServer(("0.0.0.0", port), ServiceHandler)
    print(f"[SERVICE] listening on 0.0.0.0:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
