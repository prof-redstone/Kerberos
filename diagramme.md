| Name | Role | Associated key |
| :--- | :--- | :--- |
| **Client** | User who wants to access the service. | client key (derived from the password) |
| **KDC** (Key Distribution Center) | Trusted server; contains the AS and the TGS. | Stores all keys |
| **AS** (Authentication Server) | First door of the KDC: verifies identity and issues the TGT. | client key, Ticket Granting Server key |
| **TGS** (Ticket Granting Server) | Second door of the KDC: verifies the TGT and issues the service ticket. | Ticket Granting Server key, service key |
| **Service** | Protected service the client wants to access. | service key |
| **TGT** (Ticket Granting Ticket) | Ticket proving to the TGS that the client has already authenticated. | encrypted with the Ticket Granting Server key |

```mermaid
sequenceDiagram
    autonumber
    actor Client
    box Key Distribution Center — trusted server
        participant AuthenticationServer as Authentication Server
        participant TicketGrantingServer as Ticket Granting Server
    end
    participant Service

    Note over Client,Service: Pre-shared keys (no network exchange):<br/>client key = H(password), known by the client and the Key Distribution Center<br/>service key, known by the service and the Key Distribution Center

    rect
    Note over Client,Service: PHASE 1 — Authentication: the client proves its identity and obtains a Ticket Granting Ticket
    Client->>AuthenticationServer: client identifier, Ticket Granting Server identifier, timestamp 1 (in clear)
    Note right of AuthenticationServer: Checks that the client exists.<br/>Generates the session key client–Ticket Granting Server.<br/>Builds the Ticket Granting Ticket.
    AuthenticationServer-->>Client: Ticket Granting Ticket + {session key client–Ticket Granting Server} encrypted with the client key
    Note left of Client: Ticket Granting Ticket = {session key client–Ticket Granting Server,<br/>client identifier, Ticket Granting Server identifier,<br/>timestamp 2, lifetime} encrypted with the Ticket Granting Server key<br/>The client decrypts the rest with its password → obtains the session key.<br/>It CANNOT read the ticket: it is encrypted for the Ticket Granting Server.
    end

    rect
    Note over Client,Service: PHASE 2 — Authorization: the client requests a service ticket
    Client->>TicketGrantingServer: Ticket Granting Ticket, Authenticator, service identifier, timestamp 3
    Note right of TicketGrantingServer: Authenticator = {client identifier, timestamp 3, nonce}<br/>encrypted with the session key client–Ticket Granting Server.<br/>Decrypts the Ticket Granting Ticket with the Ticket Granting Server key.<br/>Checks the Authenticator and timestamp 3, then the replay cache (anti-replay).
    TicketGrantingServer-->>Client: service ticket + {session key client–service}<br/>encrypted with the session key client–Ticket Granting Server
    Note left of Client: service ticket = {session key client–service,<br/>client identifier, service identifier,<br/>timestamp 4, lifetime} encrypted with the service key<br/>The client decrypts the rest → obtains the session key client–service.<br/>It CANNOT read the ticket: it is encrypted for the service.
    end

    rect
    Note over Client,Service: PHASE 3 — Service access: the client presents its ticket
    Client->>Service: service ticket, Authenticator, timestamp 5
    Note right of Service: Authenticator = {client identifier, timestamp 5, nonce}<br/>encrypted with the session key client–service.<br/>Decrypts the service ticket with the service key.<br/>Checks the Authenticator and timestamp 5, then the replay cache (anti-replay).
    Service-->>Client: {timestamp 5 + 1} encrypted with the session key client–service<br/>(optional: mutual authentication)
    Note left of Client: The service proves it knows the session key.<br/>The client checks timestamp 5 + 1.
    end
```

| Term | Meaning |
| :--- | :--- |
| `{ … }` | Contents of a message (the fields inside). |
| client key | **Long-term** key of the client (derived from its password). |
| service key | **Long-term** key of the service. |
| Ticket Granting Server key | **Long-term** key internal to the Key Distribution Center, used to encrypt the Ticket Granting Ticket. |
| session key client–Ticket Granting Server | **Temporary** key between the client and the Ticket Granting Server. |
| session key client–service | **Temporary** key between the client and the service. |
| client / service / Ticket Granting Server identifier | Identifies each entity. |
| timestamps 1 … 5 | Send time: checked against the clock skew and used to detect **replay**. |
| nonce | Random value unique to each Authenticator: two identical requests are rejected by the replay cache. |
| Ticket Granting Ticket | Ticket proving to the Ticket Granting Server that the client has already authenticated. |
| service ticket | Ticket granting access to the service. |
| Authenticator | Proof of identity: `{client identifier, timestamp, nonce}` encrypted with the session key. |
