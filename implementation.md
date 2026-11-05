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

- **Aucune dépendance externe** : tout utilise la bibliothèque standard Python (`http.server`, `urllib`, `hashlib`, `secrets`, `json`).
- **La cryptographie est factice** (`common/fake_crypto.py`) : elle sert uniquement à rendre le workflow visible.
- **Le workflow fonctionne réellement de bout en bout** : le client s'authentifie, obtient un TGT, obtient un ticket de service, puis accède au service.
- Les identifiants sont volontairement codés en dur (`alice` / `alice-password`) pour un premier jet.

---

## 2. Arborescence

```text
Kerberos/
├── Dockerfile                  # recette de l'image Python commune aux 3 conteneurs
├── docker-compose.yml          # décrit les 3 services et le réseau
├── .dockerignore               # fichiers à ne pas envoyer au build Docker
├── .gitignore                  # fichiers à ne pas versionner (__pycache__, etc.)
│
├── common/
│   ├── __init__.py
│   ├── fake_crypto.py          # "chiffrement" jouet (XOR + base64)
│   └── protocol.py             # helpers HTTP/JSON, horloge, clés de session
│
├── kdc/
│   ├── __init__.py
│   └── server.py               # AS + TGS (endpoints /as et /tgs)
│
├── service/
│   ├── __init__.py
│   └── server.py               # service protégé (endpoint /access)
│
├── client/
│   ├── __init__.py
│   └── main.py                 # déroule les 3 phases
│
├── diagramme.md                # diagramme de séquence du protocole
├── glossary.md                 # définitions des termes Kerberos
└── README.md                   # énoncé du projet
```

> Les dossiers `common`, `kdc`, `service`, `client` sont des **packages Python**.
> C'est pour cela qu'on les lance avec `python -m kdc.server`, etc.

---

## 3. Lancer le projet

### Pré-requis

