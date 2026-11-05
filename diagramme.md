


| Nom | Rôle | Clé associée |
| :--- | :--- | :--- |
| **Client** | Utilisateur qui veut accéder au service. | `K_C` (dérivée du mot de passe) |
| **KDC** (Key Distribution Center) | Serveur de confiance ; contient l'AS et le TGS. | Stocke toutes les clés |
| **AS** (Authentication Server) | 1re porte du KDC : vérifie l'identité et délivre le TGT. | `K_C`, `K_TGS` |
| **TGS** (Ticket Granting Server) | 2e porte du KDC : vérifie le TGT et délivre le ticket de service. | `K_TGS`, `K_S` |
| **Service** | Service protégé auquel le client veut accéder. | `K_S` |
| **TGT** (Ticket Granting Ticket) | Ticket qui prouve au TGS que le client s'est déjà authentifié. | Chiffré avec `K_TGS` |




```mermaid
sequenceDiagram
    autonumber
    actor C as Client
    box  KDC — serveur de confiance
        participant AS as AS<br/>Authentication Server
        participant TGS as TGS<br/>Ticket Granting Server
    end
    participant S as Service<br/>(serveur protégé)

    Note over C,S: Clés pré-partagées (aucun échange réseau) :<br/>K_C = H(mot de passe du client), connue du client et du KDC<br/>K_S, connue du service et du KDC

    rect 
    Note over C,S: PHASE 1 — Authentification : le client prouve son identité et obtient un TGT
    C->>AS: ID_C, ID_TGS, TS1   (en clair)
    Note right of AS: Vérifie que le client existe.<br/>Génère la clé de session K_C-TGS.<br/>Construit le TGT.
    AS-->>C: TGT + E(K_C, K_C-TGS)
    Note left of C: TGT = E(K_TGS, {K_C-TGS, ID_C, ID_TGS, TS2, durée})<br/>Le client déchiffre E(K_C, …) avec son mot de passe → obtient K_C-TGS.<br/>Il NE PEUT PAS lire le TGT : il est chiffré pour le TGS.
    end

    rect 
    Note over C,S: PHASE 2 — Autorisation : le client demande un ticket pour le service
    C->>TGS: TGT, Authenticator_C, ID_S, TS3
    Note right of TGS: Authenticator_C = E(K_C-TGS, {ID_C, TS3})<br/>Déchiffre le TGT avec K_TGS → récupère K_C-TGS.<br/>Vérifie l'authenticator et TS3 (anti-rejeu).
    TGS-->>C: Ticket_S + E(K_C-TGS, K_C-S)
    Note left of C: Ticket_S = E(K_S, {K_C-S, ID_C, ID_S, TS4, durée})<br/>Le client déchiffre E(K_C-TGS, …) → obtient K_C-S.<br/>Il NE PEUT PAS lire Ticket_S : il est chiffré pour le service.
    end

    rect 
    Note over C,S: PHASE 3 — Accès au service : le client présente son ticket
    C->>S: Ticket_S, Authenticator_C2, TS5
    Note right of S: Authenticator_C2 = E(K_C-S, {ID_C, TS5})<br/>Déchiffre Ticket_S avec K_S → récupère K_C-S.<br/>Vérifie l'authenticator et TS5 (anti-rejeu).
    S-->>C: E(K_C-S, TS5 + 1)   (optionnel : authentification mutuelle)
    Note left of C: Le service prouve qu'il connaît K_C-S.<br/>Le client vérifie TS5 + 1.
    end
```


| Notation | Signification |
| :--- | :--- |
| `E(K, M)` | Message `M` **chiffré** avec la clé `K`. |
| `{ … }` | Contenu d'un message (les champs à l'intérieur). |
| `K_C` | Clé de **longue durée** du client (dérivée de son mot de passe). |
| `K_S` | Clé de **longue durée** du service. |
| `K_TGS` | Clé de **longue durée** interne au KDC, qui chiffre le TGT. |
| `K_C-TGS` | Clé de **session** temporaire entre le client et le TGS. |
| `K_C-S` | Clé de **session** temporaire entre le client et le service. |
| `ID_C` / `ID_S` / `ID_TGS` | Identifiant du client / du service / du TGS. |
| `TS1 … TS5` | Timestamp (horodatage) : sert à détecter un **rejeu**. |
| `TGT` | Ticket Granting Ticket (chiffré avec `K_TGS`, illisible par le client). |
| `Ticket_S` | Ticket de service (chiffré avec `K_S`, illisible par le client). |
| `Authenticator` | Preuve d'identité : `{ID_C, TS}` chiffré avec la clé de session. |

