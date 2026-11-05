<div align="right">8INF874 - Cryptographie | Automne 2026</div>

---

# Projet 3 - Mini-Kerberos - authentification par tickets

*Utiliser des clés symétriques, des tickets et des clés de session pour authentifier des utilisateurs et des services.*

## Objectif

Construire une version simplifiée d'un protocole de type Kerberos : un utilisateur obtient un ticket lui permettant d'accéder à un service sans transmettre son mot de passe au service.

## Noyau obligatoire

*   Serveur d'authentification / KDC simplifié et clés de longue durée.
*   Émission d'un ticket de service chiffré et d'une clé de session.
*   Vérification du ticket par le service protégé.
*   Durée de validité et mécanisme de fraîcheur (timestamp ou nonce).
*   Démonstration d'un scénario de rejeu ou de vol de ticket.

## Pistes d'extension originale

| | |
| :--- | :--- |
| Cache anti-rejeu basé sur les timestamps ou identifiants de requête. | Authentification mutuelle client-service. |
| Renouvellement des tickets. | Séparation explicite TGT / ticket de service. |
| Plusieurs services et politiques d'accès. | Rotation des clés de longue durée. |
| Comparaison de deux mécanismes anti-rejeu. | Analyse des conséquences d'un KDC compromis. |

## Point d'attention

> **L'implémentation doit rester : l'intérêt est de comprendre le rôle des tickets, des clés de session et de la fraîcheur des messages, sans chercher à reproduire Kerberos dans toute sa complexité.**

## Proposition initiale à soumettre

Décrivez en quelques lignes : le scénario, les primitives cryptographiques, l'architecture prévue, la menace testée et l'extension qui distinguera votre implémentation.