- Docker Desktop installé et **démarré** (l'icône doit indiquer que le moteur tourne).
- Aucun `pip install` n'est nécessaire.

### Commande principale

Depuis la racine du projet :

```powershell
docker compose up --build
```

Ce que fait la commande :

1. lit `docker-compose.yml` ;
2. construit l'image à partir du `Dockerfile` ;
3. crée le réseau `kerberos_default` ;
4. démarre `kdc` puis `service` ;
5. démarre `client`, qui attend que les serveurs répondent ;
6. le client exécute les 3 phases, affiche le résultat, puis **s'arrête** ;
7. `kdc` et `service` continuent de tourner (Ctrl+C pour arrêter).

### Sortie attendue (résumé)

```text
PHASE 1 - Authentication (client -> Authentication Server)
  session key client<->TGS: cc40708d...
PHASE 2 - Authorization (client -> Ticket Granting Server)
  session key client<->service: ff23c937...
PHASE 3 - Service access (client -> Service)
Access granted.
Files: budget.xlsx, notes.txt, photo.png
Workflow complete.
```

### Commandes utiles

| But | Commande |
| :--- | :--- |
| Reconstruire et relancer | `docker compose up --build` |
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

- Une **image** est une recette figée : système + Python + ton code.
- Un **conteneur** est une instance en train de tourner à partir de cette image.

Analogie : l'image est le gâteau, le conteneur est la part servie.

### 4.2 Le `Dockerfile`, ligne par ligne

```dockerfile
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY . .
CMD ["python", "-m", "client.main"]
```

| Ligne | Explication |
| :--- | :--- |
| `FROM python:3.12-slim` | Image de départ : Python 3.12 sur une Debian minimale. |
| `WORKDIR /app` | Dossier de travail **dans** l'image. |
| `ENV PYTHONUNBUFFERED=1` | Les `print` sortent immédiatement dans `docker logs`. |
| `COPY . .` | Copie le contexte de build (le dossier du projet) dans `/app`. |
| `CMD [...]` | Commande par défaut ; `docker-compose.yml` la remplace pour chaque service. |

Comme on n'utilise que la bibliothèque standard, il n'y a **pas de `pip install`**.
Le build est donc rapide.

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
    ports:
      - "8081:8081"

  client:
    build: .
    command: python -m client.main
    environment:
      KDC_URL: "http://kdc:8080"
      SERVICE_URL: "http://service:8081"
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
docker compose up --build
```

Plus tard, on pourra ajouter un volume pour du rechargement à chaud pendant le développement.

---

## 5. Le workflow, phase par phase

### 5.1 Les clés utilisées

| Clé | Valeur dans le code | Qui la connaît |
| :--- | :--- | :--- |
| `CLIENT_KEY` | `SHA-256("alice-password")` | client, AS |
| `TGS_KEY` | `SHA-256("tgs-secret")` | AS, TGS (interne au KDC) |
| `SERVICE_KEY` | `SHA-256("fileserver-secret")` | TGS, service |
| `K_c_tgs` | aléatoire (`secrets.token_hex(16)`) | client, TGS |
| `K_c_s` | aléatoire (`secrets.token_hex(16)`) | client, service |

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

1. vérifie que `client_id == "alice"` ;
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

4. chiffre ce TGT avec `TGS_KEY` ;
5. chiffre `K_c_tgs` avec `CLIENT_KEY` ;
6. renvoie `{ "ticket": <TGT chiffré>, "encrypted_session_key": <K_c_tgs chiffré> }`.

Le client déchiffre `encrypted_session_key` avec son mot de passe pour obtenir `K_c_tgs`.
Il **ne peut pas** lire le TGT : celui-ci est chiffré pour le TGS.

> Simplification : l'AS ne vérifie pas le timestamp de cette première requête.
> Dans un vrai système, on ajoute une fenêtre de synchronisation d'horloge.

### 5.3 Phase 2 — Autorisation (`client` → `kdc` `/tgs`)

Le client envoie :

```json
{
  "ticket": "<TGT chiffré>",
  "authenticator": "<{client_id, timestamp} chiffré avec K_c_tgs>",
  "service_id": "fileserver"
}
```

L'`Authenticator` est :

```json
{ "client_id": "alice", "timestamp": 1760000001 }
```

Le TGS :

1. déchiffre le TGT avec `TGS_KEY` → récupère `K_c_tgs` ;
2. déchiffre l'authenticator avec `K_c_tgs` ;
3. vérifie que l'identifiant correspond et que le timestamp n'est pas trop vieux (300 s) ;
4. génère `K_c_s` ;
5. construit le **ticket de service** (lisible seulement par le service) :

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

6. le chiffre avec `SERVICE_KEY` ;
7. chiffre `K_c_s` avec `K_c_tgs` ;
8. renvoie `{ "ticket": ..., "encrypted_session_key": ... }`.

Le client déchiffre avec `K_c_tgs` pour obtenir `K_c_s`.

### 5.4 Phase 3 — Accès au service (`client` → `service` `/access`)

Le client envoie :

```json
{
  "ticket": "<ticket de service chiffré>",
  "authenticator": "<{client_id, timestamp} chiffré avec K_c_s>"
}
```

Le service :

1. déchiffre le ticket avec `SERVICE_KEY` → récupère `K_c_s` ;
2. déchiffre l'authenticator avec `K_c_s` ;
3. vérifie l'identité et la fraîcheur du timestamp ;
4. renvoie les fichiers et une **preuve** :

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

### 5.5 Correspondance avec `diagramme.md`

| Phase | Endpoint | Clé qui protège le ticket | Clé de session obtenue |
| :--- | :--- | :--- | :--- |
| 1. Authentification | `POST /as` | `TGS_KEY` | `K_c_tgs` |
| 2. Autorisation | `POST /tgs` | `SERVICE_KEY` | `K_c_s` |
| 3. Accès au service | `POST /access` | — | — (utilise `K_c_s`) |

---

## 6. Le code, fichier par fichier

### 6.1 `common/fake_crypto.py`

| Élément | Ligne | Rôle |
| :--- | :--- | :--- |
| `derive_key(password)` | 12 | `SHA-256(password)` → clé de longue durée (jouet). |
| `_xor(data, key)` | 17 | XOR octet par octet avec une clé répétée. |
| `encrypt(key, value)` | 21 | JSON → XOR → base64. |
| `decrypt(key, token)` | 27 | base64 → XOR → JSON. |

> **Attention** : ce n'est **pas** de la cryptographie. Un XOR à clé répétée se casse
> trivialement. C'est uniquement pour voir les données circuler sans installer de dépendance.

### 6.2 `common/protocol.py`

| Élément | Ligne | Rôle |
| :--- | :--- | :--- |
| `now()` | 10 | Timestamp UNIX en secondes (entier). |
| `new_session_key()` | 14 | 16 octets aléatoires → 32 caractères hexadécimaux (128 bits). |
| `post_json(url, body)` | 18 | Envoie un POST JSON et renvoie la réponse JSON. |
| `get_json(url)` | 33 | GET JSON (utilisé pour `/health`). |
| `wait_for(url)` | 38 | Réessaie jusqu'à 30 fois (1 s d'intervalle) tant que le serveur ne répond pas. |

### 6.3 `kdc/server.py`

- `KdcHandler` hérite de `BaseHTTPRequestHandler`.
- `do_GET` (ligne 41) sert `/health`.
- `do_POST` (ligne 47) route vers `/as` ou `/tgs`.
- `_handle_as` (ligne 61) :

  - vérifie `client_id` ;
  - génère `K_c_tgs` ;
  - crée et chiffre le TGT ;
  - renvoie le TGT + la clé de session chiffrée.

- `_handle_tgs` (ligne 93) :

  - déchiffre le TGT avec `TGS_KEY` ;
  - déchiffre l'authenticator avec `K_c_tgs` ;
  - vérifie l'identité et le timestamp ;
  - crée, chiffre et renvoie le ticket de service.

### 6.4 `service/server.py`

- `do_GET` (ligne 35) sert `/health`.
- `do_POST` (ligne 41) accepte uniquement `/access`.
- `_handle_access` (ligne 51) :

  - déchiffre le ticket de service avec `SERVICE_KEY` ;
  - déchiffre l'authenticator avec `K_c_s` ;
  - vérifie l'identité et le timestamp ;
  - renvoie les fichiers et `server_proof` (timestamp + 1).

### 6.5 `client/main.py`

- `main()` (ligne 25) exécute les trois phases dans l'ordre.
- `wait_for(...)` attend que `kdc` et `service` soient prêts.
- À chaque phase, le client affiche ce qu'il envoie et ce qu'il reçoit.
- À la fin, il vérifie la preuve du service et affiche les fichiers.

---

## 7. Ce qui est simplifié / limites

| Simplification | Conséquence |
| :--- | :--- |
| Chiffrement XOR + base64 | **Aucune sécurité réelle**. À remplacer par AES-GCM. |
| Identifiants codés en dur | Un seul client `alice`, un seul service `fileserver`. |
| `derive_key` = SHA-256 direct | Pas de sel, pas d'itérations. En vrai : PBKDF2, scrypt ou Argon2. |
| Pas de base de données KDC | Les clés sont des constantes dans le code. |
| Pas de cache anti-rejeu | Seul le timestamp est vérifié (fenêtre de 300 s). Un authenticator volé peut être rejoué dans cette fenêtre. |
| Vérification du timestamp partielle | Seul l'âge est testé (`now - timestamp > 300`) ; un timestamp situé dans le futur passerait. En vrai : `abs(now - timestamp) > skew`. |
| Pas de TLS | HTTP en clair, acceptable seulement dans le réseau Docker local. |
| Pas de renouvellement de ticket | Les tickets expirent après 300 s, sans renouvellement. |
| Pas de rotation de clés | Les clés de longue durée ne changent jamais. |
| Client « one-shot » | Il ne conserve pas de cache de tickets entre deux exécutions. |
| `depends_on` sans healthcheck | La synchronisation est gérée par `wait_for`, côté client. |
| 3 images identiques | Chaque service reconstruit la même image ; on pourrait partager une image unique. |

---

## 8. Idées d'extension

Dans l'ordre suggéré :

1. **Vraie cryptographie** : remplacer `fake_crypto.py` par AES-GCM (`cryptography`),
   avec une clé dérivée par PBKDF2-HMAC-SHA256 (sel + itérations).
2. **Cache anti-rejeu** : mémoriser les `(client_id, timestamp)` déjà vus dans le TGS et le service.
   Cela permet de **démontrer une attaque par rejeu**, exigée par l'énoncé.
3. **Plusieurs clients / services** : remplacer les constantes par des dictionnaires
   `CLIENTS = {...}` et `SERVICES = {...}`.
4. **Renouvellement de tickets** : ajouter un endpoint de renouvellement et des durées de vie distinctes.
5. **Authentification mutuelle obligatoire** : refuser l'accès si le client ne vérifie pas `server_proof`.
6. **Tests** : tests unitaires de `fake_crypto` / des handlers, puis test d'intégration Docker.
7. **Logs structurés** : JSON logs pour analyser le workflow.
8. **Volumes Docker** : montage du code pour du développement à chaud.
9. **Passer à FastAPI/Flask** si tu veux des routes plus propres (mais `http.server` suffit pour comprendre).

---

## 9. Dépannage

| Problème | Cause / solution |
| :--- | :--- |
| `failed to connect to the docker API` | Docker Desktop n'est pas démarré. Lance-le et attends que le moteur soit prêt. |
| `port is already allocated` | Les ports 8080/8081 sont pris. Change le port hôte : `"18080:8080"`. |
| Le client attend indéfiniment | `kdc` ou `service` n'est pas prêt. Regarde `docker compose logs kdc service`. |
| Mes modifications ne sont pas prises en compte | Le code est copié dans l'image. Rebuild : `docker compose up --build`. |
| `docker compose` inconnu | Utilise `docker-compose` (ancienne version) ou mets Docker Desktop à jour. |
| Je veux repartir de zéro | `docker compose down --rmi local` puis `docker compose up --build`. |
| Les logs sont vides | Vérifie `PYTHONUNBUFFERED=1` (déjà présent dans le Dockerfile). |

---

## 10. Aide-mémoire Docker

```powershell
# Construire et démarrer
docker compose up --build

# Démarrer en arrière-plan
docker compose up --build -d

# Voir l'état
docker compose ps

# Voir les logs
docker compose logs -f
docker compose logs -f kdc

# Relancer seulement le client
docker compose run --rm client

# Entrer dans un conteneur
docker compose exec kdc sh

# Arrêter et supprimer conteneurs + réseau
docker compose down

# Tout supprimer, y compris les images locales
docker compose down --rmi local

# Vérifier la config Compose sans lancer
docker compose config
```
