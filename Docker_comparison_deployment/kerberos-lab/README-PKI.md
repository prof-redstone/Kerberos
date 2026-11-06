# Guide PKI — CA OpenSSL, TLS/mTLS et PKINIT avec MIT Kerberos

Ce document est la procédure complète pour **installer, configurer et tester la partie PKI** du dépôt. Il est lié au **[README.md](README.md)**, qui explique comment partir d'une Debian vierge, installer Docker, initialiser le KDC, créer Alice/Bob et générer la keytab de service.

**Le parcours depuis zéro est :** [README.md — sections 3 à 8](README.md#3-prérequis-sur-debian) (préparation, CA, KDC), puis le présent document pour comprendre et vérifier les opérations TLS/mTLS/PKINIT.

> Ce projet utilise un **protocole TCP personnalisé protégé par TLS puis GSSAPI** ; ce n'est ni un site HTTPS ni une intégration HTTP/SPNEGO. Le principal `HTTP/app.lab.test` reste celui utilisé par le code existant.
>
> **Aucune clé privée ne doit être commitée dans Git. Ne jamais exécuter `docker compose down -v` sans vouloir supprimer la base KDC.**

## Prérequis et commandes communes

Le dépôt doit contenir :

```text
app/       # client et serveur GSSAPI + TLS
ca/        # scripts OpenSSL + extensions de certificats
config/    # krb5.conf, kdc.conf, kadm5.acl
kdc/       # image MIT Kerberos
compose.yaml
README.md
README-PKI.md
```

Tu dois travailler à la **racine du projet** :

```bash
cd ~/kerberos-lab
sudo docker compose version
sudo docker compose --profile pki config --services
```

Le service `ca` doit apparaître avec `app`, `client` et `kdc`. Si tu n'as pas Docker, ni de base KDC initialisée, commence par le **[README.md](README.md)**, qui inclut les commandes de première installation.

Les données sensibles suivantes sont générées sur Debian, pas dans Git :

```text
pki/private/*.key       # clé de CA, clés TLS et PKINIT
pki/issued/*.crt        # certificats serveur, client et PKINIT
pki/trust/ca.crt        # certificat public CA
secrets/keytabs/        # keytab Kerberos de l'application
backups/                # sauvegardes
```

Créer les dossiers s'ils n'existent pas :

```bash
mkdir -p pki secrets/keytabs backups
chmod 700 backups
```

### Si Kerberos fonctionne déjà et que tu ajoutes la PKI

Avant de mettre à jour les Dockerfiles, le Compose et les configurations :

```bash
sudo docker compose exec kdc kadmin.local -q 'listprincs'
sudo docker compose stop app client kdc
sudo docker compose cp kdc:/var/lib/krb5kdc ./backups/krb5kdc
sudo cp -a secrets/keytabs backups/keytabs
cp -a compose.yaml config backups/
sudo chmod -R go-rwx backups
```

Conserver le `name: mit-kerberos-lab` du Compose et le volume `mit-kerberos-lab_kdc-db`. Mettre ensuite à jour les **fichiers sources uniquement** (sans toucher aux clés existantes).

**Ne pas recréer** la base, Alice/Bob, le principal de service ou sa keytab. Les commandes de création de comptes sont exclusivement dans le parcours « installation neuve » du README principal.

## 1 — Construire et initialiser la CA

### 1.1 Examiner le service CA

Dans `compose.yaml` :

```yaml
ca:
  profiles: ["pki"]
  build: ./ca
  network_mode: "none"
  read_only: true
  tmpfs: ["/tmp"]
  volumes:
    - ./pki:/work
  command: ["bash"]
```

- `profiles: ["pki"]` : ce service n'est pas lancé lors d'un `docker compose up -d` habituel.
- `build: ./ca` : l'image est construite depuis `ca/Dockerfile` (OpenSSL et scripts).
- `network_mode: "none"` : pas de connectivité réseau pour l'outil CA.
- `./pki:/work` : les certificats et clés sont créés dans `pki/` sur Debian.
- `read_only: true` + `tmpfs` : limite les écritures dans le conteneur ; les données destinées à persister sont dans `/work`.

Il s'agit d'un **conteneur CA utilisé ponctuellement**, pas d'un serveur ACME ou d'une CA réseau permanente. La clé CA reste stockée sur l'hôte et doit être protégée.

### 1.2 Construire l'image CA

```bash
sudo docker compose --profile pki build ca
```

`--profile pki` active le profil du service CA ; `build ca` construit uniquement son image. Vérifier ensuite :

```bash
sudo docker image ls
```

### 1.3 Générer la CA racine

```bash
sudo docker compose --profile pki run --rm --no-deps \
  ca /scripts/init-ca.sh
```

Cette commande crée un **conteneur temporaire** (`run`), le supprime à la fin (`--rm`) et empêche de démarrer des services dépendants (`--no-deps`). Le script demande une **phrase de passe** pour la clé privée de CA.

Le script `ca/init-ca.sh` réalise notamment :

```bash
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 \
  -aes-256-cbc -out private/ca.key
```

Il génère une clé RSA 3072 bits et la chiffre avec une phrase de passe. Il émet ensuite un certificat racine auto-signé valide 3650 jours pour ce laboratoire.

Fichiers attendus :

```text
pki/private/ca.key     # PRIVÉE, chiffrée
pki/trust/ca.crt       # PUBLIQUE, ancre de confiance
```

Vérifier :

```bash
sudo ls -l pki/private/ca.key pki/trust/ca.crt
openssl x509 -in pki/trust/ca.crt -noout -subject -issuer -dates
```

**Ne pas relancer** `init-ca.sh` si `ca.key` ou `ca.crt` existent déjà : le script refuse volontairement de les écraser. Ne pas diffuser la phrase de passe ni le fichier `ca.key`.

### 1.4 Identifier l'ancre de confiance

Calculer son empreinte :

```bash
openssl x509 -in pki/trust/ca.crt \
  -noout -fingerprint -sha256
```

Conserver l'empreinte de référence **hors du dossier que tu cherches à protéger** (par exemple dans une note d'administration sécurisée). Cette empreinte permet de détecter un remplacement du certificat CA, à condition que la référence initiale soit fiable.

