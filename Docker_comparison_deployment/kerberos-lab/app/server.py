"""Serveur TCP+TLS (option mTLS) et authentification GSSAPI Kerberos."""
import json
import os
import socketserver
import ssl
import sys
import gssapi
from protocol import recv_frame, send_frame

PORT = 8080
SERVICE = "HTTP@app.lab.test"
ALLOWED = {x.strip() for x in os.environ.get("ALLOWED_PRINCIPALS", "").split(",") if x.strip()}
REQUIRE_MTLS = os.environ.get("REQUIRE_MTLS", "0") == "1"


def tls_config():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain("/run/tls/app.crt", "/run/tls/app.key")
    if REQUIRE_MTLS:
        ctx.load_verify_locations(cafile="/run/trust/ca.crt")
        ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


TLS_CONTEXT = tls_config()


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        try:
            with TLS_CONTEXT.wrap_socket(self.request, server_side=True) as conn:
                conn.settimeout(10)
                # La verification TLS a deja eu lieu ici. GSSAPI garde sa verification independante.
                name = gssapi.Name(SERVICE, name_type=gssapi.NameType.hostbased_service)
                creds = gssapi.Credentials(name=name, usage="accept")
                context = gssapi.SecurityContext(creds=creds, usage="accept")
                for _ in range(10):
                    received = recv_frame(conn)
                    output = context.step(received)
                    send_frame(conn, output or b"")
                    if context.complete:
                        break
                if not context.complete:
                    raise ValueError("Contexte GSSAPI incomplet")
                principal = str(context.initiator_name)
                request = json.loads(context.decrypt(recv_frame(conn)).decode("utf-8"))
                if principal not in ALLOWED:
                    response = {"statut": "REFUSE", "utilisateur": principal, "raison": "Politique ACL applicative"}
                elif request.get("action") != "lire_rapport":
                    response = {"statut": "REFUSE", "utilisateur": principal, "raison": "Action interdite"}
                else:
                    response = {"statut": "AUTORISE", "utilisateur": principal,
                                "donnees": "Rapport de demonstration confidentiel"}
                send_frame(conn, context.encrypt(json.dumps(response, ensure_ascii=False).encode("utf-8")))
                print(f"tls={conn.version()} mtls={REQUIRE_MTLS} kerberos={principal} statut={response['statut']}", flush=True)
        except (OSError, ValueError, ConnectionError, ssl.SSLError, gssapi.exceptions.GSSError) as exc:
            print(f"Connexion refusee: {exc}", file=sys.stderr, flush=True)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with Server(("0.0.0.0", PORT), Handler) as server:
        print(f"Serveur TCP+TLS+GSSAPI sur :{PORT} ; mTLS={REQUIRE_MTLS}", flush=True)
        server.serve_forever()
