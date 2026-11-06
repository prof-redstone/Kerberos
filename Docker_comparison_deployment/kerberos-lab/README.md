# Laboratoire MIT Kerberos V5 + PKI OpenSSL — installation complète

Infrastructure d'authentification Kerberos V5 avec **KDC MIT**, application **Python GSSAPI**, **CA OpenSSL**, **TLS/mTLS** et **PKINIT**, déployée sur **Debian avec Docker Compose**.

Ce README permet de **partir d'une Debian sans projet déployé et d'aller jusqu'aux tests**. Il contient aussi une procédure pour reprendre une installation Kerberos déjà fonctionnelle.

> **Important :** l'application est un **serveur TCP Python protégé par TLS et GSSAPI**, **pas** un serveur HTTP. Le nom de principal `HTTP/app.lab.test@LAB.TEST` est une convention Kerberos réutilisée par le code.
>
> **Ne jamais exécuter `docker compose down -v` si tu souhaites conserver la base KDC.** Ne pas publier les clés privées, keytabs ou sauvegardes sur GitHub.

## Guides disponibles

- **[README.md](README.md)** — installation depuis zéro, commandes à exécuter et validation de l'ensemble.
- **[README-PKI.md](README-PKI.md)** — guide détaillé de la PKI : certificats, TLS, tests mTLS, PKINIT, contrôle de la CA, dépannage et renouvellement.

## 1. Résultat attendu

```text
                  CA OpenSSL (opérations ponctuelles)
                         |  signe les certificats
            +------------+----------------+
            |                             |
   kdc.lab.test                       app.lab.test
   MIT Kerberos V5                    TCP + TLS/mTLS
   AS / TGS / PKINIT                  + GSSAPI + ACL
            ^                             ^
            | tickets Kerberos            | connexion TLS + jetons GSSAPI
            +------------ client.lab.test -+
                         Alice / Bob

   Réseau Docker interne : labnet
   Données persistantes : volume kdc-db
```

| Service Compose | Rôle | Ports internes principaux |
| --- | --- | --- |
| `kdc` | Délivre les tickets et administre le realm `LAB.TEST` | TCP/UDP 88, TCP 749 |
| `app` | Vérifie GSSAPI, décide l'accès d'Alice/Bob, fournit TLS/mTLS | TCP 8080 |
| `client` | Exécute `kinit`, `klist`, `client.py` et PKINIT | Client sortant |
| `ca` (profil `pki`) | Génère et signe les certificats, sans accès réseau | Aucun |

Le KDC authentifie Alice et Bob. L'application autorise **Alice** et refuse **Bob** via `ALLOWED_PRINCIPALS=alice@LAB.TEST`. Le certificat mTLS identifie ici le **client machine** ; GSSAPI identifie l'**utilisateur Kerberos**.

## 2. Structure du dépôt

```text
.
├── app/
│   ├── Dockerfile
│   ├── server.py
│   ├── client.py
│   └── protocol.py
├── ca/
│   ├── Dockerfile
│   ├── init-ca.sh
│   ├── issue-certs.sh
│   ├── extensions.tls
│   ├── extensions.kdc
│   └── extensions.client
├── config/
│   ├── krb5.conf
│   ├── kdc.conf
│   └── kadm5.acl
├── kdc/
│   ├── Dockerfile
│   └── start-kdc.sh
├── compose.yaml
├── .gitignore
├── .dockerignore
├── README.md
└── README-PKI.md
```

Les dossiers suivants **n'apparaissent normalement pas sur GitHub** :

```text
pki/                  # certificats générés, y compris les clés privées
secrets/keytabs/      # clé(s) secrète(s) des services Kerberos
backups/              # copies de la base KDC et du stash
.env                  # variables Compose locales, si utilisé
```

Les scripts de génération sont dans `ca/` et les données générées dans `pki/`. C'est normal de ne pas voir `pki/` dans le dépôt Git.

## 3. Prérequis sur Debian

Debian 12 ou 13 est adapté au projet. Prévoir environ **2 vCPU, 4 Go de RAM et 15–20 Go de stockage**. Une horloge correcte est indispensable à Kerberos.

