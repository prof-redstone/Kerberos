# Mini-Kerberos — guide d'implémentation

> Objectif : une démo **simple et lisible** de Kerberos, centrée sur la cryptographie.
> Un seul serveur expose les 3 services (AS, TGS, service de fichiers), un client
> déroule les 3 phases. Le réseau n'est qu'un support : HTTP + JSON.

## Sommaire

1. [Ce qui a été construit](#1-ce-qui-a-été-construit)
2. [Arborescence](#2-arborescence)
3. [Lancer le projet](#3-lancer-le-projet)
4. [Docker expliqué simplement](#4-docker-expliqué-simplement)
5. [Le workflow, phase par phase](#5-le-workflow-phase-par-phase)
6. [Le code, fichier par fichier](#6-le-code-fichier-par-fichier)
7. [Ce qui est simplifié / limites](#7-ce-qui-est-simplifié--limites)
8. [Idées d'extension](#8-idées-dextension)
9. [Dépannage](#9-dépannage)
10. [Aide-mémoire Docker](#10-aide-mémoire-docker)

---

## 1. Ce qui a été construit

Deux conteneurs seulement :

| Conteneur | Rôle |
| :--- | :--- |
| `server` | Un seul programme Python qui expose les **3 services** sur le port 8000 : `/as`, `/tgs`, `/files`. |
| `client` | Déroule les 3 phases, puis s'arrête. |

```mermaid
flowchart LR
    subgraph net["Réseau Docker : kerberos_default"]
        C["client"]
        S["server:8000<br/>/as  /tgs  /files"]
    end

    C -->|"1. POST /as"| S
    C -->|"2. POST /tgs"| S
    C -->|"3. POST /files"| S
```

Le serveur contient trois **objets séparés**, chacun avec seulement les clés de son rôle :

| Objet | Clés qu'il possède |
| :--- | :--- |
| `AuthenticationServer` | `K_alice`, `K_bob`, `K_tgs` |
| `TicketGrantingServer` | `K_tgs`, `K_files` |
| `FileService` | `K_files` + la liste des clients autorisés |

Même si tout tourne dans le même processus (simplicité), la séparation
cryptographique reste visible dans le code : le service de fichiers ne reçoit
jamais `K_tgs`, et l'AS ne reçoit jamais `K_files`.

Points importants :

- **Cryptographie réelle** : AES-GCM pour les tickets et authenticators,
  PBKDF2-HMAC-SHA256 (200 000 itérations) pour les clés de longue durée.
- **Tickets opaques** : le client ne lit jamais un ticket, il est chiffré pour
  le TGS ou pour le service.
- **Anti-rejeu** : timestamp + `nonce` + cache des triplets déjà vus.
- **Démos** : Alice autorisée, Bob refusé par l'ACL, rejeu rejeté, ticket altéré rejeté.

---

## 2. Arborescence

```text
Kerberos/
├── Dockerfile                  # installe cryptography et lance server.py
├── requirements.txt            # cryptography
├── docker-compose.yml          # 2 services : server et client
├── .dockerignore
├── .gitignore
│
├── config.py                   # REALM, utilisateurs, secrets, durées
├── crypto.py                   # PBKDF2, AES-GCM, cache anti-rejeu
├── server.py                   # AS + TGS + service de fichiers
├── client.py                   # les 3 phases + modes de démo
│
├── diagramme.md                # diagramme de séquence du protocole
├── glossary.md                 # vocabulaire Kerberos
├── implementation.md           # ce guide
└── README.md                   # énoncé du projet
```

Quatre fichiers Python suffisent. Pas de packages, pas de couches d'abstraction :
tout se lit de haut en bas.

---

## 3. Lancer le projet

### Pré-requis

- Docker Desktop installé et **démarré**.
- Aucun `pip install` local : les dépendances sont installées dans l'image.

### Commandes principales

```powershell
# 1. Construire et démarrer le serveur en arrière-plan
docker compose up -d --build server

# 2. Lancer le client (Alice, autorisée)
docker compose run --rm client

# 3. Arrêter et nettoyer
docker compose down
```

`docker compose up --build` fonctionne aussi : le serveur et le client démarrent,
le client exécute les 3 phases puis s'arrête, le serveur continue de tourner
(Ctrl+C pour arrêter).

### Voir le serveur et le client dans deux terminaux

Ouvre deux PowerShell dans le dossier du projet.

```powershell
# Terminal 1 : le serveur au premier plan, ses logs défilent
docker compose up --build server
```

```powershell
# Terminal 2 : le client, autant de fois que nécessaire
docker compose run --rm client
```

Le serveur reste dans le terminal 1 ; chaque `docker compose run` du terminal 2
affiche le déroulé complet du client. Pour arrêter : `Ctrl+C` dans le terminal 1,
puis `docker compose down`.

### Scénarios de test

| Scénario | Commande | Résultat attendu |
| :--- | :--- | :--- |
| Alice, autorisée | `docker compose run --rm client` | `Access granted` + fichiers |
| Bob, refusé par l'ACL | `docker compose run --rm -e CLIENT_ID=bob -e PASSWORD=bob-password client` | `Access denied: access denied by application policy` |
| Rejeu | `docker compose run --rm -e DEMO=replay client` | `Replay rejected (expected).` |
| Ticket altéré | `docker compose run --rm -e DEMO=tamper client` | `Tampered ticket rejected (expected).` |
| Mauvais mot de passe | `docker compose run --rm -e PASSWORD=wrong client` | Échec du déchiffrement de la clé de session |

Variables lues par le client : `CLIENT_ID`, `PASSWORD`, `SERVER_URL`, `DEMO`.
Le serveur lit `PORT` (défaut `8000`).

### Sortie attendue (Alice, résumé)

```text
PHASE 1 - Authentication (alice -> Authentication Server)
  2. received: TGT (opaque) + encrypted session key
     K_c_tgs = P1xtdc1Y...
PHASE 2 - Authorization (alice -> Ticket Granting Server)
  4. received: service ticket (opaque) + encrypted session key
     K_c_s = vy243vQE...
PHASE 3 - Service access (alice -> File Service)
     server proof verified (timestamp + 1)
Access granted.
Files: budget.xlsx, notes.txt, photo.png
Workflow complete.
```

### Commandes utiles

| But | Commande |
| :--- | :--- |
| Reconstruire et relancer le serveur | `docker compose up -d --build server` |
| Relancer seulement le client | `docker compose run --rm client` |
| Voir les logs | `docker compose logs -f server` |
| Arrêter et supprimer | `docker compose down` |
| Lister les conteneurs | `docker compose ps` |
| Entrer dans le serveur | `docker compose exec server sh` |

---

## 4. Docker expliqué simplement

### 4.1 Image vs conteneur

- Une **image** est une recette figée : Python + `cryptography` + le code.
- Un **conteneur** est une instance en train de tourner à partir de cette image.

### 4.2 Le `Dockerfile`

```dockerfile
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "server.py"]
```

| Ligne | Explication |
| :--- | :--- |
| `FROM python:3.12-slim` | Python 3.12 sur une Debian minimale. |
| `WORKDIR /app` | Dossier de travail dans l'image. |
| `ENV PYTHONUNBUFFERED=1` | Les `print` sortent immédiatement dans les logs. |
| `COPY requirements.txt .` | Copie d'abord la liste des dépendances (cache Docker). |
| `RUN pip install ...` | Installe `cryptography` dans l'image. |
| `COPY . .` | Copie le projet dans `/app`. |
| `CMD [...]` | Lance le serveur par défaut. |

`requirements.txt` est copié **avant** le code : tant qu'il ne change pas,
Docker réutilise la couche `pip install` du cache.

### 4.3 Le `docker-compose.yml`

```yaml
services:
  server:
    build: .
    command: python server.py
    environment:
      PORT: "8000"
    ports:
      - "8000:8000"

  client:
    build: .
    command: python client.py
    environment:
      SERVER_URL: "http://server:8000"
      CLIENT_ID: "alice"
      PASSWORD: "alice-password"
      DEMO: "none"
    depends_on:
      - server
```

| Clé | Rôle |
| :--- | :--- |
| `services:` | Les deux conteneurs. |
| `build: .` | Construit l'image avec le `Dockerfile` courant. |
| `command:` | Remplace le `CMD` du Dockerfile. |
| `environment:` | Variables passées au programme. |
| `ports:` | `"hôte:conteneur"`, utile pour tester depuis Windows. |
| `depends_on:` | Démarre le serveur avant le client (mais pas forcément prêt). |

### 4.4 Réseau et noms de services

Docker Compose crée un réseau et y attache les deux conteneurs. Le nom du service
sert de nom DNS : depuis `client`, `server` résout vers l'IP du serveur.
C'est pourquoi le client utilise `http://server:8000` et non `localhost:8000`.
Dans un conteneur, `localhost` désigne le conteneur lui-même.

### 4.5 Pourquoi `depends_on` ne suffit pas

`depends_on` attend que le conteneur soit **démarré**, pas que le serveur HTTP
soit **prêt**. Le client appelle donc `wait_for("/health")` avant de commencer.

### 4.6 Pas de volume

Le code est copié dans l'image. Après une modification d'un `.py`, il faut
reconstruire : `docker compose up -d --build server`.

---

## 5. Le workflow, phase par phase

### 5.1 Les clés

Clés de longue durée : PBKDF2-HMAC-SHA256, 200 000 itérations, 32 octets,
sel `f"{REALM}{principal}"` avec `REALM = "MINI.TEST"`.

| Clé | Dérivée de | Connue par |
| :--- | :--- | :--- |
| `K_alice` | `PBKDF2("alice-password", "MINI.TESTalice")` | client Alice, AS |
| `K_bob` | `PBKDF2("bob-password", "MINI.TESTbob")` | client Bob, AS |
| `K_tgs` | `PBKDF2("tgs-secret", "MINI.TESTtgs")` | AS, TGS |
| `K_files` | `PBKDF2("files-secret", "MINI.TESTfiles")` | TGS, service |
| `K_c_tgs` | 32 octets aléatoires (base64) | client, TGS |
| `K_c_s` | 32 octets aléatoires (base64) | client, service |

Les clés de session changent à chaque exécution.

### 5.2 Phase 1 — Authentification (`POST /as`)

Le client envoie :

```json
{ "client_id": "alice", "tgs_id": "tgs", "timestamp": 1760000000 }
```

L'AS vérifie que le client existe, génère `K_c_tgs`, construit le **TGT** :

```json
{
  "kind": "TGT",
  "session_key": "<K_c_tgs>",
  "client_id": "alice",
  "tgs_id": "tgs",
  "issued_at": 1760000000,
  "lifetime": 300
}
```

puis renvoie :

```json
{
  "ticket": "<TGT chiffré avec K_tgs>",
  "encrypted_session_key": "<K_c_tgs chiffré avec K_alice>"
}
```

Le client déchiffre la clé de session avec son mot de passe. Il **ne peut pas**
lire le TGT, chiffré pour le TGS.

> Simplification : l'AS ne vérifie pas le timestamp de cette première requête.
> Ce timestamp n'est pas authentifié, donc le vérifier n'apporterait rien ici.

### 5.3 Phase 2 — Autorisation (`POST /tgs`)

Le client envoie :

```json
{
  "ticket": "<TGT chiffré>",
  "authenticator": "<{client_id, timestamp, nonce} chiffré avec K_c_tgs>",
  "service_id": "files"
}
```

Le TGS :

1. déchiffre le TGT avec `K_tgs` ;
2. vérifie `kind`, `tgs_id` et l'expiration ;
3. déchiffre l'authenticator avec `K_c_tgs` ;
4. vérifie `client_id`, la fraîcheur (`abs(now - timestamp) <= 300`) et le cache anti-rejeu ;
5. vérifie le `service_id` demandé ;
6. génère `K_c_s`, construit le **ticket de service** :

```json
{
  "kind": "SERVICE_TICKET",
  "session_key": "<K_c_s>",
  "client_id": "alice",
  "service_id": "files",
  "issued_at": 1760000001,
  "lifetime": 300
}
```

7. le chiffre avec `K_files` ;
8. chiffre `K_c_s` avec `K_c_tgs` ;
9. renvoie ticket + clé de session chiffrée.

### 5.4 Phase 3 — Accès au service (`POST /files`)

Le client envoie :

```json
{
  "ticket": "<ticket de service chiffré>",
  "authenticator": "<{client_id, timestamp, nonce} chiffré avec K_c_s>"
}
```

Le service :

1. déchiffre le ticket avec `K_files` ;
2. vérifie `kind`, `service_id` et l'expiration ;
3. déchiffre l'authenticator avec `K_c_s` ;
4. vérifie `client_id`, la fraîcheur et le cache anti-rejeu ;
5. applique l'ACL : `client_id` doit être dans `ALLOWED_CLIENTS` ;
6. renvoie les fichiers et une preuve :

```json
{
  "ok": true,
  "message": "Access granted",
  "files": ["budget.xlsx", "notes.txt", "photo.png"],
  "server_proof": "<{timestamp: ts + 1} chiffré avec K_c_s>"
}
```

Le client déchiffre `server_proof` et vérifie qu'il vaut `timestamp + 1`.
C'est l'**authentification mutuelle** : le service prouve qu'il connaît `K_c_s`.

### 5.5 Les démos

- `DEMO=replay` : après un accès réussi, le client renvoie **exactement** la même
  requête. Le service retrouve `(client_id, timestamp, nonce)` dans son cache et
  répond `403 replay detected`.
- `DEMO=tamper` : le client modifie **un seul octet** du ticket de service avant
  de l'envoyer. AES-GCM échoue à vérifier le tag d'authentification et le serveur
  répond `400 decryption failed`. C'est la preuve de l'intégrité offerte par GCM.
- `CLIENT_ID=bob` : Bob obtient un TGT et un ticket de service (le KDC le connaît),
  mais le service applique sa politique et renvoie `403 access denied by
  application policy`. Authentification ≠ autorisation.

### 5.6 Correspondance avec `diagramme.md`

| Phase | Endpoint | Chiffré avec | Résultat |
| :--- | :--- | :--- | :--- |
| 1. Authentification | `/as` | `K_alice` pour la clé, `K_tgs` pour le TGT | `K_c_tgs` |
| 2. Autorisation | `/tgs` | `K_tgs`, puis `K_c_tgs` | `K_c_s` |
| 3. Accès | `/files` | `K_files`, puis `K_c_s` | fichiers + preuve |

---

## 6. Le code, fichier par fichier

Ordre de lecture conseillé : `config.py` (les paramètres), puis `crypto.py` (les
primitives), puis `server.py` (les trois rôles), puis `client.py` (le scénario).

Chaque fonction importante commence par une docstring qui explique **pourquoi**
elle existe et **quelle propriété de sécurité** elle assure, plutôt que de
paraphraser son nom. Les commentaires dans le corps signalent uniquement les
points non évidents (séparation des clés, cache anti-rejeu, gestion d'`InvalidTag`).

### 6.1 `config.py`

| Élément | Ligne | Rôle |
| :--- | :--- | :--- |
| `REALM` | 5 | `"MINI.TEST"`, préfixe des sels PBKDF2. |
| `TGS_ID`, `SERVICE_ID` | 8-9 | Principals `tgs` et `files`. |
| `CLIENT_PASSWORDS` | 13 | Alice et Bob (mot de passe → clé via PBKDF2). |
| `TGS_SECRET`, `SERVICE_SECRET` | 20-21 | Secrets des clés longues (jouet). |
| `ALLOWED_CLIENTS` | 25 | ACL du service : `{"alice"}`. |
| `TICKET_LIFETIME`, `MAX_CLOCK_SKEW` | 28-29 | 300 s chacun. |

Les commentaires du fichier expliquent notamment pourquoi le realm et le nom du
principal entrent dans le sel, et pourquoi l'ACL est séparée de l'authentification.

### 6.2 `crypto.py`

| Élément | Ligne | Rôle |
| :--- | :--- | :--- |
| `derive_key(password, principal)` | 22 | PBKDF2-HMAC-SHA256 → 32 octets. |
| `new_session_key()` | 38 | 32 octets aléatoires → base64. |
| `new_nonce()` | 47 | 8 octets aléatoires → 16 caractères hex. |
| `encrypt(key, value)` | 61 | JSON → AES-GCM → `base64(nonce + ciphertext)`. |
| `decrypt(key, token)` | 74 | base64 → AES-GCM → JSON. |
| `ReplayCache` | 87 | Cache mémoire avec verrou. |
| `check_and_store(key)` | 99 | Purge les vieilles entrées, refuse un doublon. |

AES-GCM est **authentifié** : toute altération du ticket ou de l'authenticator
fait échouer le déchiffrement. C'est ce qui rend la démo `DEMO=tamper` possible.
Les docstrings précisent que base64 n'est qu'un encodage (pas une protection),
que la clé de session est aléatoire, et que le nonce sert uniquement à distinguer
deux authenticators.

### 6.3 `server.py`

Le module regroupe les trois rôles dans un seul processus, mais chaque classe ne
reçoit que ses clés :

| Classe | Clés reçues | Ce qu'elle ne peut pas faire |
| :--- | :--- | :--- |
| `AuthenticationServer` | clients + `K_tgs` | lire un ticket de service |
| `TicketGrantingServer` | `K_tgs` + `K_files` | dériver un mot de passe client |
| `FileService` | `K_files` + ACL | lire un TGT |

| Élément | Ligne | Rôle |
| :--- | :--- | :--- |
| `ApiError` | 43 | Exception avec statut HTTP + JSON d'erreur. |
| `AuthenticationServer` | 52 | Première porte du KDC. |
| `issue_tgt(client_id)` | 63 | Vérifie le client, crée le TGT et la clé chiffrée. |
| `TicketGrantingServer` | 100 | Deuxième porte du KDC. |
| `issue_service_ticket(...)` | 113 | Vérifie TGT + authenticator, crée le ticket de service. |
| `FileService` | 165 | Service protégé + ACL. |
| `access(...)` | 178 | Vérifie le ticket, l'authenticator, le rejeu et l'ACL. |
| `AS`, `TGS`, `FILES` | 230-232 | Les 3 objets, instanciés avec leurs clés respectives. |
| `Handler` | 235 | `BaseHTTPRequestHandler`. |
| `do_POST` | 261 | Route `/as`, `/tgs`, `/files`. |
| `main` | 296 | Écoute sur `PORT` (8000 par défaut). |

Gestion des erreurs dans `do_POST` :

- `ApiError` → statut contrôlé (`403` pour un rejeu ou un refus d'ACL) ;
- `InvalidTag` (AES-GCM) → `400 decryption failed` ;
- autre exception → `400` avec le message.

### 6.4 `client.py`

| Élément | Ligne | Rôle |
| :--- | :--- | :--- |
| Variables d'environnement | 18-21 | `CLIENT_ID`, `PASSWORD`, `SERVER_URL`, `DEMO`. |
| `HttpError` | 24 | Porte le statut et le JSON d'erreur. |
| `post(path, body)` | 38 | POST JSON vers le serveur. |
| `wait_for(url)` | 62 | Attend que `/health` réponde. |
| `tamper(token)` | 78 | Modifie un octet d'un ticket base64. |
| `banner(title)` | 89 | Affiche un titre de phase. |
| `main()` | 97 | Déroule les 3 phases et les démos. |

`main()` fait, dans l'ordre :

1. attend le serveur ;
2. dérive `K_alice` (ou `K_bob`) depuis le mot de passe ;
3. phase 1 : `/as` → TGT + `K_c_tgs` ;
4. phase 2 : `/tgs` → ticket de service + `K_c_s` ;
5. phase 3 : `/files` → fichiers + preuve ;
6. vérifie la preuve, puis lance `DEMO=replay` ou `DEMO=tamper` si demandé.

Les docstrings de `post`, `wait_for` et `tamper` expliquent les points utiles :
pourquoi les erreurs HTTP sont conservées, pourquoi `depends_on` ne suffit pas,
et comment un seul octet modifié permet de démontrer l'intégrité d'AES-GCM.

---

## 7. Ce qui est simplifié / limites

| Simplification | Conséquence |
| :--- | :--- |
| Un seul processus serveur | En vrai, le service de fichiers est une autre machine. Ici la séparation est assurée par le code (chaque objet ne reçoit que ses clés). |
| Secrets codés en dur | `TGS_SECRET`, `SERVICE_SECRET`, mots de passe dans `config.py`. En vrai : keytab / base KDC. |
| Pas de TLS | HTTP en clair dans le réseau Docker local. Les secrets ne sont pas protégés en transit. |
| Un seul service | `SERVICE_ID = "files"` est fixe. |
| ACL statique | Une simple liste de noms, sans groupes ni rôles. |
| Cache anti-rejeu en mémoire | Perdu au redémarrage, non partagé entre instances. |
| Pas de base KDC | Les clés sont recalculées au démarrage. |
| Pas de renouvellement / rotation | Tickets de 300 s, clés fixes. |
| Client « one-shot » | Pas de cache de tickets entre deux exécutions. |
| Horloges | Les conteneurs partagent l'horloge de l'hôte ; `abs(...)` tolère un futur proche. |
| Pas de FAST / PAC / délégation | Hors périmètre de la démo. |
| Pas de `healthcheck` Compose | La synchronisation est gérée par `wait_for`. |

---

## 8. Idées d'extension

1. **Plusieurs services** : un dictionnaire `SERVICES = {"files": ..., "mail": ...}`.
2. **Base KDC** : principals et clés dans un fichier JSON monté en volume.
3. **TLS** : certificats et HTTPS pour protéger le transport.
4. **Renouvellement de tickets** : endpoint dédié, durées de vie distinctes.
5. **Cache anti-rejeu persistant** : SQLite ou Redis.
6. **ACL plus riche** : groupes, rôles, permissions par fichier.
7. **Tests** : unitaires sur `crypto` / `ReplayCache`, intégration Docker.
8. **Logs structurés** : JSON pour analyser le workflow.
9. **Volumes Docker** : rechargement à chaud pendant le développement.
10. **Interface web** : visualiser les 3 phases et les tickets (sans les lire).

---

## 9. Dépannage

| Problème | Cause / solution |
| :--- | :--- |
| `failed to connect to the docker API` | Docker Desktop n'est pas démarré. |
| `port is already allocated` | Port 8000 pris : change `"8000:8000"` en `"18000:8000"`. |
| Le client attend indéfiniment | Le serveur n'est pas prêt : `docker compose logs server`. |
| Mes modifications ne sont pas prises en compte | Rebuild : `docker compose up -d --build server`. |
| `ModuleNotFoundError: cryptography` | Image non reconstruite : `docker compose build --no-cache`. |
| `InvalidTag` côté client | Mauvais mot de passe ou clé désynchronisée. |
| Bob obtient `403` | Normal : Bob n'est pas dans `ALLOWED_CLIENTS`. |
| `DEMO=tamper` renvoie `400` | Normal : AES-GCM a détecté l'altération. |
| `DEMO=replay` renvoie `403` | Normal : le cache anti-rejeu a détecté le doublon. |
| Je veux repartir de zéro | `docker compose down --rmi local` puis rebuild. |

---

## 10. Aide-mémoire Docker

```powershell
# Construire et démarrer le serveur
docker compose up -d --build server

# Lancer les trois services au premier plan
docker compose up --build

# Voir l'état
docker compose ps

# Voir les logs
docker compose logs -f server

# Lancer le client
docker compose run --rm client

# Bob (refus attendu)
docker compose run --rm -e CLIENT_ID=bob -e PASSWORD=bob-password client

# Rejeu
docker compose run --rm -e DEMO=replay client

# Ticket altéré
docker compose run --rm -e DEMO=tamper client

# Entrer dans le serveur
docker compose exec server sh

# Arrêter et supprimer
docker compose down

# Tout supprimer, y compris les images locales
docker compose down --rmi local

# Vérifier la config Compose sans lancer
docker compose config
```
