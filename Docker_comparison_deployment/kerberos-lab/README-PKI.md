# Extension PKI de MIT Kerberos V5 — Debian + Docker Compose

> **Hypothèse** : ton projet de départ `mit-kerberos-lab` fonctionne déjà. Cette extension garde **exactement** le `name: mit-kerberos-lab` pour réutiliser le même volume KDC. Ne réinitialise **pas** la base et ne relance **pas** `ktadd`.
>
> Laboratoire uniquement : CA racine chiffrée mais les clés TLS/PKINIT non chiffrées sont montées en lecture seule dans les conteneurs. Les clés de service sont nécessaires au démarrage automatisé. La révocation CRL/OCSP n'est **pas** encore intégrée à la validation applicative.

## 0 — Préserver le projet déjà fonctionnel

Depuis le répertoire de ton projet existant :

```bash
cd ~/kerberos-lab
docker compose ps
docker compose exec kdc kadmin.local -q 'listprincs'
```

Sauvegarder **à froid** la base et le fichier stash :

```bash
mkdir -p backups && chmod 700 backups
docker compose stop app client kdc
docker compose cp kdc:/var/lib/krb5kdc ./backups/kdc-state
chmod -R go-rwx backups
```

> `backups/` contient des clés sensibles. Ne jamais publier ces sauvegardes. `docker compose cp` travaille aussi avec un conteneur arrêté, tant qu'il n'a pas été supprimé.

Extraire l'archive d'extension dans un répertoire temporaire puis **copier son contenu** dans le projet existant :

```bash
unzip ~/Téléchargements/kerberos-pki-extension.zip -d /tmp/kerberos-pki-update
cp -a /tmp/kerberos-pki-update/kerberos-pki-lab/. ~/kerberos-lab/
cd ~/kerberos-lab
```

La copie remplace les programmes et les fichiers de configuration, **mais ne supprime pas** les keytabs du dossier `secrets/`. Elle ne remplace pas non plus le volume Docker existant.

⚠️ **Ne pas lancer `docker compose up` avant l'émission des certificats** : les nouveaux montages TLS/PKINIT nécessitent des fichiers qui n'existent pas encore.

## 1 — Établir la CA

```bash
# Construire uniquement l'outil CA, sans démarrer le KDC
docker compose --profile pki build ca

# Initialiser la CA et définir une phrase de passe forte
docker compose --profile pki run --rm --no-deps ca /scripts/init-ca.sh
```

`run --rm` crée un conteneur ponctuel et l'efface ensuite ; `--no-deps` évite de démarrer les autres services ; `network_mode: none` empêche toute connexion réseau du conteneur CA au moment de l'émission.

Création :
- `pki/private/ca.key` : clé privée **chiffrée** de la CA, ne jamais la monter dans `kdc`, `client` ou `app`.
- `pki/trust/ca.crt` : certificat public racine, distribué aux machines/clients.

## 2 — Signer les certificats X.509

```bash
docker compose --profile pki run --rm --no-deps ca /scripts/issue-certs.sh
```

Il faut saisir la phrase de passe de la CA pour chaque signature. Le script refusera de remplacer des certificats déjà créés pour éviter des rotations involontaires.

| Certificat | Usage cryptographique | Clé privée |
|---|---|---|
| `app-tls.crt` | Serveur TLS, SAN `app.lab.test`, EKU `serverAuth` | `app-tls.key` |
| `client-tls.crt` | Client TLS, EKU `clientAuth` | `client-tls.key` |
| `kdc-pkinit.crt` | PKINIT KDC, SAN Kerberos `krbtgt/LAB.TEST@LAB.TEST` | `kdc-pkinit.key` |
| `alice-pkinit.crt` | PKINIT Alice, SAN Kerberos `alice@LAB.TEST` | `alice-pkinit.key` |

Les fichiers sont dans `pki/issued`, les clés dans `pki/private`, la racine dans `pki/trust`. La clé privée de l'application TLS est volontairement attribuée à UID 10001, car le conteneur `app` ne tourne pas sous root.