## 2 — Créer et vérifier les certificats

### 2.1 Émettre les certificats

```bash
sudo docker compose --profile pki run --rm --no-deps \
  ca /scripts/issue-certs.sh
```

Le script génère les clés privées, les demandes de certificat (CSR), signe les certificats avec ta CA et vérifie leurs chaînes. La phrase de passe de la CA pourra être demandée **plusieurs fois**.

| Certificat | Clé privée | Sert à |
| --- | --- | --- |
| `pki/issued/app-tls.crt` | `pki/private/app-tls.key` | Identifier `app.lab.test` pendant TLS |
| `pki/issued/client-tls.crt` | `pki/private/client-tls.key` | Authentifier le client machine en mTLS |
| `pki/issued/kdc-pkinit.crt` | `pki/private/kdc-pkinit.key` | Identifier le KDC dans PKINIT |
| `pki/issued/alice-pkinit.crt` | `pki/private/alice-pkinit.key` | Obtenir un TGT pour `alice@LAB.TEST` via PKINIT |

Les certificats TLS ont des usages standards `serverAuth` et `clientAuth`. Les fichiers `ca/extensions.kdc` et `ca/extensions.client` ajoutent les extensions PKINIT spécifiques (EKU et SAN Kerberos ASN.1).

Le script effectue `chown 10001:10001` sur **`app-tls.key`** : le serveur Python s'exécute sous l'UID 10001 dans Compose et doit pouvoir lire cette clé.

> Les scripts refusent de remplacer une clé ou un certificat déjà présent. Ne jamais supprimer à la légère les fichiers existants pour « réparer » un simple redémarrage : cela peut casser TLS ou PKINIT.

### 2.2 Vérifier les certificats et les identités

Depuis Debian (installer `openssl` avec `sudo apt install -y openssl` si besoin) :

