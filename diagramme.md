| Symbol | Name | Role | Associated key |
| :--- | :--- | :--- | :--- |
| **Client** | Client | User who wants to access the service. | $\color{red}{K_c}$ (derived from the password) |
| **KDC** | Key Distribution Center | Trusted server; contains the AS and the TGS. | Stores all keys |
| **AS** | Authentication Server | First door of the KDC: verifies identity and issues the TGT. | $\color{red}{K_c}$, $\color{red}{K_{tgs}}$ |
| **TGS** | Ticket Granting Server | Second door of the KDC: verifies the TGT and issues the service ticket. | $\color{red}{K_{tgs}}$, $\color{red}{K_s}$ |
| **Service** | Service | Protected service the client wants to access. | $\color{red}{K_s}$ |
| **TGT** | Ticket Granting Ticket | Ticket proving to the TGS that the client has already authenticated. | encrypted with $\color{red}{K_{tgs}}$ |
| **ST** | Service Ticket | Ticket granting access to the service. | encrypted with $\color{red}{K_s}$ |

**Notation (to avoid similar names):**

| Symbol / Term | Meaning |
| :--- | :--- |
| `{ … }` | Contents of a message (the fields inside). |
| $\color{red}{K_c}$ | **Long-term** client key = H(password). |
| $\color{red}{K_{tgs}}$ | **Long-term** Ticket Granting Server key (internal to the KDC), used to encrypt the TGT. |
| $\color{red}{K_s}$ | **Long-term** service key. |
| $\color{blue}{K_{c \to tgs}}$ | **Temporary** session key client–Ticket Granting Server. |
| $\color{blue}{K_{c \to s}}$ | **Temporary** session key client–service. |
| $\color{green}{\text{TGT}}$ | Ticket Granting Ticket: proves to the TGS that the client has already authenticated. Readable by the TGS, opaque to the client. |
| $\color{green}{\text{ST}}$ | Service Ticket: grants access to the service. Readable by the service, opaque to the client. |
| client / service / TGS id | Identifies each entity. |
| $\color{orange}{t_1 \dots t_5}$ | Send time: checked against the clock skew and used to detect **replay**. |
| $\color{orange}{\text{nonce}}$ | Random value unique to each Authenticator: two identical requests are rejected by the replay cache. |
| Authenticator | Proof of identity: `{client id, timestamp, nonce}` encrypted with the session key. |

**Colour code:** $\color{red}{\text{red}}$ = long-term keys, $\color{blue}{\text{blue}}$ = session keys, $\color{green}{\text{green}}$ = tickets, $\color{orange}{\text{orange}}$ = freshness values.

![Kerberos sequence diagram with colour-coded keys and tickets](diagramme.svg)

