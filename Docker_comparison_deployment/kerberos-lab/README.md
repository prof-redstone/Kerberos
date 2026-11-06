# MIT Kerberos V5 + Docker Compose + GSSAPI

Un laboratoire isole sur un reseau Docker interne : KDC MIT, client Kerberos et serveur Python GSSAPI.
Ce serveur **n'est pas un serveur HTTP** : il utilise un protocole TCP a trames, malgre le nom conventionnel du principal de service `HTTP/app.lab.test`.

## Prerequis

Docker Engine + plugin Docker Compose. Se placer dans un systeme de fichiers Linux (pas `/mnt/c` sous WSL2).
S'assurer que l'heure de la VM et de l'hote est synchronisee.

## Procedure de lancement (premiere installation)

```bash
mkdir -p secrets/keytabs
chmod 755 secrets/keytabs
docker compose build

# Initialise la DB Kerberos : la commande demande le mot de passe maitre
# Ne pas utiliser de mot de passe d'exemple dans un vrai environnement.
docker compose run --rm kdc kdb5_util create -s

docker compose up -d kdc
docker compose logs --tail=30 kdc

# ACL d'administration distante (fichier config/kadm5.acl)
docker compose exec kdc kadmin.local -q 'addprinc admin/admin'

# Politique de mots de passe + verrouillage temporaire
docker compose exec kdc kadmin.local -q 'addpol -minlength 12 -minclasses 3 -maxfailure 5 -failurecountinterval "10 minutes" -lockoutduration "10 minutes" utilisateurs'

# Deux utilisateurs; saisir un mot de passe distinct quand demande
docker compose exec kdc kadmin.local -q 'addprinc +requires_preauth -policy utilisateurs alice'
docker compose exec kdc kadmin.local -q 'addprinc +requires_preauth -policy utilisateurs bob'

# Cle de service aleatoire ; export dans un fichier keytab
docker compose exec kdc kadmin.local -q 'addprinc -randkey HTTP/app.lab.test'
docker compose exec kdc kadmin.local -q 'ktadd -k /exports/http.keytab HTTP/app.lab.test'

# Protege la cle exportee ; le processus app tourne en UID 10001
docker compose exec kdc chown 10001:10001 /exports/http.keytab
docker compose exec kdc chmod 0400 /exports/http.keytab

docker compose up -d app client

docker compose ps
```

## Test positif : Alice

```bash
docker compose exec client kinit alice@LAB.TEST
# Entrer le mot de passe d'Alice
docker compose exec client klist
docker compose exec client python3 client.py
# Resultat attendu : statut=AUTORISE / utilisateur=alice@LAB.TEST

docker compose exec client klist
# Affiche aussi le ticket de service HTTP/app.lab.test@LAB.TEST.
```

## Test negatif : Bob, identite reconnue mais acces refuse

```bash
docker compose exec client kdestroy
docker compose exec client kinit bob@LAB.TEST
docker compose exec client python3 client.py
# Resultat attendu : statut=REFUSE et code de sortie 2.
```

## Administration MIT Kerberos

```bash
docker compose exec kdc kadmin.local -q 'listprincs'
docker compose exec kdc kadmin.local -q 'getprinc alice'
docker compose exec kdc kadmin.local -q 'getpol utilisateurs'
docker compose exec kdc kadmin.local -q 'getprinc HTTP/app.lab.test'
docker compose exec kdc klist -k -e /exports/http.keytab
# Test du serveur kadmind + de ses ACL : demande le mot de passe admin.
docker compose exec client kadmin -p admin/admin -q 'listprincs'
# Logs applicatifs
 docker compose logs --tail=50 app
```

## Redemarrages et sauvegarde

```bash
docker compose down              # ne supprime PAS la base persistee
docker compose up -d             # relance les trois conteneurs
docker compose down -v           # DANGER : supprime la base Kerberos !
```

Sauvegarder le volume `kdc-db` et le keytab de service dans un stockage chiffre. Ne jamais
commiter les keytabs, la base KDC ou les caches Kerberos.

## Notes de securite

- Le keytab n'est accessible qu'au conteneur `app` en lecture seule et au KDC pour le provisionnement.
- Les principals admin et les ACL kadmind ne sont pas les memes que les ACL applicatives.
- Aucun port n'est publie a l'hote. Le reseau `internal: true` bloque une route sortante via ce reseau.
- Ce projet est une maquette d'enseignement, pas un KDC hautement disponible ni durci pour la production.
- Pour la production, separer le stockage de keytabs du conteneur KDC, restreindre encore les permissions, sauvegarder et superviser le KDC, et utiliser une interface applicative standardisee (HTTP/SPNEGO ou autre) au besoin.
- Si vous regenerez une keytab (`ktadd`), les tickets emis pour l'ancien kvno peuvent devenir invalides. Redemarrer `app` pour recharger ses credentials.

Documentation :
- https://web.mit.edu/kerberos/krb5-latest/doc/admin/install_kdc.html
- https://pythongssapi.github.io/python-gssapi/stable/basic-tutorial.html
- https://docs.docker.com/compose/how-tos/networking/
