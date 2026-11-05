"""Demo client: runs the three Kerberos phases and prints the workflow."""

import os
import sys

from common.fake_crypto import decrypt, derive_key, encrypt
from common.protocol import now, post_json, wait_for

CLIENT_ID = "alice"
PASSWORD = "alice-password"
TGS_ID = "tgs"
SERVICE_ID = "fileserver"

KDC_URL = os.environ.get("KDC_URL", "http://localhost:8080")
SERVICE_URL = os.environ.get("SERVICE_URL", "http://localhost:8081")


def banner(title):
    print()
    print("=" * 72)
    print(title)
    print("=" * 72, flush=True)


def main():
    print(f"Waiting for {KDC_URL} and {SERVICE_URL} ...", flush=True)
    wait_for(f"{KDC_URL}/health")
    wait_for(f"{SERVICE_URL}/health")

    client_key = derive_key(PASSWORD)

    banner("PHASE 1 - Authentication (client -> Authentication Server)")
    as_reply = post_json(
        f"{KDC_URL}/as",
        {"client_id": CLIENT_ID, "tgs_id": TGS_ID, "timestamp": now()},
    )
    print("  1. sent: client id, TGS id, timestamp")
    print("  2. received: Ticket Granting Ticket + encrypted session key")
    tgt = as_reply["ticket"]
    session = decrypt(client_key, as_reply["encrypted_session_key"])
    session_key_client_tgs = session["session_key"]
    print(f"     session key client<->TGS: {session_key_client_tgs[:8]}...")

    banner("PHASE 2 - Authorization (client -> Ticket Granting Server)")
    authenticator = encrypt(
        session_key_client_tgs,
        {"client_id": CLIENT_ID, "timestamp": now()},
    )
    tgs_reply = post_json(
        f"{KDC_URL}/tgs",
        {
            "ticket": tgt,
            "authenticator": authenticator,
            "service_id": SERVICE_ID,
        },
    )
    print("  3. sent: TGT + authenticator + service id")
    print("  4. received: service ticket + encrypted session key")
    service_session = decrypt(
        session_key_client_tgs, tgs_reply["encrypted_session_key"]
    )
    session_key_client_service = service_session["session_key"]
    service_ticket = tgs_reply["ticket"]
    print(f"     session key client<->service: {session_key_client_service[:8]}...")

    banner("PHASE 3 - Service access (client -> Service)")
    timestamp_5 = now()
    authenticator2 = encrypt(
        session_key_client_service,
        {"client_id": CLIENT_ID, "timestamp": timestamp_5},
    )
    access_reply = post_json(
        f"{SERVICE_URL}/access",
        {"ticket": service_ticket, "authenticator": authenticator2},
    )
    print("  5. sent: service ticket + authenticator")
    print("  6. received: server proof (timestamp + 1)")

    proof = decrypt(session_key_client_service, access_reply["server_proof"])
    if proof["timestamp"] != timestamp_5 + 1:
        raise RuntimeError("invalid server proof")

    print()
    print("Access granted.")
    print("Files:", ", ".join(access_reply["files"]))
    print("Workflow complete.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - demo entry point
        print(f"\n[client] FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