```bash
cat /etc/os-release   # Vérifier la version et le nom de code Debian
date -u               # Contrôler l'heure en UTC
```

Vérifier les outils :

```bash
docker --version
docker compose version
sudo docker info
```

Si Docker fonctionne déjà, **passer à la section 4**. Sinon :

```bash
sudo apt update
sudo apt install -y ca-certificates curl git unzip openssl

sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
```

> En cas de Docker déjà installé via `docker.io`, vérifier les conflits de paquets avant de passer au dépôt officiel Docker. Voir la [procédure officielle Debian](https://docs.docker.com/engine/install/debian/).

Toutes les commandes de ce guide utilisent **`sudo docker compose`**, car Docker peut refuser l'accès à `/var/run/docker.sock` à un utilisateur ordinaire. Si ton compte est déjà autorisé à utiliser Docker, tu peux retirer `sudo`.

## 4. Récupérer le projet

Depuis Debian, cloner le dépôt GitHub qui contient les fichiers ci-dessus (remplacer l'URL par celle **de ton dépôt**) :

```bash
cd ~
git clone URL_DE_TON_DEPOT_GITHUB kerberos-lab
cd ~/kerberos-lab
```

Si le dépôt est **déjà présent** :

```bash
cd ~/kerberos-lab
git pull --ff-only
```

Vérifier que tu es à la racine du projet :

```bash
pwd
ls -la
sudo docker compose config --services
```

Services attendus : `kdc`, `app`, `client` et `ca` (ce dernier s'utilise avec le profil `pki`). Si `ca` est absent du projet, il manque la version PKI du `compose.yaml`.

Créer les dossiers locaux ignorés par Git :

```bash
mkdir -p secrets/keytabs pki backups
chmod 700 backups
sudo docker compose config --quiet
```

`config --quiet` contrôle la syntaxe Compose. Il ne prouve pas que les certificats ou le KDC existent déjà.

## 5. Choisir ton point de départ

### A — Première installation, KDC inexistant

Suivre les sections **6 → 12 dans l'ordre**. Le Compose étendu monte déjà des fichiers de certificats dans le KDC, l'application et le client. Il faut donc **créer la CA et les certificats avant l'initialisation du KDC**.

### B — KDC Kerberos déjà fonctionnel, ajout de la PKI

**Ne pas lancer `kdb5_util create -s`, `addprinc` ou `ktadd` une nouvelle fois.**

1. Vérifier le nom du projet Compose : `sudo docker compose config --format json | grep 'mit-kerberos-lab'` (ou consulter l'en-tête `name:` de `compose.yaml`).
2. Si l'ancien service KDC est encore démarré, vérifier les comptes :

   ```bash
   sudo docker compose exec kdc kadmin.local -q 'listprincs'
   ```

3. Sauvegarder le KDC existant, sa keytab et les configurations **avant de remplacer les sources** :

   ```bash
   mkdir -p backups
   chmod 700 backups
   sudo docker compose stop app client kdc
   sudo docker compose cp kdc:/var/lib/krb5kdc ./backups/krb5kdc
   sudo cp -a secrets/keytabs backups/keytabs
   cp -a compose.yaml config backups/
   sudo chmod -R go-rwx backups
   ```

4. Mettre à jour les fichiers sources vers la version PKI **sans effacer** `secrets/`, `backups/` ni le volume Docker. Vérifier que `name: mit-kerberos-lab` est conservé.
5. Aller à la section **6**, émettre les certificats, construire les images et démarrer à la section **9**. **Ignorer toute la section 8** (création de la base/comptes/keytab).

> Le nom du projet doit rester `mit-kerberos-lab` pour retrouver le volume existant `mit-kerberos-lab_kdc-db`. Vérifier avec `sudo docker volume ls`. En cas de changement de nom de projet, ne jamais initialiser automatiquement une nouvelle base en pensant utiliser l'ancienne.

## 6. Créer la CA OpenSSL (obligatoire avant de lancer les autres services)

Construire l'image CA :

```bash
sudo docker compose --profile pki build ca
```

Créer la CA racine **une seule fois** :

```bash
sudo docker compose --profile pki run --rm --no-deps \
  ca /scripts/init-ca.sh
```

Choisir une **phrase de passe forte pour la clé privée de CA**. Le script crée :

```text
pki/private/ca.key   # clé privée chiffrée — strictement confidentielle
pki/trust/ca.crt     # certificat public de la CA
```

Vérifier :

```bash
sudo ls -l pki/private/ca.key pki/trust/ca.crt
openssl x509 -in pki/trust/ca.crt -noout -subject -issuer -dates
```

Si la CA existe déjà, **ne pas rejouer `init-ca.sh`**. Le script refuse d'écraser la clé racine.

## 7. Émettre les certificats TLS et PKINIT

```bash
sudo docker compose --profile pki run --rm --no-deps \
  ca /scripts/issue-certs.sh
```

La phrase de passe de la CA pourra être demandée plusieurs fois. Le script crée les **quatre paires clé/certificat** suivantes :

| Certificat dans `pki/issued/` | Clé dans `pki/private/` | Usage |
| --- | --- | --- |
| `app-tls.crt` | `app-tls.key` | TLS du serveur `app.lab.test` |
| `client-tls.crt` | `client-tls.key` | mTLS du client machine |
| `kdc-pkinit.crt` | `kdc-pkinit.key` | Identité PKINIT du KDC |
| `alice-pkinit.crt` | `alice-pkinit.key` | Authentification PKINIT d'Alice |

Le script empêche l'écrasement accidentel des clés/certificats existants. **Ne pas le rejouer pour un redémarrage normal**.

Vérifier au minimum le serveur TLS :

```bash
openssl verify -CAfile pki/trust/ca.crt \
  -purpose sslserver -verify_hostname app.lab.test \
  pki/issued/app-tls.crt
```

Résultat attendu : `pki/issued/app-tls.crt: OK`.

Pour les détails des extensions X.509, voir [README-PKI.md — Certificats](README-PKI.md#2--créer-et-vérifier-les-certificats).

## 8. Initialiser le KDC (uniquement sur une nouvelle installation)

Construire les images :

```bash
sudo docker compose build kdc app client
```

Créer la base KDC et le fichier stash de la clé maître :

```bash
sudo docker compose run --rm --no-deps kdc \
  kdb5_util create -s
```

La commande demande un **mot de passe maître Kerberos**, différent de la phrase de passe de la CA. Ne pas l'enregistrer dans Compose ou Git.

Démarrer le KDC :

```bash
sudo docker compose up -d kdc
sudo docker compose ps
sudo docker compose logs --tail=50 kdc
```

Créer l'administrateur (mot de passe demandé) :

```bash
sudo docker compose exec kdc kadmin.local \
  -q 'addprinc admin/admin'
```

Créer la politique utilisateurs :

```bash
sudo docker compose exec kdc kadmin.local \
  -q 'addpol -minlength 12 -minclasses 3 -maxfailure 5 -failurecountinterval "10 minutes" -lockoutduration "10 minutes" utilisateurs'
```

Créer Alice et Bob (mots de passe distincts demandés) :

```bash
sudo docker compose exec kdc kadmin.local \
  -q 'addprinc +requires_preauth -policy utilisateurs alice'

sudo docker compose exec kdc kadmin.local \
  -q 'addprinc +requires_preauth -policy utilisateurs bob'
```

Créer l'identité Kerberos du service puis exporter sa keytab :

```bash
sudo docker compose exec kdc kadmin.local \
  -q 'addprinc -randkey HTTP/app.lab.test'

sudo docker compose exec kdc kadmin.local \
  -q 'ktadd -k /exports/http.keytab HTTP/app.lab.test'

sudo docker compose exec kdc chown 10001:10001 /exports/http.keytab
sudo docker compose exec kdc chmod 0400 /exports/http.keytab
```

Vérifier les comptes et la keytab :

```bash
sudo docker compose exec kdc kadmin.local -q 'listprincs'
sudo docker compose exec kdc klist -k -e /exports/http.keytab
```

> `ktadd` **régénère par défaut les clés de service** et peut modifier le KVNO. Ne pas réexécuter cette commande si la keytab existe déjà et fonctionne.

## 9. Construire et démarrer l'ensemble

Si tu viens d'ajouter la PKI à un KDC existant, construis les images modifiées maintenant :

```bash
sudo docker compose build kdc app client
```

Par défaut, le Compose utilise **TLS sans certificat client obligatoire** (`REQUIRE_MTLS=0`, `TLS_CLIENT_CERT=0`) :

```bash
sudo docker compose up -d kdc app client
sudo docker compose ps
sudo docker compose logs --tail=50 kdc app
```

Si des images ont été reconstruites mais que les conteneurs n'ont pas été recréés, utiliser :

```bash
sudo docker compose up -d --force-recreate kdc app client
```

Vérifier dans les journaux de `app` : `Serveur TCP+TLS+GSSAPI sur :8080 ; mTLS=False`.

## 10. Tester les tickets Kerberos et TLS/GSSAPI

**Alice (accès attendu) :**

```bash
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client klist
sudo docker compose exec client python3 client.py
sudo docker compose exec client klist
```

Résultat attendu : connexion `TLSv1.3` ou `TLSv1.2`, puis JSON `"statut": "AUTORISE"` avec `"utilisateur": "alice@LAB.TEST"`. `klist` doit afficher un TGT `krbtgt/LAB.TEST@LAB.TEST`, puis un ticket `HTTP/app.lab.test@LAB.TEST`.

**Bob (refus applicatif attendu) :**

```bash
sudo docker compose exec client kdestroy
sudo docker compose exec client kinit bob@LAB.TEST
sudo docker compose exec client python3 client.py
```

Résultat attendu : `"statut": "REFUSE"`, code de sortie **2** du script client. Bob est **authentifié** par Kerberos, mais **non autorisé** par l'application.

**Sans ticket :**

```bash
sudo docker compose exec client kdestroy
sudo docker compose exec client python3 client.py
```

L'authentification GSSAPI doit échouer ; la connexion TLS seule ne suffit pas.

## 11. Tester mTLS (certificats clients)

Les variables Compose sont définies au **moment de la création** des conteneurs :

| `REQUIRE_MTLS` serveur | `TLS_CLIENT_CERT` client | Attendu |
| --- | --- | --- |
| `0` | `0` | TLS simple + GSSAPI fonctionne |
| `1` | `1` | mTLS + GSSAPI fonctionne |
| `1` | `0` | Connexion **refusée** avant l'accès applicatif |

**Test mTLS réussi :**

```bash
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=1 \
  docker compose up -d --force-recreate app client

sudo docker compose exec app printenv REQUIRE_MTLS
sudo docker compose exec client printenv TLS_CLIENT_CERT
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client python3 client.py
```

Les deux `printenv` doivent afficher `1` ; le JSON doit afficher `AUTORISE`.

**Test refus : serveur exige un certificat, client sans certificat :**

```bash
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=0 \
  docker compose up -d --force-recreate app client

sudo docker compose exec app printenv REQUIRE_MTLS
sudo docker compose exec client printenv TLS_CLIENT_CERT
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client python3 client.py
sudo docker compose logs --tail=50 app
```

Les variables doivent valoir **1 côté serveur** et **0 côté client**. Une erreur telle que `certificate required` ou `ssl.SSLEOFError` est possible ; **l'accès ne doit pas être autorisé**. Les logs du serveur sont nécessaires pour confirmer la cause exacte. Le message client « Connexion TLS vérifiée : TLSv1.3 » **ne signifie pas** que mTLS a été accepté.

Revenir au cas positif :

```bash
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=1 \
  docker compose up -d --force-recreate app client
```

> Avec `sudo`, utiliser **`sudo env ... docker compose`** et non `VARIABLE=... sudo docker compose` : `sudo` peut filtrer les variables. Pour garder ces réglages après un `up` ultérieur, voir [README-PKI.md — Configuration persistante](README-PKI.md#4--activer-et-tester-mtls).

## 12. Tester PKINIT : certificat d'Alice → TGT

Les certificats PKINIT sont déjà montés par `compose.yaml` et le paquet `krb5-pkinit` est installé dans les images KDC/Client.

```bash
sudo docker compose exec kdc kadmin.local \
  -q 'modprinc +requires_preauth alice'

sudo docker compose exec client kdestroy
sudo docker compose exec -e KRB5_TRACE=/dev/stderr client \
  kinit -X 'X509_user_identity=FILE:/run/pkinit/alice.crt,/run/pkinit/alice.key' \
  alice@LAB.TEST

sudo docker compose exec client klist -f -e
sudo docker compose exec client python3 client.py
```

**Validation décisive :** lire `KRB5_TRACE` pour confirmer que la préauthentification **PKINIT** a réellement été utilisée. Un TGT seul n'est pas suffisant pour conclure : le client peut aussi en obtenir un par mot de passe. Si le programme demande le mot de passe Kerberos, rechercher la cause avant d'affirmer que PKINIT fonctionne.

Voir [README-PKI.md — PKINIT](README-PKI.md#5--utiliser-pkinit-pour-obtenir-un-tgt).

## 13. Démarrer les fois suivantes / arrêter proprement

```bash
cd ~/kerberos-lab
sudo docker compose up -d kdc app client       # réutilise base et certificats
sudo docker compose ps
sudo docker compose logs --tail=60 kdc app

sudo docker compose down                      # conserve le volume KDC
```

**Ne pas exécuter** `sudo docker compose down -v` : `-v` supprimerait le volume nommé `mit-kerberos-lab_kdc-db` avec la base et le stash Kerberos.

Le service CA ne doit pas rester démarré : les commandes `run --rm` suffisent pour l'utiliser ponctuellement.

## 14. Dépannage rapide

| Problème | Commande ou vérification |
| --- | --- |
| `permission denied ... docker.sock` | Utiliser `sudo docker compose` ou configurer l'accès Docker de façon contrôlée |
| `Is a directory` sur `.crt`/`.key` | Certificats absents avant le démarrage ; vérifier le contenu de `pki/` et les montages |
| `Cannot contact any KDC` | `sudo docker compose ps` et `sudo docker compose logs kdc` |
| `Key table entry not found` | `sudo docker compose exec kdc klist -k -e /exports/http.keytab` |
| `Permission denied` sur `app.key` | Vérifier le propriétaire UID 10001 et les droits de `pki/private/app-tls.key` |
| `certificate verify failed` | Vérifier `ca.crt`, dates, SAN `app.lab.test`, usages du certificat |
| TLS réussi puis `SSLEOFError` | Si mTLS exigé, regarder les logs `app` et `printenv REQUIRE_MTLS` / `TLS_CLIENT_CERT` |
| PKINIT absent ou `Preauthentication failed` | Lire `KRB5_TRACE`, vérifier le paquet `krb5-pkinit` et les certificats PKINIT |

Documentation approfondie : **[README-PKI.md](README-PKI.md)**.

## 15. Sécurité / portée

- Ce dépôt constitue un **laboratoire**, pas un déploiement de production.
- Le certificat racine `pki/trust/ca.crt` est public ; **`pki/private/ca.key` doit rester secret**.
- Les clés privées de l'application/du client, les keytabs, la base KDC, les sauvegardes et les tickets ne doivent pas être publiés.
- Une signature valide signifie qu'une CA de confiance a signé le certificat, **pas que n'importe quel détenteur de certificat est autorisé comme Alice**.
- La **révocation CRL/OCSP n'est pas implémentée** par ces scripts. Expiration et validation de chaîne ne remplacent pas la révocation.
- Le service `ca` utilise `network_mode: none`, mais sa clé existe sur disque : ce n'est pas une CA racine physiquement hors ligne.

### Sources utiles

- [Docker Engine sur Debian](https://docs.docker.com/engine/install/debian/)
- [Docker Compose — `run`](https://docs.docker.com/reference/cli/docker/compose/run/)
- [MIT Kerberos — PKINIT](https://web.mit.edu/kerberos/krb5-latest/doc/admin/pkinit.html)
- [Python — module `ssl`](https://docs.python.org/3/library/ssl.html)
