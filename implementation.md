# Mini-Kerberos — guide d'implémentation

> Ce document explique **ce qui a été construit**, **comment le lancer**, et **pourquoi chaque pièce existe**.
> Il complète `diagramme.md` (le protocole) et `glossary.md` (le vocabulaire).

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

Une version jouet de Kerberos, répartie en **trois conteneurs Docker** :

| Conteneur | Rôle | Ce qu'il expose |
| :--- | :--- | :--- |
| `kdc` | Key Distribution Center : contient l'**AS** et le **TGS** dans un seul processus | `/health`, `/as`, `/tgs` sur le port 8080 |
| `service` | Service protégé (serveur de fichiers factice) | `/health`, `/access` sur le port 8081 |
| `client` | Le client qui déroule les 3 phases | aucun port (il appelle les autres) |

```mermaid
flowchart LR
    subgraph net["Réseau Docker : kerberos_default"]
        C["client<br/>(s'exécute puis s'arrête)"]
        K["kdc:8080<br/>AS + TGS"]
        S["service:8081<br/>service protégé"]
    end

    C -->|"POST /as puis POST /tgs"| K
    C -->|"POST /access"| S
    K -.->|"clé du service partagée hors ligne"| S
```

Points importants :

- **Cryptographie réelle** : AES-GCM pour les tickets et les authenticators,
  PBKDF2-HMAC-SHA256 pour dériver les clés de longue durée (`common/crypto.py`).
- **Deux comptes** : `alice` (autorisée) et `bob` (authentifiée mais refusée par
  la politique applicative du service).
- **Protection contre le rejeu** : chaque authenticator contient un `nonce`, et
  le TGS comme le service mémorisent les triplets `(client_id, timestamp, nonce)`
  déjà vus.
- **Démo de rejeu** : avec `REPLAY_DEMO=1`, le client renvoie volontairement la
  même requête `/access` et le service la rejette avec un `403 replay detected`.
- **Le workflow fonctionne réellement de bout en bout** : le client s'authentifie,
  obtient un TGT, obtient un ticket de service, accède au service, vérifie la
  preuve du serveur, puis affiche les fichiers.

---

## 2. Arborescence

```text
Kerberos/
├── Dockerfile                  # recette de l'image Python commune aux 3 conteneurs
├── requirements.txt            # dépendance cryptography
├── docker-compose.yml          # décrit les 3 services et le réseau
├── .dockerignore               # fichiers à ne pas envoyer au build Docker
├── .gitignore                  # fichiers à ne pas versionner (__pycache__, etc.)
│
├── common/
│   ├── __init__.py
│   ├── config.py               # REALM, identifiants, secrets, durées
│   ├── crypto.py               # AES-GCM + PBKDF2 (vraie cryptographie)
│   ├── protocol.py             # helpers HTTP/JSON, horloge, clés, HttpError
│   └── replay.py               # cache anti-rejeu en mémoire
│
├── kdc/
│   ├── __init__.py
│   └── server.py               # AS + TGS (endpoints /as et /tgs)
│
├── service/
│   ├── __init__.py
│   └── server.py               # service protégé (endpoint /access + ACL)
│
├── client/
│   ├── __init__.py
│   └── main.py                 # déroule les 3 phases (+ démo de rejeu)
│
├── diagramme.md                # diagramme de séquence du protocole
├── glossary.md                 # définitions des termes Kerberos
├── implementation.md           # ce guide
└── README.md                   # énoncé du projet
```

> Les dossiers `common`, `kdc`, `service`, `client` sont des **packages Python**.
> C'est pour cela qu'on les lance avec `python -m kdc.server`, etc.

---

## 3. Lancer le projet

### Pré-requis