Vérifier les certificats avec l'outil CA :

```bash
docker compose --profile pki run --rm --no-deps ca \
  openssl verify -CAfile /work/trust/ca.crt -purpose sslserver /work/issued/app-tls.crt

docker compose --profile pki run --rm --no-deps ca \
  openssl x509 -in /work/issued/kdc-pkinit.crt -noout -text
```

L'extension PKINIT ASN.1 `otherName` peut être affichée par OpenSSL comme une valeur non décodée : ce n'est pas nécessairement une erreur.

## 3 — Construire et redémarrer KDC + application avec la PKI

```bash
docker compose config
docker compose build kdc app client
docker compose up -d kdc app client
docker compose ps
docker compose logs --tail=50 kdc app
```

Ce qui a changé :
- `kdc/Dockerfile` et `app/Dockerfile` ajoutent le paquet Debian `krb5-pkinit`.
- `config/kdc.conf` configure `pkinit_identity` (certificat + clé KDC) et `pkinit_anchors` (CA de confiance).
- `config/krb5.conf` configure la CA de confiance pour les clients PKINIT.
- `compose.yaml` monte les certificats TLS et PKINIT **individuellement**, sans donner accès à la clé de la CA.
- `app/server.py` et `app/client.py` encapsulent l'ancien flux TCP/GSSAPI dans TLS. Ce n'est **toujours pas** un serveur HTTP.

**Important :** une modification dans `app/server.py` exige de reconstruire l'image. Une modification de `REQUIRE_MTLS` exige de recréer les conteneurs ; la modification de `kdc.conf` exige de redémarrer le KDC.

## 4 — Vérifier TLS + GSSAPI sans certificat client

Par défaut `REQUIRE_MTLS=0` et `TLS_CLIENT_CERT=0` (variables Compose). Le client valide la chaîne CA **et** le SAN DNS `app.lab.test`.

```bash
docker compose exec client kdestroy || true
docker compose exec client kinit alice@LAB.TEST
docker compose exec client python3 client.py
```

Attendre `Connexion TLS verifiee: TLSv1.3` (ou TLSv1.2) puis `statut: AUTORISE`. Le journal de l'application affiche `tls=... mtls=False kerberos=alice@LAB.TEST`.

Pour vérifier le rejet d'un utilisateur non autorisé, utiliser `kdestroy`, puis `kinit bob@LAB.TEST`, puis `python3 client.py` : Bob doit être refusé **après** sa bonne authentification Kerberos.

## 5 — Activer mTLS

Sans toucher au `compose.yaml`, l'environnement Compose peut fournir les deux valeurs :

```bash
REQUIRE_MTLS=1 TLS_CLIENT_CERT=1 docker compose up -d --force-recreate app client
```

Les variables au-dessus sont utilisées **lors de la création des conteneurs** ; elles ne sont pas simplement transmises à une commande `exec` ultérieure.

Tester Alice :

```bash
docker compose exec client kinit alice@LAB.TEST
docker compose exec client python3 client.py
```

L'application doit afficher `mtls=True`. Le certificat mTLS prouve ici l'identité *machine* `client.lab.test`, tandis que GSSAPI authentifie Alice. Le code ne lie pas ces deux identités à une même personne.