```bash
# Chaîne et identité DNS du serveur TLS
openssl verify -CAfile pki/trust/ca.crt \
  -purpose sslserver -verify_hostname app.lab.test \
  pki/issued/app-tls.crt

# Chaîne et usage du certificat client mTLS
openssl verify -CAfile pki/trust/ca.crt \
  -purpose sslclient pki/issued/client-tls.crt

# Chaînes PKINIT (contrôle de signature/chaîne)
openssl verify -CAfile pki/trust/ca.crt \
  pki/issued/kdc-pkinit.crt pki/issued/alice-pkinit.crt
```

Les commandes doivent afficher `...: OK`. Ces vérifications OpenSSL **ne prouvent pas, seules, qu'une authentification PKINIT est possible** : il faudra ensuite tester `kinit` et lire sa trace.

Examiner les usages et SAN :

```bash
openssl x509 -in pki/issued/app-tls.crt -noout -text
openssl x509 -in pki/issued/kdc-pkinit.crt -noout -text
openssl x509 -in pki/issued/alice-pkinit.crt -noout -text
```

Pour les certificats PKINIT, OpenSSL peut afficher une extension `otherName` non décodée : cela n'implique pas nécessairement une erreur.

### 2.3 À qui distribue-t-on chaque clé ?

| Conteneur | Clé privée accessible | Certificats publics |
| --- | --- | --- |
| `ca` ponctuel | `ca.key` pendant la signature ; les autres clés créées dans `/work` | `ca.crt`, certificats signés |
| `kdc` | `kdc-pkinit.key` et base KDC ; **pas `ca.key`** | `kdc-pkinit.crt`, `ca.crt` |
| `app` | `app-tls.key`, et keytab `http.keytab` ; **pas `ca.key`** | `app-tls.crt`, `ca.crt` |
| `client` | `client-tls.key` et `alice-pkinit.key` pour le laboratoire | `client-tls.crt`, `alice-pkinit.crt`, `ca.crt` |

Les chemins sont définis dans `compose.yaml` par des **montages de fichiers en lecture seule** (`:ro`). Les clés privées ne sont pas copiées dans les Dockerfiles, mais restent accessibles aux utilisateurs privilégiés de l'hôte et aux administrateurs Docker.

## 3 — Déployer TLS sur l'application GSSAPI

### 3.1 Construire les images et démarrer

Les nouvelles images KDC et Python installent `krb5-pkinit` en plus des composants Kerberos existants. Les scripts `app/server.py` et `app/client.py` utilisent désormais un socket TLS.

**Si le KDC n'existe pas encore**, revenir au [README.md — section 8](README.md#8-initialiser-le-kdc-uniquement-sur-une-nouvelle-installation) pour créer la base, les utilisateurs et la keytab. Les certificats doivent déjà exister.

**Si le KDC existe déjà**, ne pas rejouer ces commandes de création. Construire puis recréer les services :

```bash
sudo docker compose config --quiet
sudo docker compose build kdc app client
sudo docker compose up -d --force-recreate kdc app client
sudo docker compose ps
sudo docker compose logs --tail=50 kdc app
```

Avec les variables mTLS par défaut (`0` et `0`), les logs `app` doivent afficher :

```text
Serveur TCP+TLS+GSSAPI sur :8080 ; mTLS=False
```

La CA peut rester arrêtée. Aucun port n'est publié sur l'hôte ; les communications passent par `labnet`.

### 3.2 Vérifier les paramètres Python

**Côté serveur :**

```python
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.minimum_version = ssl.TLSVersion.TLSv1_2
ctx.load_cert_chain("/run/tls/app.crt", "/run/tls/app.key")
```

**Côté client :**

```python
ctx = ssl.create_default_context(
    ssl.Purpose.SERVER_AUTH, cafile="/run/trust/ca.crt"
)
conn = ctx.wrap_socket(raw_socket, server_hostname="app.lab.test")
```

Le client vérifie la chaîne vers **cette CA de confiance**, ainsi que le nom DNS `app.lab.test`. La version TLS affichée (`TLSv1.2` ou `TLSv1.3`) dépend de la négociation.

### 3.3 Test positif Alice / négatif Bob