- Docker Desktop installé et **démarré** (l'icône doit indiquer que le moteur tourne).
- Aucun `pip install` local n'est nécessaire : les dépendances sont installées
  **dans l'image** par le `Dockerfile`.

### Commandes principales

Le client est « one-shot » : il s'exécute puis s'arrête. Le plus simple est donc
de démarrer les deux serveurs en arrière-plan, puis de lancer le client à la demande.

```powershell
# 1. Construire et démarrer KDC + service en arrière-plan
docker compose up -d --build kdc service

# 2. Lancer le client (Alice, autorisée)
docker compose run --rm client

# 3. Arrêter et nettoyer
docker compose down
```

`docker compose up --build` fonctionne aussi : Compose démarre les trois services,
le client attend que les serveurs répondent, exécute les 3 phases, puis s'arrête.
`kdc` et `service` continuent de tourner (Ctrl+C pour arrêter).

### Scénarios de test

| Scénario | Commande | Résultat attendu |
| :--- | :--- | :--- |
| Alice, accès autorisé | `docker compose run --rm client` | `Access granted` + liste des fichiers |
| Bob, refusé par l'ACL | `docker compose run --rm -e CLIENT_ID=bob -e PASSWORD=bob-password client` | `Access denied: access denied by application policy` |
| Démo de rejeu | `docker compose run --rm -e REPLAY_DEMO=1 client` | `Replay rejected (expected).` |
| Mauvais mot de passe | `docker compose run --rm -e PASSWORD=wrong client` | Échec au déchiffrement de la clé de session |

> Les variables `CLIENT_ID`, `PASSWORD`, `REPLAY_DEMO`, `KDC_URL` et `SERVICE_URL`
> sont lues depuis l'environnement par `client/main.py`. Les valeurs par défaut
> sont dans `docker-compose.yml` (`alice` / `alice-password`).

### Sortie attendue (Alice, résumé)

```text
PHASE 1 - Authentication (alice -> Authentication Server)
  session key client<->TGS: JJXb/azY...
PHASE 2 - Authorization (alice -> Ticket Granting Server)
  session key client<->service: Os7l7scA...
PHASE 3 - Service access (alice -> Service)
Access granted.
Files: budget.xlsx, notes.txt, photo.png
Workflow complete.
```

### Sortie attendue (Bob, résumé)

```text
PHASE 1 ... 2 ...
PHASE 3 - Service access (bob -> Service)

Access denied: access denied by application policy
Authenticated principal: bob
Kerberos authentication succeeded, but the application ACL refused this user.
```

### Commandes utiles

| But | Commande |
| :--- | :--- |
| Reconstruire et relancer | `docker compose up -d --build kdc service` |
| Relancer **seulement** le client | `docker compose run --rm client` |
| Voir les logs en direct | `docker compose logs -f` |
| Voir uniquement le KDC | `docker compose logs -f kdc` |
| Arrêter et supprimer les conteneurs | `docker compose down` |
| Arrêter sans supprimer | `Ctrl+C` |
| Lister les conteneurs | `docker compose ps` |
| Entrer dans un conteneur | `docker compose exec kdc sh` |

> Astuce : `docker compose up --build --abort-on-container-exit --exit-code-from client`
> arrête tout dès que le client a fini. C'est pratique pour un test automatique.

---

## 4. Docker expliqué simplement

### 4.1 Image vs conteneur

- Une **image** est une recette figée : système + Python + dépendances + ton code.
- Un **conteneur** est une instance en train de tourner à partir de cette image.

Analogie : l'image est le gâteau, le conteneur est la part servie.

### 4.2 Le `Dockerfile`, ligne par ligne

```dockerfile
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "-m", "client.main"]
```

| Ligne | Explication |
| :--- | :--- |
| `FROM python:3.12-slim` | Image de départ : Python 3.12 sur une Debian minimale. |
| `WORKDIR /app` | Dossier de travail **dans** l'image. |
| `ENV PYTHONUNBUFFERED=1` | Les `print` sortent immédiatement dans `docker logs`. |
| `COPY requirements.txt .` | Copie d'abord la liste des dépendances (pour profiter du cache Docker). |
| `RUN pip install ...` | Installe `cryptography` dans l'image. |
| `COPY . .` | Copie le contexte de build (le dossier du projet) dans `/app`. |
| `CMD [...]` | Commande par défaut ; `docker-compose.yml` la remplace pour chaque service. |

On copie `requirements.txt` **avant** le reste du code : tant que ce fichier ne
change pas, Docker réutilise la couche `pip install` du cache.

### 4.3 Le `docker-compose.yml`

```yaml
services:
  kdc:
    build: .
    command: python -m kdc.server
    environment:
      PORT: "8080"
    ports:
      - "8080:8080"

  service:
    build: .
    command: python -m service.server
    environment:
      PORT: "8081"
      ALLOWED_PRINCIPALS: "alice"
    ports:
      - "8081:8081"

  client:
    build: .
    command: python -m client.main
    environment:
      KDC_URL: "http://kdc:8080"
      SERVICE_URL: "http://service:8081"
      CLIENT_ID: "alice"
      PASSWORD: "alice-password"
      REPLAY_DEMO: "0"
    depends_on:
      - kdc
      - service
```

| Clé | Rôle |
| :--- | :--- |
| `services:` | Liste des conteneurs à créer. |
| `build: .` | Construit l'image avec le `Dockerfile` du dossier courant. |
| `command:` | Remplace le `CMD` du Dockerfile pour ce service. |
| `environment:` | Variables d'environnement passées au programme. |
| `ports:` | `"hôte:conteneur"` : rend le port accessible depuis ta machine. |
| `depends_on:` | Démarre les dépendances **avant** (mais ne garantit pas qu'elles soient prêtes). |

### 4.4 Le réseau et les noms de services

Docker Compose crée automatiquement un réseau et y attache tous les services.
Sur ce réseau, **le nom du service est un nom DNS** :

- depuis le conteneur `client`, `kdc` résout vers l'IP du conteneur KDC ;
- c'est pour cela que le client utilise `http://kdc:8080` et non `http://localhost:8080`.

`localhost` dans un conteneur désigne **ce conteneur**, pas la machine hôte.

### 4.5 Ports : `8080:8080`

- Le **premier** numéro est le port sur ta machine (Windows).
- Le **second** est le port dans le conteneur.
- Ce n'est utile que pour tester depuis ta machine (ex. `curl http://localhost:8080/health`).
- Entre conteneurs, on utilise directement le port interne.

### 4.6 Contexte de build et `.dockerignore`

`COPY . .` envoie **tout le dossier** à Docker. `.dockerignore` exclut les fichiers inutiles
(`.git`, `__pycache__`, `*.pyc`, `*.md`, etc.) pour accélérer le build.

### 4.7 Pourquoi `depends_on` ne suffit pas

`depends_on` attend que le conteneur soit **démarré**, pas que le serveur HTTP soit **prêt**.
C'est pour cela que le client appelle `wait_for(...)` sur `/health` avant de commencer.

### 4.8 Pas de volume : le code est copié dans l'image

Le code est figé au moment du build. Si tu modifies un `.py`, il faut reconstruire :

```powershell
docker compose up -d --build kdc service
```

Plus tard, on pourra ajouter un volume pour du rechargement à chaud pendant le développement.

---

## 5. Le workflow, phase par phase

### 5.1 Les clés utilisées

Les **clés de longue durée** sont dérivées avec PBKDF2-HMAC-SHA256
(200 000 itérations, 32 octets de sortie). Le sel dépend du principal :
`f"{REALM}{principal}"`, avec `REALM = "MINI.TEST"`.

| Clé | Dérivée de | Qui la connaît |
| :--- | :--- | :--- |
| `K_alice` | `PBKDF2("alice-password", "MINI.TESTalice")` | client Alice, AS |
| `K_bob` | `PBKDF2("bob-password", "MINI.TESTbob")` | client Bob, AS |
| `K_tgs` | `PBKDF2("tgs-secret", "MINI.TESTtgs")` | AS, TGS (interne au KDC) |
| `K_fileserver` | `PBKDF2("fileserver-secret", "MINI.TESTfileserver")` | TGS, service |
| `K_c_tgs` | 32 octets aléatoires, encodés en base64 | client, TGS |
| `K_c_s` | 32 octets aléatoires, encodés en base64 | client, service |

Les clés de session sont **temporaires** : elles changent à chaque exécution.

### 5.2 Phase 1 — Authentification (`client` → `kdc` `/as`)

Le client envoie en clair :

```json
{
  "client_id": "alice",
  "tgs_id": "tgs",
  "timestamp": 1760000000
}
```

L'AS :

1. cherche `client_id` dans `CLIENT_KEYS` (construit depuis `CLIENT_PASSWORDS`) ;
2. génère `K_c_tgs` ;
3. construit le **TGT** (lisible seulement par le TGS) :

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

4. chiffre ce TGT avec `K_tgs` (AES-GCM) ;
5. chiffre `K_c_tgs` avec `K_alice` ;
6. renvoie `{ "ticket": <TGT chiffré>, "encrypted_session_key": <K_c_tgs chiffré> }`.

Le client déchiffre `encrypted_session_key` avec la clé dérivée de son mot de passe
pour obtenir `K_c_tgs`. Il **ne peut pas** lire le TGT : celui-ci est chiffré pour le TGS.

> Simplification : l'AS ne vérifie pas le timestamp de cette première requête.
> Dans un vrai système, on ajoute une fenêtre de synchronisation d'horloge.

### 5.3 Phase 2 — Autorisation (`client` → `kdc` `/tgs`)

Le client envoie :

```json
{
  "ticket": "<TGT chiffré>",
  "authenticator": "<{client_id, timestamp, nonce} chiffré avec K_c_tgs>",
  "service_id": "fileserver"
}
```

L'`Authenticator` est :

```json
{ "client_id": "alice", "timestamp": 1760000001, "nonce": "a1b2c3d4e5f60708" }
```

Le TGS :

1. déchiffre le TGT avec `K_tgs` → récupère `K_c_tgs` ;
2. vérifie `kind == "TGT"`, `tgs_id == "tgs"` et l'expiration (`abs(now - issued_at) > lifetime`) ;
3. déchiffre l'authenticator avec `K_c_tgs` ;
4. vérifie que l'identifiant correspond et que `abs(now - timestamp) <= 300` ;
5. vérifie le **cache anti-rejeu** sur `(client_id, timestamp, nonce)` :
   un doublon renvoie `403 replay detected` ;
6. vérifie que `service_id == "fileserver"` ;
7. génère `K_c_s` ;
8. construit le **ticket de service** (lisible seulement par le service) :

```json
{
  "kind": "SERVICE_TICKET",
  "session_key": "<K_c_s>",
  "client_id": "alice",
  "service_id": "fileserver",
  "issued_at": 1760000001,
  "lifetime": 300
}
```

9. le chiffre avec `K_fileserver` ;
10. chiffre `K_c_s` avec `K_c_tgs` ;
11. renvoie `{ "ticket": ..., "encrypted_session_key": ... }`.

Le client déchiffre avec `K_c_tgs` pour obtenir `K_c_s`.

### 5.4 Phase 3 — Accès au service (`client` → `service` `/access`)

Le client envoie :

```json
{
  "ticket": "<ticket de service chiffré>",
  "authenticator": "<{client_id, timestamp, nonce} chiffré avec K_c_s>"
}
```

Le service :

1. déchiffre le ticket avec `K_fileserver` → récupère `K_c_s` ;
2. vérifie `kind`, `service_id` et l'expiration ;
3. déchiffre l'authenticator avec `K_c_s` ;
4. vérifie l'identité, la fraîcheur (`abs(now - timestamp) <= 300`) et le **cache anti-rejeu** ;
5. applique la **politique applicative** : `client_id` doit être dans
   `ALLOWED_PRINCIPALS` (par défaut `{"alice"}`). Sinon : `403 access denied by application policy` ;
6. renvoie les fichiers et une **preuve** :

```json
{
  "ok": true,
  "message": "Access granted",
  "files": ["budget.xlsx", "notes.txt", "photo.png"],
  "server_proof": "<{timestamp: ts + 1} chiffré avec K_c_s>"
}
```

Le client déchiffre `server_proof` et vérifie qu'il vaut bien `timestamp + 1`.
C'est l'**authentification mutuelle** optionnelle du diagramme.

### 5.5 Démonstration du rejeu

Avec `REPLAY_DEMO=1`, après un accès réussi, le client renvoie **exactement**
le même `ticket` et le même `authenticator` à `/access`. Le service retrouve le
triplet `(client_id, timestamp, nonce)` dans son cache et répond :

```json
{ "error": "replay detected" }
```

C'est la preuve que l'authenticator à usage unique remplit son rôle. Sans le
`nonce` ni le cache, le même message serait accepté tant que le timestamp reste
dans la fenêtre de 300 secondes.

### 5.6 Correspondance avec `diagramme.md`

| Phase | Endpoint | Clé qui protège le ticket | Clé de session obtenue |
| :--- | :--- | :--- | :--- |
| 1. Authentification | `POST /as` | `K_tgs` | `K_c_tgs` |
| 2. Autorisation | `POST /tgs` | `K_fileserver` | `K_c_s` |
| 3. Accès au service | `POST /access` | — | — (utilise `K_c_s`) |

---

## 6. Le code, fichier par fichier

### 6.1 `common/config.py`

Toutes les constantes partagées :

| Élément | Rôle |
| :--- | :--- |
| `REALM` | `"MINI.TEST"` : sert de préfixe aux sels PBKDF2. |
| `TGS_ID`, `SERVICE_ID` | Noms des principals `tgs` et `fileserver`. |
| `CLIENT_PASSWORDS` | `{"alice": "alice-password", "bob": "bob-password"}` (KDC uniquement). |
| `TGS_SECRET`, `SERVICE_SECRET` | Secrets des clés de longue durée (jouet ; en vrai, hors ligne). |
| `TICKET_LIFETIME` | Durée de vie d'un ticket : 300 s. |
| `MAX_CLOCK_SKEW` | Décalage d'horloge toléré : 300 s. |

### 6.2 `common/crypto.py`

| Élément | Ligne | Rôle |
| :--- | :--- | :--- |
| `derive_key(password, salt)` | 16 | PBKDF2-HMAC-SHA256, 200 000 itérations, 32 octets. |
| `_key_bytes(key)` | 27 | Accepte une clé `bytes` ou une clé encodée en base64. |
| `encrypt(key, value)` | 33 | JSON → AES-GCM → `base64(nonce + ciphertext)`. |
| `decrypt(key, token)` | 42 | base64 → AES-GCM → JSON. |

AES-GCM est un chiffrement **authentifié** : toute altération du ticket ou de
l'authenticator fait échouer le déchiffrement (aucun bit modifié ne passe).

### 6.3 `common/protocol.py`

| Élément | Ligne | Rôle |
| :--- | :--- | :--- |
| `HttpError` | 11 | Exception portant `status`, `reason` et le JSON d'erreur. |
| `now()` | 19 | Timestamp UNIX en secondes (entier). |
| `new_session_key()` | 23 | 32 octets aléatoires → base64 (clé AES-256). |
| `new_nonce()` | 27 | 8 octets aléatoires → 16 caractères hexadécimaux. |
| `post_json(url, body)` | 31 | POST JSON ; convertit un `HTTPError` en `HttpError`. |
| `get_json(url)` | 50 | GET JSON (utilisé pour `/health`). |
| `wait_for(url)` | 55 | Réessaie jusqu'à 30 fois (1 s d'intervalle) tant que le serveur ne répond pas. |

### 6.4 `common/replay.py`

- `ReplayCache(window=300)` (ligne 7) mémorise les clés déjà vues.
- `check_and_store(key)` (ligne 13) :
  - purge les entrées plus vieilles que `window` ;
  - renvoie `False` si la clé est déjà présente, `True` sinon (et l'enregistre).
- Un `threading.Lock` protège le dictionnaire, car `ThreadingHTTPServer`
  traite plusieurs requêtes en parallèle.

> Le cache est **en mémoire** : il est vidé au redémarrage du conteneur.
> C'est suffisant pour la démo ; en production, on utiliserait Redis ou une base.

### 6.5 `kdc/server.py`

- `CLIENT_KEYS` (ligne 21) dérive une clé par client depuis `CLIENT_PASSWORDS`.
- `TGS_KEY` / `SERVICE_KEY` (lignes 25-26) sont dérivées des secrets.
- `TGS_REPLAY_CACHE` (ligne 28) protège la phase 2.
- `KdcHandler` hérite de `BaseHTTPRequestHandler`.
- `do_GET` (ligne 49) sert `/health`.
- `do_POST` (ligne 55) route vers `/as` ou `/tgs`.

`_handle_as` (ligne 69) :

- vérifie que `client_id` est connu ;
- génère `K_c_tgs` ;
- crée et chiffre le TGT ;
- renvoie le TGT + la clé de session chiffrée.

`_handle_tgs` (ligne 102) :

- déchiffre le TGT avec `TGS_KEY` ;
- vérifie le type, le TGS cible et l'expiration ;
- déchiffre l'authenticator avec `K_c_tgs` ;
- vérifie l'identité, le timestamp et le cache anti-rejeu ;
- vérifie `service_id` ;
- crée, chiffre et renvoie le ticket de service.

### 6.6 `service/server.py`

- `SERVICE_KEY` (ligne 17) est dérivée du secret partagé avec le TGS.
- `ALLOWED_PRINCIPALS` (ligne 18) lit `ALLOWED_PRINCIPALS` depuis l'environnement
  (défaut `"alice"`, valeurs séparées par des virgules).
- `ACCESS_REPLAY_CACHE` (ligne 23) protège la phase 3.
- `do_GET` (ligne 46) sert `/health`.
- `do_POST` (ligne 52) accepte uniquement `/access`.

`_handle_access` (ligne 62) :

- déchiffre le ticket de service avec `SERVICE_KEY` ;
- vérifie le type, le service cible et l'expiration ;
- déchiffre l'authenticator avec `K_c_s` ;
- vérifie l'identité, le timestamp et le cache anti-rejeu ;
- applique l'ACL (`ALLOWED_PRINCIPALS`) → `403` si refusé ;
- renvoie les fichiers et `server_proof` (timestamp + 1).

### 6.7 `client/main.py`

- `CLIENT_ID`, `PASSWORD`, `REPLAY_DEMO`, `KDC_URL`, `SERVICE_URL` (lignes 10-15)
  viennent de l'environnement, avec des valeurs par défaut.
- `main()` (ligne 25) exécute les trois phases dans l'ordre.
- `wait_for(...)` attend que `kdc` et `service` soient prêts.
- À chaque phase, le client affiche ce qu'il envoie et ce qu'il reçoit.
- En cas de `403 access denied by application policy`, il affiche un message
  pédagogique (authentification réussie, autorisation refusée).
- À la fin, il vérifie la preuve du service, affiche les fichiers, et lance
  éventuellement la démo de rejeu (`REPLAY_DEMO=1`).

---

## 7. Ce qui est simplifié / limites

| Simplification | Conséquence |
| :--- | :--- |
| Secrets codés en dur | `TGS_SECRET`, `SERVICE_SECRET` et les mots de passe sont dans le code. En vrai : keytab / base KDC / HSM. |
| Pas de base de données KDC | Les clés sont des constantes calculées au démarrage. |
| Clés de session transmises chiffrées | Correct, mais sans TLS un attaquant peut observer le trafic (sans le déchiffrer). |
| Cache anti-rejeu en mémoire | Perdu au redémarrage et non partagé entre plusieurs instances. |
| Un seul service | `SERVICE_ID` est fixe ; pas de catalogue de services. |
| ACL statique | `ALLOWED_PRINCIPALS` est une liste de noms, sans groupes ni rôles. |
| Pas de TLS | HTTP en clair, acceptable seulement dans le réseau Docker local. |
| Pas de renouvellement de ticket | Les tickets expirent après 300 s, sans renouvellement. |
| Pas de rotation de clés | Les clés de longue durée ne changent jamais. |
| Sel PBKDF2 non secret | Le sel évite les tables précalculées mais n'est pas un secret (c'est normal). |
| Client « one-shot » | Il ne conserve pas de cache de tickets entre deux exécutions. |
| Horloges non synchronisées explicitement | Les conteneurs partagent l'horloge de l'hôte ; `abs(...)` tolère un futur proche. |
| `depends_on` sans healthcheck | La synchronisation est gérée par `wait_for`, côté client. |
| 3 images identiques | Chaque service reconstruit la même image ; on pourrait partager une image unique. |
| Pas de FAST / PAC / délégation | Fonctions avancées de Kerberos volontairement hors périmètre. |

---

## 8. Idées d'extension

Dans l'ordre suggéré :

1. **Plusieurs services** : remplacer `SERVICE_ID` par un dictionnaire
   `SERVICES = {"fileserver": ..., "mailserver": ...}` avec une clé par service.
2. **Base KDC** : stocker les principals et leurs clés dans un fichier JSON monté
   en volume, plutôt que dans `common/config.py`.
3. **TLS** : ajouter des certificats et passer en HTTPS pour protéger le trafic
   entre le client et le KDC.
4. **Renouvellement de tickets** : ajouter un endpoint de renouvellement et des
   durées de vie distinctes (TGT plus long que le ticket de service).
5. **Cache anti-rejeu persistant** : utiliser Redis ou SQLite pour survivre aux
   redémarrages et partager le cache entre instances.
6. **ACL plus riche** : groupes, rôles, permissions par fichier.
7. **Tests** : tests unitaires de `crypto` / `ReplayCache` / des handlers, puis
   test d'intégration Docker pour Alice, Bob et le rejeu.
8. **Logs structurés** : JSON logs pour analyser le workflow.
9. **Volumes Docker** : montage du code pour du développement à chaud.
10. **Passer à FastAPI/Flask** si tu veux des routes plus propres (mais
    `http.server` suffit pour comprendre).

---

## 9. Dépannage

| Problème | Cause / solution |
| :--- | :--- |
| `failed to connect to the docker API` | Docker Desktop n'est pas démarré. Lance-le et attends que le moteur soit prêt. |
| `port is already allocated` | Les ports 8080/8081 sont pris. Change le port hôte : `"18080:8080"`. |
| Le client attend indéfiniment | `kdc` ou `service` n'est pas prêt. Regarde `docker compose logs kdc service`. |
| Mes modifications ne sont pas prises en compte | Le code est copié dans l'image. Rebuild : `docker compose up -d --build kdc service`. |
| `ModuleNotFoundError: cryptography` | L'image n'a pas été reconstruite. `docker compose build --no-cache`. |
| `InvalidTag` au déchiffrement | Mauvais mot de passe, ticket altéré, ou clés désynchronisées. |
| Bob obtient `403` | C'est **normal** : Bob s'authentifie mais n'est pas dans `ALLOWED_PRINCIPALS`. |
| Le rejeu est accepté | Tu as probablement lancé le client sans `REPLAY_DEMO=1` ; c'est le comportement normal hors démo. |
| `docker compose` inconnu | Utilise `docker-compose` (ancienne version) ou mets Docker Desktop à jour. |
| Je veux repartir de zéro | `docker compose down --rmi local` puis `docker compose up -d --build kdc service`. |
| Les logs sont vides | Vérifie `PYTHONUNBUFFERED=1` (déjà présent dans le Dockerfile). |

---

## 10. Aide-mémoire Docker

```powershell
# Construire et démarrer KDC + service
docker compose up -d --build kdc service

# Démarrer les trois services au premier plan
docker compose up --build

# Voir l'état
docker compose ps

# Voir les logs
docker compose logs -f
docker compose logs -f kdc

# Relancer seulement le client
docker compose run --rm client

# Tester Bob (refus attendu)
docker compose run --rm -e CLIENT_ID=bob -e PASSWORD=bob-password client

# Tester la détection de rejeu
docker compose run --rm -e REPLAY_DEMO=1 client

# Entrer dans un conteneur
docker compose exec kdc sh

# Arrêter et supprimer conteneurs + réseau
docker compose down

# Tout supprimer, y compris les images locales
docker compose down --rmi local

# Vérifier la config Compose sans lancer
docker compose config
```