Test négatif : désactiver uniquement le certificat côté client (sans désactiver l'obligation sur le serveur) :

```bash
REQUIRE_MTLS=1 TLS_CLIENT_CERT=0 docker compose up -d --force-recreate app client
docker compose exec client kinit alice@LAB.TEST
docker compose exec client python3 client.py
```

Le handshake TLS ou le premier échange après handshake doit échouer. Pour rétablir mTLS :

```bash
REQUIRE_MTLS=1 TLS_CLIENT_CERT=1 docker compose up -d --force-recreate app client
```

> Pour des redémarrages ultérieurs, les valeurs de variables doivent encore être fournies, par exemple dans un fichier `.env` **non commité** : `REQUIRE_MTLS=1` et `TLS_CLIENT_CERT=1`. Le `compose.yaml` prend 0 comme valeur par défaut.

## 6 — Activer PKINIT (certificat -> TGT Kerberos)

Dans le KDC, le principal existant Alice doit encore exiger la préauthentification :

```bash
docker compose exec kdc kadmin.local -q 'getprinc alice'
docker compose exec kdc kadmin.local -q 'modprinc +requires_preauth alice'
```

Pour effectuer le test **explicitement avec le certificat d'Alice**, sans supprimer sa possibilité de se connecter par mot de passe :

```bash
docker compose exec client kdestroy
docker compose exec -e KRB5_TRACE=/dev/stderr client \
  kinit -X 'X509_user_identity=FILE:/run/pkinit/alice.crt,/run/pkinit/alice.key' alice@LAB.TEST

docker compose exec client klist -f -e
docker compose exec client python3 client.py
```

`-X` transmet un attribut au module PKINIT. **Observe la trace et vérifie la présence de PKINIT** : ne conclus pas à sa réussite simplement parce que `klist` contient un TGT (un `kinit` ordinaire peut aussi en produire un). Le certificat du KDC contient un EKU PKINIT KDC et le SAN ASN.1 `krbtgt/LAB.TEST@LAB.TEST`, tandis que celui d'Alice contient un EKU PKINIT client et le SAN `alice@LAB.TEST`.

La configuration conserve le mot de passe Kerberos d'Alice comme solution de repli. Pour une architecture *certificat uniquement*, prévoir une politique distincte une fois PKINIT validé.

## 7 — Dépannage

| Symptôme | Vérification |
|---|---|
| `Is a directory` lors du montage | Certificat non émis avant de créer les conteneurs ; retirer les répertoires accidentels uniquement après inspection |
| `Permission denied` sur `app.key` | Vérifier l'UID 10001 et la permission 0400 du fichier |
| `certificate verify failed` | Vérifier la CA, les dates du certificat, SAN `app.lab.test` et EKU |
| `TLSV1_ALERT...` | mTLS requis mais certificat client absent, incorrect ou non fiable |
| `No matching key in keytab` | La keytab GSSAPI existante reste obligatoire, ne pas la remplacer par la clé TLS |
| `Preauthentication failed` / `PKINIT` absent | Vérifier `krb5-pkinit`, les extensions de certificats, la CA, l'association au principal et les logs KDC |
| `Cannot contact KDC` | Vérifier DNS Docker `kdc.lab.test`, port TCP 88, réseau et horloge |

Logs :

```bash
docker compose logs --tail=100 kdc app
docker compose exec client klist -f -e
```

## 8 — Limites / sécurité

- **Jamais** utiliser `docker compose down -v` pour ce projet : cela supprime le volume de la base Kerberos.
- Le code utilise une CA racine directement émettrice : en production, utiliser une racine hors ligne et une CA intermédiaire.
- **Révocation non implémentée** : la vérification de chaîne CA et de date des certificats n'est pas une vérification CRL/OCSP. Ajouter une base de certificats émis, une CRL, son renouvellement et son contrôle par TLS et PKINIT avant de prétendre gérer la révocation.
- `TLS_CLIENT_CERT=1` fournit un certificat client *machine*. Le programme n'associe pas automatiquement l'identité X.509 `client.lab.test` au principal Kerberos `alice@LAB.TEST`.
- La CA n'est pas un service réseau : elle est exécutée ponctuellement via `docker compose run`, avec `network_mode: none`.
- Les clés privées sont protégées par les permissions Unix, **mais ne sont pas protégées contre root ou contre une personne contrôlant Docker**.
- Si tu fais un essai sur une autre machine, adapte `app.lab.test`, le realm et les SAN dans les scripts et les configurations en les gardant cohérents.

## Documentation officielle

- [MIT Kerberos — PKINIT](https://web.mit.edu/kerberos/krb5-latest/doc/admin/pkinit.html)
- [Debian — krb5-pkinit](https://packages.debian.org/bookworm/krb5-pkinit)
- [Python — SSLContext / mTLS](https://docs.python.org/3/library/ssl.html)