```bash
# Authentification Alice puis appel TLS + GSSAPI
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client python3 client.py
```

Résultat attendu :

```text
Connexion TLS verifiee: TLSv1.3
{
  "statut": "AUTORISE",
  "utilisateur": "alice@LAB.TEST",
  "donnees": "Rapport de demonstration confidentiel"
}
```

Version TLS 1.2 également acceptable.

Tester Bob :

```bash
sudo docker compose exec client kdestroy
sudo docker compose exec client kinit bob@LAB.TEST
sudo docker compose exec client python3 client.py
```

Bob doit recevoir `"statut": "REFUSE"` (code de sortie 2), même si son TGT est valide. Le certificat TLS serveur n'accorde **aucun droit** à Bob.

**Sans ticket :**

```bash
sudo docker compose exec client kdestroy
sudo docker compose exec client python3 client.py
```

Attendu : l'application ne doit pas accepter la requête GSSAPI.

## 4 — Activer et tester mTLS

### 4.1 Paramètres Compose

Le Compose contient :

```yaml
# service app
environment:
  REQUIRE_MTLS: "${REQUIRE_MTLS:-0}"

# service client
environment:
  TLS_CLIENT_CERT: "${TLS_CLIENT_CERT:-0}"
```

- `REQUIRE_MTLS=1` : le serveur demande un certificat client et refuse les certificats absents/non fiables.
- `TLS_CLIENT_CERT=1` : le client charge `client-tls.crt` et `client-tls.key` et les présente pendant TLS.
- `${VAR:-0}` : valeur par défaut `0` si la variable est absente ou vide.

Le serveur active :

```python
ctx.load_verify_locations(cafile="/run/trust/ca.crt")
ctx.verify_mode = ssl.CERT_REQUIRED
```

`CERT_REQUIRED` impose un certificat client vérifiable. Il **ne relie pas automatiquement** le certificat machine `client.lab.test` au principal Kerberos `alice@LAB.TEST`.

### 4.2 Test positif — mTLS activé et certificat client présent

```bash
cd ~/kerberos-lab
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=1 \
  docker compose up -d --force-recreate app client

sudo docker compose exec app printenv REQUIRE_MTLS
sudo docker compose exec client printenv TLS_CLIENT_CERT
```

**Résultats attendus : `1` et `1`.** Refaire :

```bash
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client python3 client.py
```

Attendu : `AUTORISE` après négociation mTLS et vérification GSSAPI. Lire les logs serveur :

```bash
sudo docker compose logs --tail=40 app
```

Ils doivent indiquer `mtls=True` pour la connexion acceptée.

### 4.3 Test négatif — mTLS requis, mais aucun certificat client

```bash
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=0 \
  docker compose up -d --force-recreate app client

sudo docker compose exec app printenv REQUIRE_MTLS
sudo docker compose exec client printenv TLS_CLIENT_CERT
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client python3 client.py
sudo docker compose logs --tail=50 app
```

Les variables doivent être **1 côté serveur** et **0 côté client**. Le client doit échouer. Une erreur :

```text
ssl.SSLEOFError: EOF occurred in violation of protocol
```

est possible en TLS 1.3. Le client peut afficher « Connexion TLS vérifiée : TLSv1.3 » avant le refus, car le serveur peut fermer la connexion au premier échange de données ; **cela ne prouve pas une acceptation mTLS**. Pour identifier la cause, examiner les logs du serveur (par exemple `PEER_DID_NOT_RETURN_A_CERTIFICATE`).

### 4.4 Revenir au cas positif et rendre la configuration durable

Réactiver le certificat côté client :

```bash
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=1 \
  docker compose up -d --force-recreate app client
```

Pour ne pas devoir répéter les variables lors de chaque `up`, créer **à la racine du dépôt** un fichier `.env` non versionné :

```bash
cat > .env <<'EOF'
REQUIRE_MTLS=1
TLS_CLIENT_CERT=1
EOF
```

Puis contrôler :

```bash
sudo docker compose config --environment
sudo docker compose config | grep -E 'REQUIRE_MTLS|TLS_CLIENT_CERT'
sudo docker compose up -d app client
```

