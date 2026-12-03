# Guide 1 — Installer et utiliser MIT Kerberos + TLS/mTLS + PKINIT

> **Périmètre :** Debian 12/13 (ou Debian dans WSL2), Docker Compose, KDC MIT Kerberos, application Python GSSAPI et CA privée OpenSSL. Ce guide part d'un hôte ne possédant ni Docker ni certificats ni base Kerberos. Toutes les commandes du laboratoire sont exécutées depuis le dossier contenant `compose.yaml`.
>
> **Important :** le service applicatif écoute sur TCP/8080 **dans le réseau Docker** et utilise TLS + un protocole GSSAPI personnalisé. Ce n'est **pas** un serveur web HTTPS. Le principal `HTTP/app.lab.test` est une identité de service Kerberos.

## 0. Résultat attendu et architecture

```text
                              CA OpenSSL (conteneur ponctuel, hors réseau)
                                  signe les certificats X.509
                              /                |                \
                         KDC                  app              client
                     kdc.lab.test         app.lab.test      client.lab.test
                    AS / TGS / PKINIT     TCP + TLS/mTLS     kinit / GSSAPI
                          ^                    ^                  |
                          +----- tickets ------+------- TLS ------+

Realm Kerberos : LAB.TEST     Réseau : mit-kerberos-lab_labnet (interne)
Utilisateur autorisé : alice@LAB.TEST    Utilisateur refusé par l'ACL : bob@LAB.TEST
Service : HTTP/app.lab.test@LAB.TEST    Base KDC : volume Docker kdc-db
```

Les rôles des fichiers du dépôt sont :

| Chemin relatif à `kerberos-lab/` | Fonction |
|---|---|
| `compose.yaml` | Déclare les services `ca`, `kdc`, `app`, `client`, le réseau et le volume KDC. |
| `ca/Dockerfile`, `ca/init-ca.sh`, `ca/issue-certs.sh` | Construisent l'outil CA et génèrent les certificats. |
| `ca/extensions.tls`, `extensions.kdc`, `extensions.client` | Spécifient l'usage des certificats X.509 (TLS ou PKINIT). |
| `config/krb5.conf` | Realm, adresse du KDC, options client, CA reconnue pour PKINIT. |
| `config/kdc.conf`, `config/kadm5.acl` | Paramètres du KDC, types de chiffrement, administration, identité PKINIT. |
| `kdc/Dockerfile`, `kdc/start-kdc.sh` | Installent et lancent MIT Kerberos (`krb5kdc`, `kadmind`). |
| `app/Dockerfile` | Installe Python, GSSAPI et le plugin PKINIT pour l'application et le client. |
| `app/server.py` | Accepte TLS/mTLS, vérifie GSSAPI et l'ACL de l'application. |
| `app/client.py` | Valide le certificat du serveur, négocie GSSAPI, envoie une requête chiffrée. |
| `app/protocol.py` | Encode les trames TCP (longueur sur 4 octets). |

Le dépôt ne doit **pas** contenir les clés privées, caches, keytabs ni la base KDC. Ils sont créés localement.

## 1. Préparer Debian et installer Docker

Vérifier la distribution, l'heure et la prise en charge de `sudo` :

```bash
cat /etc/os-release
date -u
sudo -v
```

Kerberos utilise des horodatages : une horloge très décalée peut faire échouer `kinit`. Installer les utilitaires de base :

```bash
sudo apt update
sudo apt install -y ca-certificates curl git unzip openssl
```

Installer Docker Engine et le plugin Compose depuis le dépôt officiel Docker :

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF_DOCKER
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF_DOCKER

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo docker compose version
```

- `docker-ce` fournit le moteur de conteneurs ; `docker-compose-plugin` fournit `docker compose`.
- `systemctl` démarre Docker ; `hello-world` confirme que les images peuvent être exécutées.
- Les commandes utilisent `sudo` pour éviter les erreurs de permission sur `/var/run/docker.sock`.
- **WSL2 :** si `systemctl` échoue, activer `systemd` dans la distribution WSL ou utiliser Docker Desktop avec l'intégration WSL. Ne pas installer simultanément deux moteurs concurrents. Voir [Docker — Debian](https://docs.docker.com/engine/install/debian/).

## 2. Cloner le dépôt et se placer dans le laboratoire

Remplacer `URL_DU_DEPOT` par l'adresse réelle du dépôt Git :

```bash
cd ~
git clone URL_DU_DEPOT Implementation-kerberos
cd ~/Implementation-kerberos/Docker_comparison_deployment/kerberos-lab
pwd
ls -la
```

La sortie de `pwd` doit se terminer par `Docker_comparison_deployment/kerberos-lab`. Vérifier les fichiers requis :

```bash
test -f compose.yaml && test -f ca/init-ca.sh && test -f app/client.py
test -f config/krb5.conf && test -f config/kdc.conf
sudo docker compose --profile pki config --services
sudo docker compose config --quiet
```

Le profil `pki` fait apparaître le service CA. `config --quiet` contrôle la syntaxe Compose, **sans** créer de certificats.

Créer les dossiers **non versionnés** :

```bash
mkdir -p pki secrets/keytabs backups
chmod 700 backups
```

**Règle de sécurité :** ne pas exécuter `git add -f pki/` ou `git add -f secrets/`. `pki/private/` contient des clés privées ; `secrets/keytabs/` contient la clé du service Kerberos.

## 3. Créer la CA racine (une seule fois)

Le `compose.yaml` monte déjà des fichiers `pki/...` dans les services. Ils doivent donc être créés **avant** le premier démarrage du KDC et de l'application.

```bash
sudo docker compose --profile pki build ca
sudo docker compose --profile pki run --rm --no-deps \
  ca /scripts/init-ca.sh
