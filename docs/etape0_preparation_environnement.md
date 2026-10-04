# Étape 0 — Préparation de l'environnement

Non demandée explicitement par l'énoncé, mais prérequis de l'étape 4 : « avoir un environnement
Airflow fonctionnel (avoir terminé un des guides d'installation) ».

## Environnement Python local (uv)
- Python **3.12** (`.python-version`) = version de l'image Airflow → même comportement local / conteneur.
- `pyproject.toml` : dépendances alignées sur les **contraintes officielles d'Airflow 3.3.2**
  (pandas 3, SQLAlchemy 2.0, psycopg 3, pyarrow, pydantic 2…). Extras : `dashboard` (Streamlit,
  Plotly), `dev` (pytest, ruff, Jupyter).
- Airflow **n'est pas installé localement** (lourd, contraintes strictes) : il tourne dans Docker. Le
  paquet `checkit` est testable sans Airflow.

```bash
uv sync --extra dev --extra dashboard
uv run python scripts/check_env.py     # imports, config, dossiers, connexion à l'entrepôt (2 rôles)
uv run pytest && uv run ruff check .
```

## Airflow + bases de données (Docker Compose)
`docker-compose.yml`, adapté du compose officiel d'Airflow 3.3.2 :

| Service | Rôle |
|---------|------|
| `airflow-db` | PostgreSQL 16 — métadonnées d'Airflow (interne, non exposé) |
| `warehouse-db` | PostgreSQL 16 — **entrepôt des publications** (exposé sur `127.0.0.1:5433` uniquement) |
| `airflow-init` | migration de la base Airflow + création du compte admin de l'UI |
| `airflow-apiserver` | API + UI (`http://localhost:8081` — le 8080 est déjà pris sur la machine) |
| `airflow-scheduler` | planification et exécution des tâches (**LocalExecutor**) |
| `airflow-dag-processor` | analyse des fichiers de `dags/` (composant séparé depuis Airflow 3) |

Écarts vs compose officiel : **LocalExecutor** au lieu de Celery (pas de Redis / worker / flower →
économie de RAM sur une machine de 8 Go), pas d'exemples chargés, ports liés à `127.0.0.1`, image
étendue (`docker/Dockerfile`) avec les dépendances de `checkit` installées **sous contraintes Airflow**.

Montages : `dags/` → `/opt/airflow/dags`, `checkit/` → `/opt/airflow/project/checkit` (lecture seule,
sur le `PYTHONPATH`), `data/` et `logs/` partagés avec l'hôte.

## Sécurité de l'entrepôt (anticipe le point de vigilance de l'étape 4)
`docker/warehouse-init/01_roles.sh` (exécuté à la création du volume) :
- authentification **SCRAM-SHA-256** (hôte et local) ;
- rôle **`checkit_etl`** : propriétaire du schéma `checkit` (écriture, pipeline) ;
- rôle **`checkit_reader`** : `SELECT` uniquement (tableau de bord) ;
- `REVOKE ALL ON DATABASE … FROM PUBLIC`, pas de `CREATE` dans `public` ;
- extension **`pgcrypto`** disponible (pseudonymisation / chiffrement de champs sensibles, ex. auteurs).

Secrets : `.env` (non versionné, `chmod 600`), généré avec des mots de passe aléatoires ; modèle
documenté dans `.env.example`. Clé **Fernet** d'Airflow renseignée (chiffre les Connections/Variables).

## Vérification réalisée (02/10/2026)
- `uv sync` OK, `pytest` 3/3, `ruff` OK, `check_env.py` : imports OK, connexion OK avec les 2 rôles.
- `docker compose up -d --build` : 5 services *healthy*.
- DAG **`checkit_smoke_test`** (`airflow dags test`) : **succès** — `check_package` (import de
  `checkit` dans le conteneur) puis `check_warehouse_etl` (CREATE autorisé) et
  `check_warehouse_reader` (CREATE refusé) en parallèle.

## Commandes utiles
```bash
docker compose up -d --build          # démarrage (1ʳᵉ fois : build de l'image)
docker compose ps                      # état / healthchecks
docker compose logs -f airflow-scheduler
docker compose exec airflow-scheduler airflow dags list
docker compose exec airflow-scheduler airflow dags test checkit_smoke_test
docker compose down                    # arrêt ; `down -v` efface les bases (réinitialise les rôles)
```

## Points d'attention
- WSL2 : disque lent → démarrage de plusieurs minutes (checkpoints PostgreSQL longs) ; healthcheck du
  `dag-processor` porté à 30 s de timeout.
- Le script d'init de l'entrepôt ne s'exécute **qu'à la création du volume** : après modification des
  mots de passe dans `.env`, faire `docker compose down -v` (perte des données de l'entrepôt).