Le `.gitignore` du dépôt doit exclure `.env` ; **ne pas y mettre de mots de passe ni de clés privées**. Ce fichier sert ici à des options de fonctionnement non secrètes.

> Avec `sudo`, préférer `sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=0 docker compose ...` pour un test ponctuel. La syntaxe `REQUIRE_MTLS=1 TLS_CLIENT_CERT=0 sudo docker compose ...` n'est pas fiable parce que `sudo` peut filtrer ces variables.

## 5 — Utiliser PKINIT pour obtenir un TGT

PKINIT permet d'authentifier l'utilisateur auprès du KDC à partir d'un certificat X.509 et de sa clé privée. **Une fois le TGT obtenu, le client demande ses tickets de service et utilise GSSAPI comme auparavant.**

### 5.1 Vérifier le paquet et les fichiers

Les Dockerfiles du dépôt étendu installent `krb5-pkinit`. Vérifier :

```bash
sudo docker compose exec kdc dpkg-query -W krb5-pkinit
sudo docker compose exec client dpkg-query -W krb5-pkinit
```

Dans `config/kdc.conf`, la section du realm doit contenir :

```ini
pkinit_identity = FILE:/run/pkinit/kdc.crt,/run/pkinit/kdc.key
pkinit_anchors = FILE:/run/trust/ca.crt
```

Dans `config/krb5.conf`, la section `[realms]` de `LAB.TEST` doit contenir :

```ini
pkinit_anchors = FILE:/run/trust/ca.crt
```

`compose.yaml` monte ces fichiers dans `kdc` et dans `client`. Vérifier qu'ils existent sur Debian :

```bash
sudo ls -l pki/issued/kdc-pkinit.crt pki/private/kdc-pkinit.key
sudo ls -l pki/issued/alice-pkinit.crt pki/private/alice-pkinit.key
```

Si tu modifies `kdc.conf`, redémarrer le KDC :

```bash
sudo docker compose restart kdc
```

### 5.2 Exiger la préauthentification pour Alice

```bash
sudo docker compose exec kdc kadmin.local -q 'getprinc alice'
sudo docker compose exec kdc kadmin.local \
  -q 'modprinc +requires_preauth alice'
```

`modprinc` conserve le compte et modifie son attribut de préauthentification. **Ne pas supprimer le principal et ne pas régénérer sa keytab** : Alice n'est pas un principal de service.

### 5.3 Demander un TGT par certificat

```bash
sudo docker compose exec client kdestroy

sudo docker compose exec -e KRB5_TRACE=/dev/stderr client \
  kinit -X 'X509_user_identity=FILE:/run/pkinit/alice.crt,/run/pkinit/alice.key' \
  alice@LAB.TEST
```

- `-e KRB5_TRACE=/dev/stderr` : demande au processus `kinit` d'afficher une trace utile au diagnostic.
- `-X X509_user_identity=...` : fournit l'identité X.509 et la clé privée PKINIT au plugin de préauthentification.
- `alice@LAB.TEST` : principal qui doit recevoir le TGT.

**Ne pas considérer le test réussi simplement parce qu'un TGT est obtenu.** Examiner la trace et vérifier que **PKINIT** a été sélectionné et accepté. Si `kinit` demande le mot de passe Kerberos d'Alice, il peut être en train de revenir à l'authentification habituelle : chercher pourquoi PKINIT ne s'est pas établi.

Après un vrai succès PKINIT :

```bash
sudo docker compose exec client klist -f -e
sudo docker compose exec client python3 client.py
```

Attendu : TGT au nom d'Alice, puis `AUTORISE` sur le service (sous réserve des paramètres mTLS actifs).

Pour diagnostiquer :

```bash
sudo docker compose logs --tail=100 kdc
sudo docker compose exec client klist -f -e
```

Ne pas supprimer les clés de mot de passe d'Alice pendant cette maquette : elles permettent de tester séparément PKINIT et `kinit` ordinaire.

## 6 — Vérifier qu'une fausse CA ne peut pas se faire accepter

### 6.1 Ce que les conteneurs vérifient

