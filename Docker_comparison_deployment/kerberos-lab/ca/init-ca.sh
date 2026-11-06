#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "${PKI_WORKDIR:-/work}"
mkdir -p private issued trust csr
chmod 0700 private
if [[ -e private/ca.key || -e trust/ca.crt ]]; then
  echo 'CA deja initialisee: ne pas ecraser la cle racine.' >&2
  exit 1
fi
echo 'Definir une phrase de passe pour la CLE CA (ne pas utiliser le mot de passe Kerberos).'
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -aes-256-cbc -out private/ca.key
openssl req -new -x509 -sha256 -days 3650 -key private/ca.key \
  -out trust/ca.crt -subj '/CN=LAB.TEST Root CA/O=Kerberos PKI Laboratory' \
  -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' \
  -addext 'keyUsage=critical,keyCertSign,cRLSign' \
  -addext 'subjectKeyIdentifier=hash'
chmod 0400 private/ca.key
chmod 0644 trust/ca.crt
echo 'CA creee : /work/trust/ca.crt'
openssl x509 -in trust/ca.crt -noout -subject -issuer -dates
