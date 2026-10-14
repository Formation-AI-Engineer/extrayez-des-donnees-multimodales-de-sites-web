# CheckIt.AI — Pipeline ETL de données multimodales pour la détection de fake news

Projet 12 du parcours **AI Engineer** (OpenClassrooms) — *« Extrayez des données multimodales de sites web »*.

Un pipeline **automatisé et reproductible** collecte des publications (articles, posts, fact-checks)
associant **texte + image** depuis plusieurs sources (APIs, flux RSS, datasets), les **nettoie et
normalise**, puis les **charge dans une base PostgreSQL sécurisée**. Le flux ETL est **orchestré par
Apache Airflow** et suivi par un **tableau de bord KPI** (Streamlit). Le dataset produit sert à
entraîner le détecteur de désinformation de CheckIt.AI.

## Architecture

```
 Sources                     Extract                 Transform                    Load
 ───────                     ───────                 ─────────                    ────
 API NewsData.io  ─┐                                                    ┌──► PostgreSQL « checkit »
 Google Fact Check ┼──► checkit/extract ──► data/raw/*.jsonl ──► checkit/transform ──► data/processed/*.parquet
 Flux RSS fact-check┤        (logs, retries,       + data/images/      (nettoyage, validation      │  (rôles etl / reader,
 Datasets (Kaggle/HF)┘        quotas)                                    texte-image, labels)      │   SCRAM, pgcrypto)
                                                                                                   │
              Airflow 3 (DAG : extract_* ──► transform ──► load ──► compute_kpis)                  ▼
                                                                         Tableau de bord KPI Streamlit (lecture seule)
```

Le paquet `checkit/` ne dépend pas d'Airflow : les DAGs appellent ses fonctions via des
`PythonOperator`, et les mêmes fonctions s'exécutent en local avec `uv run`.

## Structure du dépôt

```
.
├── docs/              # Fiches de suivi (contexte, une fiche par étape de mission, mentor, bilan)
├── checkit/           # Paquet Python du pipeline
│   ├── extract/       #   une source = un module (connexion → parsing → sauvegarde brute)
│   ├── transform/     #   lecture → nettoyage / validation → export Parquet
│   ├── load/          #   chargement PostgreSQL (rôle checkit_etl)
│   ├── config.py      #   configuration (variables d'environnement / .env)
│   └── logging_utils.py
├── dags/              # DAG(s) Airflow (livrable 5)
├── dashboard/         # Tableau de bord KPI Streamlit (livrable 6)
├── docker/            # Image Airflow étendue + initialisation sécurisée de l'entrepôt
├── docker-compose.yml # Airflow 3.3 (LocalExecutor) + PostgreSQL métadonnées + PostgreSQL entrepôt
├── scripts/           # Scripts CLI (vérification d'environnement, exécution locale du pipeline)
├── notebooks/         # Exploration des sources (étape 1)
├── tests/             # Tests unitaires
├── data/              # raw/ · images/ · processed/ — non versionnés
├── logs/              # Journaux du pipeline et des tâches Airflow — non versionnés
└── livrables/         # Fichiers nommés pour le dépôt OpenClassrooms
```

## Installation

