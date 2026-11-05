
```mermaid
sequenceDiagram
    autonumber
    actor Client as 💻 Client
    participant AS as 🔐 KDC : AS<br/>(Serveur d'Authentification)
    participant TGS as 🎫 KDC : TGS<br/>(Serveur de Tickets)
    participant Service as 🖥️ Service<br/>(Serveur protégé)

    Note over Client, Service: Phase 1 : Authentification (Le client prouve son identité)
    
    Client->>AS: Demande de TGT (Identifiant client + Timestamp/Nonce)
    Note right of AS: L'AS vérifie l'identité du client et génère une Clé de Session temporaire.
    AS-->>Client: TGT (chiffré avec la clé du TGS) + Clé de Session (chiffrée avec la clé du Client)
    Note left of Client: Le Client déchiffre la clé de session avec son mot de passe. Il garde le TGT de côté.

    Note over Client, Service: Phase 2 : Obtention du Ticket de Service (Le client demande l'accès à un service)
    
    Client->>TGS: TGT + Authentificateur (ID Client + Timestamp, chiffré avec la Clé de Session)
    Note right of TGS: Le TGS vérifie le TGT, déchiffre l'Authentificateur et vérifie le Timestamp (anti-rejeu).
    TGS-->>Client: Ticket de Service (chiffré avec la clé du Service) + Nouvelle Clé de Session (Client-Service)
    Note left of Client: Le Client a maintenant un ticket pour parler au Service. Il n'a pas retapé son mot de passe.

    Note over Client, Service: Phase 3 : Accès au Service Protégé (Le client présente son ticket au serveur)
    
    Client->>Service: Ticket de Service + Authentificateur (ID Client + Timestamp, chiffré avec la nouvelle Clé de Session)
    Note right of Service: Le Service déchiffre le Ticket avec sa clé, vérifie l'Authentificateur et le Timestamp. 
    Service-->>Client: ACK (Accusé de réception) + Données (Accès autorisé)
```