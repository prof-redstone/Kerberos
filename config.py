REALM = "MINI.TEST"

TGS_ID = "tgs"
SERVICE_ID = "files"

CLIENT_PASSWORDS = {
    "alice": "alice-password",
    "bob": "bob-password",
}

TGS_SECRET = "tgs-secret"
SERVICE_SECRET = "files-secret"

ALLOWED_CLIENTS = {"alice"}

TICKET_LIFETIME = 300
MAX_CLOCK_SKEW = 300
