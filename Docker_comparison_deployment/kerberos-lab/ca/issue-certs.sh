#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "${PKI_WORKDIR:-/work}"
[[ -f private/ca.key && -f trust/ca.crt ]] || { echo 'Initialiser la CA d abord.' >&2; exit 1; }
for x in app-tls client-tls kdc-pkinit alice-pkinit; do
  if [[ -e private/$x.key || -e issued/$x.crt ]]; then
    echo "Refus d'ecraser $x. Verifier la procedure de rotation." >&2
    exit 1
  fi
done
make_cert() {
  local n="$1" cn="$2" ext="$3" section="$4"
  openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "private/$n.key"
  openssl req -new -sha256 -key "private/$n.key" -out "csr/$n.csr" \
    -subj "/CN=$cn/O=Kerberos PKI Laboratory"
  echo "Signature de $n : saisir la phrase de passe de la CA si demandee."
  env REALM=LAB.TEST CLIENT=alice openssl x509 -req -sha256 -days 365 \
    -in "csr/$n.csr" -CA trust/ca.crt -CAkey private/ca.key \
    -CAserial private/ca.srl -CAcreateserial -out "issued/$n.crt" \
    -extfile "${PKI_SCRIPTDIR:-/scripts}/$ext" -extensions "$section"
  chmod 0400 "private/$n.key"
  chmod 0644 "issued/$n.crt"
}
make_cert app-tls app.lab.test extensions.tls app_tls
make_cert client-tls client.lab.test extensions.tls client_tls
make_cert kdc-pkinit kdc.lab.test extensions.kdc kdc_cert
make_cert alice-pkinit alice extensions.client client_cert
# L'application est executee sous l'UID 10001 dans compose.yaml.
chown 10001:10001 private/app-tls.key
rm -f csr/*.csr
openssl verify -CAfile trust/ca.crt -purpose sslserver issued/app-tls.crt
openssl verify -CAfile trust/ca.crt -purpose sslclient issued/client-tls.crt
openssl verify -CAfile trust/ca.crt issued/kdc-pkinit.crt issued/alice-pkinit.crt
echo 'Certificats emis. Laisser la cle CA hors des conteneurs kdc/app/client.'
