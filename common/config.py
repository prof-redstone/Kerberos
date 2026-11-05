"""Shared constants for the mini-Kerberos demo."""

REALM = "MINI.TEST"

TGS_ID = "tgs"
SERVICE_ID = "fileserver"

CLIENT_PASSWORDS = {
    "alice": "alice-password",
    "bob": "bob-password",
}

TGS_SECRET = "tgs-secret"
SERVICE_SECRET = "fileserver-secret"

TICKET_LIFETIME = 300  # seconds
MAX_CLOCK_SKEW = 300   # seconds
