"""Paramètres partagés par le serveur et le client."""

# Realm logique du royaume simulé. Il entre dans le sel PBKDF2 : deux realms
# produiraient donc des clés différentes pour le même mot de passe.
REALM = "MINI.TEST"

# Identifiants des principals internes du royaume.
TGS_ID = "tgs"
SERVICE_ID = "files"

# Base de comptes du KDC. Le mot de passe ne circule jamais sur le réseau :
# il sert uniquement à dériver la clé de longue durée du client.
CLIENT_PASSWORDS = {
    "alice": "alice-password",
    "bob": "bob-password",
}

# Secrets des clés de longue durée du TGS et du service. Dans un vrai Kerberos,
# ils seraient générés hors ligne et conservés dans un keytab, pas dans le code.
TGS_SECRET = "tgs-secret"
SERVICE_SECRET = "files-secret"

# Politique applicative du service, distincte de l'authentification Kerberos :
# Bob peut s'authentifier mais n'a pas le droit d'accéder aux fichiers.
ALLOWED_CLIENTS = {"alice"}

# Durée de vie des tickets et tolérance de décalage d'horloge, en secondes.
TICKET_LIFETIME = 300
MAX_CLOCK_SKEW = 300