Le **client TLS** utilise `ca.crt` pour vérifier la chaîne du certificat serveur, puis vérifie le nom DNS `app.lab.test`.

Le **serveur en mTLS** exige un certificat client remontant à une CA figurant dans `ca.crt`. Il ne compare pas automatiquement le nom du certificat au principal Kerberos ; c'est un contrôle supplémentaire à programmer si l'application en a besoin.

En **PKINIT**, le client et le KDC contrôlent aussi leurs ancres de confiance, les usages PKINIT et l'identité Kerberos certifiée.

Une CA frauduleuse peut copier le **nom** de ta CA, mais ne peut pas produire une signature vérifiable avec la clé publique de la **véritable CA**, sauf si la véritable clé privée est compromise.

### 6.2 Vérification du certificat légitime

```bash
openssl verify -CAfile pki/trust/ca.crt \
  -purpose sslserver -verify_hostname app.lab.test \
  pki/issued/app-tls.crt
```

Attendu : `...: OK`.

### 6.3 Test contrôlé : faux certificat serveur signé par une fausse CA

Ce test utilise uniquement des fichiers **temporaires** ; il ne touche pas aux vraies clés :

```bash
FAKE_DIR=$(mktemp -d)

# Fausse CA avec le MÊME Subject (CN et O) que la vraie
openssl req -x509 -newkey rsa:2048 -nodes -days 1 \
  -keyout "$FAKE_DIR/fake-ca.key" -out "$FAKE_DIR/fake-ca.crt" \
  -subj '/CN=LAB.TEST Root CA/O=Kerberos PKI Laboratory' \
  -addext 'basicConstraints=critical,CA:TRUE' \
  -addext 'keyUsage=critical,keyCertSign,cRLSign'

# Demande de certificat pour le même nom que l'application
openssl req -new -newkey rsa:2048 -nodes \
  -keyout "$FAKE_DIR/fake-app.key" \
  -out "$FAKE_DIR/fake-app.csr" \
  -subj '/CN=app.lab.test'

cat > "$FAKE_DIR/fake-server.ext" <<'EOF'
[server]
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:app.lab.test
EOF

openssl x509 -req -in "$FAKE_DIR/fake-app.csr" \
  -CA "$FAKE_DIR/fake-ca.crt" -CAkey "$FAKE_DIR/fake-ca.key" \
  -CAcreateserial -days 1 -out "$FAKE_DIR/fake-app.crt" \
  -extfile "$FAKE_DIR/fake-server.ext" -extensions server

# Vérifier avec la VRAIE CA : le certificat frauduleux doit être refusé
openssl verify -CAfile pki/trust/ca.crt \
  -purpose sslserver -verify_hostname app.lab.test \
  "$FAKE_DIR/fake-app.crt"
```

**Résultat attendu : une erreur de chaîne de confiance**, même si le faux certificat porte `app.lab.test` et la fausse CA porte le même Subject que la vraie. C'est le contrôle **cryptographique de la signature et de l'ancre de confiance** qui protège le laboratoire, pas le seul nom `Issuer`.

Nettoyage facultatif des seuls fichiers temporaires :

```bash
rm -rf -- "$FAKE_DIR"
```

Ce test ne protège **pas** contre un attaquant qui aurait obtenu la véritable clé privée `pki/private/ca.key` ou qui aurait remplacé la vraie ancre `pki/trust/ca.crt` par son propre certificat. La distribution et la protection initiales de `ca.crt` restent essentielles.

## 7 — Dépannage

Toujours commencer par :

```bash
cd ~/kerberos-lab
sudo docker compose ps
sudo docker compose logs --tail=100 kdc app
sudo docker compose config | grep -E 'REQUIRE_MTLS|TLS_CLIENT_CERT'
```

