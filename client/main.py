"""Demo client: runs the three Kerberos phases and prints the workflow."""

import os
import sys

from common.config import REALM, SERVICE_ID, TGS_ID
from common.crypto import decrypt, derive_key, encrypt
from common.protocol import HttpError, new_nonce, now, post_json, wait_for

CLIENT_ID = os.environ.get("CLIENT_ID", "alice")
PASSWORD = os.environ.get("PASSWORD", "alice-password")
REPLAY_DEMO = os.environ.get("REPLAY_DEMO", "0") == "1"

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

    client_key = derive_key(PASSWORD, f"{REALM}{CLIENT_ID}")

    banner(f"PHASE 1 - Authentication ({CLIENT_ID} -> Authentication Server)")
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

    banner(f"PHASE 2 - Authorization ({CLIENT_ID} -> Ticket Granting Server)")
    authenticator = encrypt(
        session_key_client_tgs,
        {
            "client_id": CLIENT_ID,
            "timestamp": now(),
            "nonce": new_nonce(),
        },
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

    banner(f"PHASE 3 - Service access ({CLIENT_ID} -> Service)")
    timestamp_5 = now()
    authenticator2 = encrypt(
        session_key_client_service,
        {
            "client_id": CLIENT_ID,
            "timestamp": timestamp_5,
            "nonce": new_nonce(),
        },
    )
    access_payload = {"ticket": service_ticket, "authenticator": authenticator2}
    try:
        access_reply = post_json(f"{SERVICE_URL}/access", access_payload)
    except HttpError as exc:
        if (
            exc.status == 403
            and exc.payload.get("error") == "access denied by application policy"
        ):
            print()
            print(f"Access denied: {exc.payload.get('error')}")
            print(f"Authenticated principal: {exc.payload.get('client_id')}")
            print("Kerberos authentication succeeded, but the application ACL refused this user.")
            return
        raise

    print("  5. sent: service ticket + authenticator")
    print("  6. received: server proof (timestamp + 1)")

    proof = decrypt(session_key_client_service, access_reply["server_proof"])
    if proof["timestamp"] != timestamp_5 + 1:
        raise RuntimeError("invalid server proof")

    print()
    print("Access granted.")
    print("Files:", ", ".join(access_reply["files"]))

    if REPLAY_DEMO:
        print()
        print("REPLAY DEMO - resending the exact same request")
        try:
            post_json(f"{SERVICE_URL}/access", access_payload)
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
    except Exception as exc:  # noqa: BLE001 - demo entry point
        print(f"\n[client] FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