```

- `build ca` construit une image contenant OpenSSL et les scripts `ca/`.
- `run` lance le script dans un conteneur temporaire ; `--rm` supprime ce conteneur après usage.
- Le profil CA est sans réseau (`network_mode: none`) ; le montage `./pki:/work` écrit les résultats sur l'hôte.
- Le script crée `pki/private/ca.key` (clé RSA privée, chiffrée par phrase de passe) et `pki/trust/ca.crt` (certificat CA public).

Choisir une **phrase de passe CA distincte** des mots de passe Kerberos et la conserver en lieu sûr. Vérifier :

```bash
sudo ls -l pki/private/ca.key pki/trust/ca.crt
openssl x509 -in pki/trust/ca.crt -noout -subject -issuer -dates \
  -fingerprint -sha256
```

Ne **pas relancer** `init-ca.sh` quand la CA existe : le script refuse de l'écraser.

## 4. Émettre les quatre certificats (une seule fois)

```bash
sudo docker compose --profile pki run --rm --no-deps \
  ca /scripts/issue-certs.sh
```

Le script crée les clés privées (`pki/private/`) et certificats (`pki/issued/`) ci-dessous ; la phrase de passe de la CA sera demandée pour les signatures :

| Fichiers | Usage |
|---|---|
| `app-tls.crt` / `app-tls.key` | Identité du serveur `app.lab.test` pour TLS (`serverAuth`, SAN DNS). |
| `client-tls.crt` / `client-tls.key` | Certificat machine présenté par le client en mTLS (`clientAuth`). |
| `kdc-pkinit.crt` / `kdc-pkinit.key` | Identité X.509 du KDC pour PKINIT. |
| `alice-pkinit.crt` / `alice-pkinit.key` | Identité X.509 d'Alice pour obtenir un TGT via PKINIT. |

`ca/issue-certs.sh` affecte `app-tls.key` à l'UID 10001, car `app` fonctionne avec `user: "10001:10001"`.

Tester la signature et l'identité DNS du serveur :

```bash
openssl verify -CAfile pki/trust/ca.crt \
  -purpose sslserver -verify_hostname app.lab.test \
  pki/issued/app-tls.crt
openssl verify -CAfile pki/trust/ca.crt \
  -purpose sslclient pki/issued/client-tls.crt
```

Résultats attendus : deux lignes se terminant par `OK`. Ces commandes **ne remplacent pas** un test réel de TLS ou de PKINIT.

## 5. Construire et initialiser le KDC

```bash
sudo docker compose build kdc app client
```

Construire les images installe MIT Kerberos et le plugin `krb5-pkinit` sur le KDC et le client. Initialiser la base **une seule fois sur un hôte neuf** :

```bash
sudo docker compose run --rm --no-deps kdc \
  kdb5_util create -s
```

- `kdb5_util create` initialise la base des principaux du realm `LAB.TEST` ; `-s` crée le *stash* permettant le démarrage du KDC.
- Le mot de passe maître demandé est **différent** de la phrase de passe CA.
- Les données sont sauvegardées dans le volume `mit-kerberos-lab_kdc-db` ; elles survivent à `docker compose down`.

Démarrer seulement le KDC :

```bash
sudo docker compose up -d kdc
sudo docker compose ps
sudo docker compose logs --tail=50 kdc
```

Le processus du KDC doit rester en fonctionnement. S'il s'arrête avec `Base Kerberos absente`, ne répéter `kdb5_util create -s` **que si la base n'a jamais été initialisée**.

## 6. Créer les comptes, le service et sa keytab

Le principal utilisateur est de la forme `alice@LAB.TEST`, le principal de service `HTTP/app.lab.test@LAB.TEST`.

```bash
sudo docker compose exec kdc kadmin.local -q 'addprinc +requires_preauth alice'
sudo docker compose exec kdc kadmin.local -q 'addprinc +requires_preauth bob'
sudo docker compose exec kdc kadmin.local -q 'addprinc -randkey HTTP/app.lab.test'
```

- `+requires_preauth` oblige Alice et Bob à fournir une préauthentification Kerberos.
- `-randkey` donne au service une **clé aléatoire**, sans mot de passe humain à deviner.
- `kadmin.local` administre localement la base du KDC ; il ne demande pas le mot de passe de l'utilisateur courant.
- Définir les mots de passe d'Alice et Bob lorsqu'ils sont demandés ; ne pas les écrire dans Git.

Créer le fichier de clé secret lu par l'application :

```bash
sudo docker compose exec kdc kadmin.local -q \
  'ktadd -k /exports/http.keytab HTTP/app.lab.test'
