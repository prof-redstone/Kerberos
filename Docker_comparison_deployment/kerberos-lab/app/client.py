"""Client TLS + Kerberos GSSAPI apres kinit (ou PKINIT)."""
import json
import os
import socket
import ssl
import gssapi
from protocol import recv_frame, send_frame

SERVICE = "HTTP@app.lab.test"


def tls_config():
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile="/run/trust/ca.crt")
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    # hostname checking activee par defaut dans create_default_context.
    if os.environ.get("TLS_CLIENT_CERT", "0") == "1":
        ctx.load_cert_chain("/run/tls/client.crt", "/run/tls/client.key")
    return ctx


def main():
    server_name = gssapi.Name(SERVICE, name_type=gssapi.NameType.hostbased_service)
    context = gssapi.SecurityContext(
        name=server_name, usage="initiate", mech=gssapi.MechType.kerberos,
        flags=[gssapi.RequirementFlag.mutual_authentication,
               gssapi.RequirementFlag.confidentiality,
               gssapi.RequirementFlag.integrity,
               gssapi.RequirementFlag.replay_detection],
    )
    with socket.create_connection(("app.lab.test", 8080), timeout=10) as raw:
        with tls_config().wrap_socket(raw, server_hostname="app.lab.test") as conn:
            conn.settimeout(10)
            print(f"Connexion TLS verifiee: {conn.version()}")
            token = context.step()
            for _ in range(10):
                send_frame(conn, token or b"")
                reply = recv_frame(conn)
                if context.complete:
                    if reply:
                        context.step(reply)
                    break
                token = context.step(reply or None)
                if context.complete:
                    break
            if not context.complete:
                raise RuntimeError("Echange GSSAPI incomplet")
            request = {"action": "lire_rapport"}
            send_frame(conn, context.encrypt(json.dumps(request).encode("utf-8")))
            response = json.loads(context.decrypt(recv_frame(conn)).decode("utf-8"))
            print(json.dumps(response, ensure_ascii=False, indent=2))
            if response.get("statut") != "AUTORISE":
                raise SystemExit(2)


if __name__ == "__main__":
    main()
