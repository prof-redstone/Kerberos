KDC (Key Distribution Center) : Le Centre de Distribution de Clés. C'est le "chef de gare" ou le serveur de confiance absolu. Dans votre projet, c'est le serveur qui possède toutes les clés secrètes (celle du client, celle du service) et qui génère les tickets.

AS (Authentication Server) : Le Serveur d'Authentification. C'est la première porte du KDC. Son rôle est de vérifier qui vous êtes (votre mot de passe) et de vous donner votre premier ticket (le TGT).

TGS (Ticket Granting Server) : Le Serveur de Distribution de Tickets. C'est la deuxième porte du KDC. Une fois que vous avez prouvé qui vous êtes (grâce au TGT), c'est lui qui vous délivre les tickets pour les services spécifiques (ex: un ticket pour le serveur de fichiers).

TGT (Ticket Granting Ticket) : Le Ticket d'Octroi de Tickets. C'est votre "sésame" principal. Il prouve au TGS que vous vous êtes déjà authentifié auprès de l'AS. Vous n'avez pas à retaper votre mot de passe quand vous voulez accéder à un nouveau service.

Clé de longue durée : C'est la clé secrète "racine". Elle est calculée à partir de votre mot de passe et est stockée de façon sécurisée sur votre machine et sur le KDC. Elle ne change presque jamais.

PBKDF2 (Password-Based Key Derivation Function 2) : Fonction de dérivation de clé à partir d'un mot de passe. Dans le projet, `derive_key()` utilise PBKDF2-HMAC-SHA256 avec 200 000 itérations et un sel `REALM + principal` pour produire une clé de longue durée de 32 octets (par exemple `K_alice`). Le coût élevé ralentit les attaques par dictionnaire sur les mots de passe.

Clé de session : C'est une clé temporaire, générée à la volée pour une seule conversation (par exemple, juste pour la conversation entre vous et le TGS). Elle a une durée de vie très courte.

Timestamp / Nonce : Ce sont les mécanismes de fraîcheur. Le Timestamp est l'heure exacte à laquelle le message a été envoyé. Le Nonce est un nombre aléatoire généré une seule fois. Ils servent à prouver que le message n'est pas un vieux message volé et réutilisé par un pirate (attaque par rejeu).

Authentificateur : C'est la preuve de votre identité dans les phases 2 et 3. C'est un petit bloc de données contenant votre ID et un Timestamp, chiffré avec votre clé de session.

ACK (Acknowledgement) : Un simple accusé de réception. Le serveur dit "Bien reçu, accès autorisé".