sudo docker compose exec kdc chown 10001:10001 /exports/http.keytab
sudo docker compose exec kdc chmod 0400 /exports/http.keytab
sudo docker compose exec kdc klist -k -e /exports/http.keytab
```

- `ktadd` exporte la clé de service en keytab dans `secrets/keytabs/http.keytab` sur l'hôte, monté en `/exports` dans le KDC.
- `chown`/`chmod` donnent l'accès à l'utilisateur 10001 exécutant `app` et empêchent la lecture par les autres utilisateurs du conteneur.
- **Ne pas répéter `ktadd` sur une keytab en service :** cette commande peut régénérer les clés et rendre l'ancienne keytab inutilisable.

Vérifier les principaux :

```bash
sudo docker compose exec kdc kadmin.local -q 'listprincs'
```

## 7. Démarrer l'application et tester Kerberos + TLS simple

```bash
sudo env REQUIRE_MTLS=0 TLS_CLIENT_CERT=0 \
  docker compose up -d --force-recreate app client
sudo docker compose ps
sudo docker compose logs --tail=30 app
```

- `REQUIRE_MTLS=0` : le serveur TLS ne demande pas de certificat client.
- `TLS_CLIENT_CERT=0` : le client ne présente pas son certificat machine.
- `sudo env` est **important** : écrire `REQUIRE_MTLS=0 sudo docker compose ...` peut perdre la variable à travers `sudo`.
- Les certificats serveur sont utilisés **même avec mTLS désactivé** : c'est toujours une connexion TLS.

Obtenir un TGT par mot de passe :

```bash
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client klist -e
```

Appeler le service avec Python :

```bash
sudo docker compose exec client python3 client.py
```

Résultat attendu : une ligne `Connexion TLS verifiee: TLSv1.3` (la version peut être TLS 1.2 selon les composants), suivie d'un JSON contenant `"statut": "AUTORISE"` et `"utilisateur": "alice@LAB.TEST"`.

**À quoi sert le code ?** `app/client.py` crée le contexte `ssl` avec `ca.crt`, vérifie `app.lab.test`, puis utilise le TGT dans GSSAPI pour obtenir un ticket de service. `app/server.py` présente `app.crt`, accepte le contexte GSSAPI et refuse les principals absents de l'ACL `ALLOWED_PRINCIPALS=alice@LAB.TEST`. `app/protocol.py` encode des trames TCP, pas des requêtes HTTP.

### Vérifier que Bob est bien refusé

```bash
sudo docker compose exec client kdestroy
sudo docker compose exec client kinit bob@LAB.TEST
sudo docker compose exec client python3 client.py
```

Résultat attendu : JSON `"statut": "REFUSE"` avec `bob@LAB.TEST`. Le processus client retourne un code non nul dans ce cas : c'est normal. Restaurer Alice :

```bash
sudo docker compose exec client kdestroy
sudo docker compose exec client kinit alice@LAB.TEST
```

## 8. Activer mTLS et démontrer le contrôle du certificat client

### Test positif : client avec certificat

```bash
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=1 \
  docker compose up -d --force-recreate app client
sudo docker compose exec app printenv REQUIRE_MTLS
sudo docker compose exec client printenv TLS_CLIENT_CERT
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client python3 client.py
```

Les deux variables doivent afficher `1`. L'accès d'Alice est attendu : le serveur valide le certificat X.509 **puis** l'identité GSSAPI et l'ACL.

### Test négatif : certificat client absent

```bash
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=0 \
  docker compose up -d --force-recreate app client
sudo docker compose exec client kinit alice@LAB.TEST
sudo docker compose exec client python3 client.py
sudo docker compose logs --tail=50 app
```

Le client doit échouer ; l'erreur peut être `ssl.SSLEOFError` ou une alerte TLS 1.3. Vérifier le journal `app` pour un refus de certificat client (`PEER_DID_NOT_RETURN_A_CERTIFICATE`, par exemple). La ligne « connexion TLS vérifiée » côté client n'est **pas une preuve** que mTLS a été accepté par le serveur.

Rétablir mTLS valide :

```bash
sudo env REQUIRE_MTLS=1 TLS_CLIENT_CERT=1 \
  docker compose up -d --force-recreate app client
