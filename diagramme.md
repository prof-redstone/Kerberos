| Symbol | Name | Role | Associated key |
| :--- | :--- | :--- | :--- |
| **Client** | Client | User who wants to access the service. | $\color{red}{K_{alice}}$ (derived from the password) |
| **KDC** | Key Distribution Center | Trusted server; contains the AS and the TGS. | Stores all keys |
| **AS** | Authentication Server | First door of the KDC: verifies identity and issues the TGT. | $\color{red}{K_{alice}}$, $\color{red}{K_{tgs}}$ |
| **TGS** | Ticket Granting Server | Second door of the KDC: verifies the TGT and issues the service ticket. | $\color{red}{K_{tgs}}$, $\color{red}{K_{files}}$ |
| **Service** | Service | Protected service the client wants to access. | $\color{red}{K_{files}}$ |
| **TGT** | Ticket Granting Ticket | Ticket proving to the TGS that the client has already authenticated. | encrypted with $\color{red}{K_{tgs}}$ |
| **ST** | Service Ticket | Ticket granting access to the service. | encrypted with $\color{red}{K_{files}}$ |

**Notation (to avoid similar names):**

| Symbol / Term | Meaning |
| :--- | :--- |
| `{ … }` | Contents of a message (the fields inside). |
| $\color{red}{K_{alice}}$ | **Long-term** client key = PBKDF2(password, `"MINI.TESTalice"`). |
| $\color{red}{K_{tgs}}$ | **Long-term** Ticket Granting Server key (internal to the KDC), used to encrypt the TGT. |
| $\color{red}{K_{files}}$ | **Long-term** service key. |
| $\color{blue}{K_{c \to tgs}}$ | **Temporary** session key client–Ticket Granting Server. |
| $\color{blue}{K_{c \to s}}$ | **Temporary** session key client–service. |
| $\color{green}{\text{TGT}}$ | Ticket Granting Ticket: proves to the TGS that the client has already authenticated. Readable by the TGS, opaque to the client. |
| $\color{green}{\text{ST}}$ | Service Ticket: grants access to the service. Readable by the service, opaque to the client. |
| client / service / TGS id | Identifies each entity. |
| $\color{orange}{t}$ | Send time (`timestamp` / `issued_at`): checked against the clock skew (300 s) and used to detect **replay**. |
| $\color{orange}{\text{nonce}}$ | Random value unique to each Authenticator: two identical requests are rejected by the replay cache. |
| Authenticator | Proof of identity: `{client id, timestamp, nonce}` encrypted with the session key. |

**Colour code:** $\color{red}{\text{red}}$ = long-term keys, $\color{blue}{\text{blue}}$ = session keys, $\color{green}{\text{green}}$ = tokens encrypted with AES-GCM via the `encrypt()` / `decrypt()` functions from `crypto.py` (tickets, session keys, proofs), $\color{orange}{\text{orange}}$ = freshness values.

**Correspondance avec le code :** $K_{alice}$ = `K_alice`, $K_{tgs}$ = `K_tgs`, $K_{files}$ = `K_files`, $K_{c \to tgs}$ = `K_c_tgs`, $K_{c \to s}$ = `K_c_s`, $t$ = `timestamp` / `issued_at`, et `encrypt()` / `decrypt()` = AES-GCM (`crypto.py`).

![Kerberos sequence diagram with colour-coded keys and tickets](diagramme.svg)

**Source SVG :** `diagramme.svg` (le rendu ci-dessus est généré depuis ce fichier).
