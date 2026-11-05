
```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant AS as KDC (Serveur d'Auth)
    participant TGS as KDC (Serveur de Tickets)
    participant Service as Serveur de Service

    Note over Client, Service: Phase 1 : Authentification et Obtention du TGT
    
    Client->>AS: Demande de TGT (ID_Client, ID_TGS, Timestamp/Nonce)
    Note right of AS: Le client s'authentifie (via sa clé de longue durée)
    AS-->>Client: TGT (chiffré avec clé_TGS) + Clé_Session_Client_TGS (chiffrée avec clé_Client)

    Note over Client, Service: Phase 2 : Obtention du Ticket de Service
    
    Client->>TGS: Demande Ticket Service (TGT + Authentificateur*)
    Note right of TGS: *Authentificateur = {ID_Client, Timestamp} chiffré avec Clé_Session_Client_TGS
    Note right of TGS: Le TGS vérifie le TGT et le Timestamp (anti-rejeu)
    TGS-->>Client: Ticket_Service (chiffré avec clé_Service) + Clé_Session_Client_Service (chiffrée avec Clé_Session_Client_TGS)

    Note over Client, Service: Phase 3 : Accès au Service Protégé
    
    Client->>Service: Requête + Ticket_Service + Authentificateur**
    Note right of Service: **Authentificateur = {ID_Client, Timestamp} chiffré avec Clé_Session_Client_Service
    Note right of Service: Le serveur déchiffre le ticket, vérifie le timestamp, et autorise l'accès
    Service-->>Client: Accès accordé (Réponse / ACK)
```