```

## 9. Tester PKINIT : obtenir un TGT avec un certificat

**PKINIT se produit au moment de `kinit`**, pas pendant `app/client.py`. Il utilise `alice-pkinit.crt` et `alice-pkinit.key`, distincts de la paire TLS client.

```bash
sudo docker compose exec client kdestroy
sudo docker compose exec -e KRB5_TRACE=/dev/stderr client \
  kinit \
    -X 'X509_user_identity=FILE:/run/pkinit/alice.crt,/run/pkinit/alice.key' \
    -X 'X509_anchors=FILE:/run/trust/ca.crt' \
    alice@LAB.TEST
sudo docker compose exec client klist -e
sudo docker compose exec client python3 client.py
```

- `-X X509_user_identity` donne le certificat et la clé privée d'Alice au plugin PKINIT.
- `-X X509_anchors` précise l'ancre de confiance pour le KDC.
- `KRB5_TRACE` doit montrer que le plugin PKINIT a été employé ; **`klist` seul ne prouve pas** le mécanisme de préauthentification.
- Si `kinit` demande le mot de passe Kerberos ou échoue, **ne pas annoncer PKINIT réussi**. Vérifier `krb5-pkinit`, les extensions des certificats, les permissions et `sudo docker compose logs kdc`.

## 10. Exploitation, dépannage et sécurité

| Symptôme | Vérification / solution |
|---|---|
| `Cannot connect to Docker daemon` | `sudo docker info`, `sudo systemctl start docker` ; sous WSL2 vérifier l'intégration Docker. |
| `source path ... pki/... not found` ou montage d'un répertoire à la place du fichier | La CA et les certificats doivent être générés **avant** `docker compose up`. |
| `Base Kerberos absente` | Initialiser la base une seule fois avec `kdb5_util create -s`. |
| `No credentials were supplied` | Exécuter `kinit`, puis vérifier `klist`. |
| `Key table entry not found` | Vérifier le principal `HTTP/app.lab.test`, la keytab et ses permissions ; ne pas régénérer à l'aveugle. |
| `Permission denied` sur `/run/tls/app.key` | Vérifier l'UID 10001 et `pki/private/app-tls.key`. |
| `Hostname mismatch` | Le SAN du certificat serveur doit contenir `app.lab.test`, qui doit aussi être passé comme `server_hostname`. |
| `SSLEOFError` en mTLS négatif | Comportement possible lorsque le serveur refuse un client sans certificat ; voir les logs de `app`. |
| `Clock skew too great` | Corriger l'heure de Debian / du système WSL. |

Outils de diagnostic :

```bash
sudo docker compose config --quiet
sudo docker compose ps
sudo docker compose logs --tail=50 kdc app
sudo docker compose exec client klist -f -e
sudo docker compose exec kdc kadmin.local -q 'getprinc alice'
```

### Arrêt et relance

```bash
sudo docker compose down                  # conserve la base KDC
sudo docker compose up -d kdc app client   # relance sur la même base
```

**Ne pas utiliser `docker compose down -v`** : `-v` efface également le volume persistant du KDC. Les certificats dans `pki/` et la keytab dans `secrets/` restent confidentiels ; ne pas les ajouter à Git ni à une image Docker.

### Contrôles de sécurité et limites

- TLS valide la CA et le nom du serveur ; en mTLS le serveur vérifie la chaîne et l'usage du certificat client.
- Le code ne lie **pas automatiquement** le SAN client mTLS au principal Kerberos authentifié par GSSAPI ; il applique une ACL séparée.
- Aucun contrôle systématique de révocation CRL/OCSP n'est configuré dans l'application Python ; cette limite doit être connue.
- Une CA dont la clé privée est compromise ne peut plus servir d'ancre de confiance sûre ; protéger `pki/private/ca.key` et la phrase de passe.
- Le réseau Docker est interne et **aucun port** n'est exposé par Compose : les tests s'effectuent depuis les conteneurs ou un conteneur d'audit explicitement connecté à ce réseau.

**Étape suivante :** après validation du KDC et de TLS, utiliser le [Guide 2 — AS-REP Roasting et Kerberoasting](GUIDE-02-ATTAQUES-ASREP-KERBEROASTING.md). Il crée exclusivement des **comptes de démonstration**, sans modifier la clé de l'application `HTTP/app.lab.test`.

### Références techniques

- Docker Engine, installation sur Debian : https://docs.docker.com/engine/install/debian/
- MIT Kerberos documentation : https://web.mit.edu/kerberos/krb5-latest/doc/
- Python `ssl` : https://docs.python.org/3/library/ssl.html