Prérequis : **Python 3.11–3.12**, [`uv`](https://docs.astral.sh/uv/), **Docker** + Docker Compose (≥ 4 Go de RAM alloués).

```bash
# 1. Configuration locale : copier le modèle puis renseigner les clés d'API et les mots de passe
cp .env.example .env && chmod 600 .env
#    clé Fernet d'Airflow (chiffrement des connexions) :
#    python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"

# 2. Environnement Python local (pipeline, tests, tableau de bord)
uv sync --extra dev --extra dashboard
uv run python scripts/check_env.py

# 3. Airflow + entrepôt PostgreSQL
docker compose up -d --build
#    UI Airflow : http://localhost:8081 (identifiants _AIRFLOW_WWW_USER_* du .env)
```

## Utilisation

```bash
uv run pytest                               # tests
uv run ruff check .                         # lint
docker compose ps                           # état des services
docker compose exec airflow-scheduler airflow dags list
docker compose down                         # arrêt (-v pour effacer les bases)

uv run python -m checkit.extract            # extraction des 3 sources → data/raw/
uv run python -m checkit.transform          # transformation du dernier lot → data/processed/
uv run python -m checkit.transform --run-id 20261007T155606Z   # rejouer un lot donné
uv run python -m checkit.load               # chargement du dernier lot dans l'entrepôt (idempotent)

docker compose exec airflow-scheduler airflow dags unpause checkit_multimodal_etl
docker compose exec airflow-scheduler airflow dags trigger checkit_multimodal_etl   # run manuel
```

### Bases de données

Deux bases PostgreSQL distinctes : l'**entrepôt** du projet (`warehouse-db`, exposé sur
`127.0.0.1:5433` uniquement) et la **base interne d'Airflow** (`airflow-db`, non exposée). Port
PostgreSQL et non page web : s'y connecter avec `psql` ou un client SQL, pas un navigateur.

```bash
# Entrepôt, en lecture seule (rôle du tableau de bord) — tables dans le schéma `checkit`
docker compose exec warehouse-db sh -c 'PGPASSWORD="$WAREHOUSE_READER_PASSWORD" psql -h localhost -U checkit_reader -d checkit'
# Entrepôt, rôle d'écriture du pipeline (à réserver aux vérifications)
docker compose exec warehouse-db sh -c 'PGPASSWORD="$WAREHOUSE_ETL_PASSWORD" psql -h localhost -U checkit_etl -d checkit'
# Base interne d'Airflow (consultation seulement : Airflow la gère)
docker compose exec airflow-db psql -U airflow -d airflow
```

Client graphique (PyCharm *Database*, DBeaver…) : hôte `localhost`, port `5433`, base `checkit`,
utilisateur `checkit_reader`, mot de passe `WAREHOUSE_READER_PASSWORD` du `.env`.

Requêtes utiles dans `psql` :

```sql
\dt                                          -- tables du schéma
\d publications                              -- colonnes, contraintes, index d'une table
\q                                           -- quitter

-- Entrepôt
SELECT lot_id, nb_entrees, nb_rejets, nb_publications, charge_le FROM lots_extraction;
SELECT source_id, count(*) FROM publications GROUP BY 1;
SELECT categorie, count(*) FROM labels GROUP BY 1 ORDER BY 2 DESC;
SELECT statut, valide, count(*) FROM images GROUP BY 1, 2;
SELECT motif, count(*) FROM rejets GROUP BY 1;
SELECT task_id, statut, fin - debut AS duree, nb_sorties FROM metriques_taches ORDER BY debut DESC;

-- Base d'Airflow
SELECT dag_id, run_id, state, start_date FROM dag_run ORDER BY start_date DESC;
SELECT task_id, state, try_number, start_date FROM task_instance ORDER BY start_date DESC LIMIT 10;
```

La colonne `auteur_chiffre` reste illisible sans la clé `WAREHOUSE_ENCRYPTION_KEY` (données
personnelles chiffrées) et le rôle lecture seule n'a pas accès aux tables de transit `stg_*` :
c'est voulu.

*(Les commandes du tableau de bord seront ajoutées à l'étape 5.)*

## Livrables

| # | Livrable | Format | Emplacement |
|---|----------|--------|-------------|
| 1 | Rapport d'exploration des sources | Markdown / PDF | `docs/` → `livrables/` |
| 2 | Scripts d'extraction automatisée | `.py` | `checkit/extract/` |
| 3 | Pipeline de transformation reproductible | `.py` | `checkit/transform/` |
| 4 | Schéma de données finalisé (modèle conceptuel) | Mermaid / PDF | `docs/` |
| 5 | Flux ETL Airflow (+ preuves d'exécution) | `.py` | `dags/` |
| 6 | Tableau de bord KPI de l'ETL | `.py` | `dashboard/` |
| 7 | Plan de monitoring | Markdown / PDF | `docs/` |

Suivi détaillé : [`docs/fiche_taches_projet12.md`](docs/fiche_taches_projet12.md).