| Symptôme | Cause à vérifier / action |
| --- | --- |
| `permission denied ... docker.sock` | Utiliser `sudo docker compose` ou vérifier l'autorisation Docker |
| `REQUIRE_MTLS` reste `0` | Utiliser `sudo env REQUIRE_MTLS=1 ... docker compose` et recréer le service |
| `TLS_CLIENT_CERT` vaut `1` alors que tu testes le refus | Recréer le client avec `TLS_CLIENT_CERT=0` |
| `Connexion TLS verifiee` puis `SSLEOFError` | Vérifier logs serveur : mTLS peut refuser à la réception des données après handshake TLS 1.3 |
| `certificate verify failed` | `openssl verify`, cert expiré, mauvais SAN, mauvaise CA |
| `PEER_DID_NOT_RETURN_A_CERTIFICATE` | mTLS exigé, le client n'a pas présenté de certificat |
| `Permission denied` sur `app.key` | Vérifier l'UID 10001 de `app` et le propriétaire de `pki/private/app-tls.key` |
| `Is a directory` sur un chemin `.crt`/`.key` | Un montage a été créé avant le fichier ; inspecter le chemin réel avant nettoyage |
| `Cannot contact any KDC` | Vérifier `kdc.lab.test`, le réseau Docker `labnet`, l'état du service et l'horloge |
| `Key table entry not found` | Vérifier la keytab `HTTP/app.lab.test` et son KVNO ; ne pas refaire `ktadd` sans raison |
| `Preauthentication failed` / absence de PKINIT | Vérifier paquet `krb5-pkinit`, certificats SAN/EKU, clés, configurations et trace |

**Cas particulier : modification de fichiers**

- Modifier `app/server.py`, `app/client.py` ou un Dockerfile ⇒ `sudo docker compose build app client` puis `sudo docker compose up -d --force-recreate app client`.
- Modifier `compose.yaml` ou `.env` ⇒ `sudo docker compose config` puis `sudo docker compose up -d` (forcer la recréation si nécessaire).
- Modifier `config/kdc.conf` ⇒ redémarrer `kdc`.
- Changer une clé TLS/PKINIT ⇒ prévoir une **rotation contrôlée** avec remplacement cohérent du certificat et de la clé ; ne pas régénérer la CA ni la keytab GSSAPI par erreur.

## 8 — Conserver l'installation et publier le dépôt

### Redémarrages

```bash
sudo docker compose up -d kdc app client
sudo docker compose ps
sudo docker compose down
```

`down` conserve le volume KDC ; **`down -v` le supprime**.

### Contrôler les fichiers suivis par Git

```bash
git status --short
git check-ignore pki/private/ca.key secrets/keytabs/http.keytab
```

Les chemins sensibles doivent être ignorés. Si un secret a été commité par erreur, le retirer du suivi et **considérer la clé exposée** ; supprimer le dernier commit ne suffit pas si la clé a été poussée ou copiée ailleurs.

### Limites actuelles

- **Pas de révocation CRL/OCSP fonctionnelle** dans le dépôt actuel : la vérification de chaîne et de date n'implique pas la vérification des révocations.
- CA racine directement émettrice, sans CA intermédiaire, sans HSM ni système d'émission permanent.
- Le certificat mTLS identifie le client machine `client.lab.test` ; le principal GSSAPI identifie l'utilisateur `alice@LAB.TEST`. Le code n'impose pas de correspondance entre eux.
- Les scripts d'émission refusent d'écraser les certificats : aucune procédure automatisée de rotation/révocation n'est fournie.
- La CA fonctionne sans réseau **dans son conteneur** lors des commandes, mais sa clé reste sur le disque de Debian : elle n'est pas entièrement « hors ligne » au sens de la sécurité physique.

## 9 — Références

- [Retour au guide complet depuis Debian](README.md)
- [MIT Kerberos — PKINIT](https://web.mit.edu/kerberos/krb5-latest/doc/admin/pkinit.html)
- [MIT Kerberos — administration d'un KDC](https://web.mit.edu/kerberos/krb5-latest/doc/admin/install_kdc.html)
- [Docker Compose — exécuter une commande avec `run`](https://docs.docker.com/reference/cli/docker/compose/run/)
- [Docker Compose — interpolation des variables](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)
- [Python `ssl`](https://docs.python.org/3/library/ssl.html)
- [OpenSSL `verify`](https://docs.openssl.org/3.0/man1/openssl-verify/)
