# Secret Santa 2026 🎁

Application Streamlit en français : un organisateur, une édition et un tirage définitif. Base PostgreSQL compatible Neon ou Supabase ; SQLite uniquement pour les essais locaux.

## Fonctionnement

- Administration `/?page=admin`, protégée par mot de passe haché ; session d’une heure et limitation globale à 10 échecs par minute, persistée en base.
- Ajout et suppression des participants avant le tirage. Les noms doivent être distincts, sans distinction de casse.
- Liens personnels disponibles dès l’inscription ; les participants remplissent leurs souhaits avant ou après le tirage.
- Tirage aléatoire uniforme parmi les permutations sans auto-attribution, à partir de 3 participants. Chacun offre et reçoit exactement un cadeau.
- Tirage et inscriptions verrouillés en transaction pour éviter un double tirage ou une modification concurrente de la liste.
- Chaque participant voit sa liste, son destinataire et les souhaits de celui-ci. Il ne voit pas qui lui offre un cadeau ni les autres attributions.
- Remplacement d’un lien perdu ou compromis par l’admin : l’ancien accès est révoqué, sans changer le tirage ni la liste.

Les liens sont des clés d’accès sans mot de passe. Les transmettre individuellement et les conserver privés. L’organisateur peut les ouvrir et donc consulter les espaces personnels ; cette version ne prétend pas cacher les résultats à l’organisateur ou au propriétaire de la base. Ils ne sont jamais envoyés automatiquement par e-mail.

## Installation locale (Python 3.12)

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
python generate_secrets.py
```

Copier les deux valeurs générées dans `.streamlit/secrets.toml`. Le mot de passe est saisi de manière masquée, n’est pas stocké et doit comporter au moins 16 caractères. Pour tester sans base distante, configurer :

```toml
DATABASE_URL = "sqlite:///secret_santa.db"
APP_BASE_URL = "http://localhost:8501/"
# Conserver ADMIN_PASSWORD_HASH et TOKEN_SECRET générés ci-dessus.
```

Puis lancer :

```sh
streamlit run app.py
```

Ouvrir `http://localhost:8501/?page=admin`, ajouter au moins trois personnes et transmettre leurs liens. Les variables d’environnement du même nom sont aussi acceptées et ont priorité sur les secrets.

## Base Neon

1. Créer un projet dans la [console Neon](https://console.neon.tech), de préférence dans une région européenne.
2. Dans **Connect**, copier l’URL PostgreSQL avec **Connection pooling** activé. Conserver les paramètres TLS fournis (`sslmode=require` notamment).
3. Utiliser cette chaîne comme `DATABASE_URL` dans les secrets. Ne pas publier cette URL dans le dépôt ni dans un message.

L’application utilise psycopg 3 et SQLAlchemy, côté serveur uniquement. Les tables sont créées automatiquement au premier lancement dans une base vide. L’utilisateur SQL doit pouvoir créer et modifier ces tables. Aucune migration de schéma existant n’est appliquée automatiquement ; les évolutions futures nécessiteront des migrations versionnées. Le nom des tables est `edition`, `participants`, `assignments` : utiliser une base dédiée. Pour travailler sur un projet Neon déjà en production, tester les évolutions sur une branche de développement.

Alternative Supabase : utiliser l’URL PostgreSQL du **Session pooler**, conserver TLS et ne pas exposer ces tables via une API publique. L’application ne nécessite ni clé `anon` ni clé `service_role`. L’accès SQL reste exclusivement côté serveur.

## Déploiement Streamlit Community Cloud

1. Publier les fichiers de ce projet dans un dépôt GitHub. `.streamlit/secrets.toml`, les fichiers `.env` et les bases locales sont exclus par `.gitignore`.
2. Ouvrir [Streamlit Community Cloud](https://share.streamlit.io), créer une application et sélectionner le dépôt, la branche et **`app.py`**.
3. Dans **Advanced settings**, choisir **Python 3.12** et copier les quatre secrets :

```toml
DATABASE_URL = "postgresql://USER:PASSWORD@HOST-pooler/DB?sslmode=require"
ADMIN_PASSWORD_HASH = "valeur générée par generate_secrets.py"
TOKEN_SECRET = "valeur générée par generate_secrets.py"
APP_BASE_URL = "https://nom-de-ton-appli.streamlit.app/"
```

4. Déployer puis ouvrir `https://nom-de-ton-appli.streamlit.app/?page=admin`.
5. Vérifier que `APP_BASE_URL` correspond exactement au domaine définitif avant de transmettre les liens.

Utiliser PostgreSQL sur Cloud : le disque local ne constitue pas un stockage persistant. Garder `TOKEN_SECRET` stable : sa modification invalide **tous** les liens existants. Modifier le hachage admin nécessite un redémarrage de l’application pour fermer les sessions existantes. Ne pas activer une restriction d’accès Cloud empêchant les invités d’ouvrir l’application : les accès sont gérés dans l’application elle-même.

Ce dépôt est prêt à configurer ; aucun projet Neon ni déploiement Cloud n’est créé automatiquement.

## Vérifications

```sh
pip install -r requirements-dev.txt
pytest -q
```

Les tests couvrent le tirage, la persistance, les accès signés, la révocation, le verrouillage des inscriptions et les parcours Streamlit. Pour exécuter aussi les tests transactionnels sur une base PostgreSQL **de test dédiée et vide** :

```sh
TEST_DATABASE_URL='postgresql://…' pytest -q
```

Ces tests PostgreSQL suppriment et recréent les trois tables de l’application : ne jamais fournir une base utilisée par des participants.

## Périmètre de cette première version

Pas encore de couples à exclure, de multi-édition, d’envoi automatique d’invitations ni de nouveau tirage après validation. L’admin n’affiche pas de tableau global des attributions. La liste de souhaits est un texte libre de 5 000 caractères maximum, affiché sans HTML.

Documentation : [déployer sur Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), [secrets Streamlit](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management), [pool de connexions Neon](https://neon.com/docs/connect/connection-pooling).
# secret_santa_2026
