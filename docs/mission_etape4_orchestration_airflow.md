# Mission — Étape 4 : Orchestrez le pipeline avec Airflow

## Énoncé
Créer un **flux ETL avec Apache Airflow** qui automatise **extraction, transformation et chargement**
des données multimodales dans une **base adaptée (SQL / NoSQL)**. Le DAG inclut des **tâches distinctes
pour chaque étape** et est **exécutable en local**.

- **Prérequis** : scripts d'extraction et de transformation finalisés (étapes 2–3) ; environnement Airflow fonctionnel ✅ (étape 0).
- **Livrable L5** : **DAG exécutable** (.py) simulant un flux ETL, avec **preuves d'exécution** (logs, captures d'écran de l'UI Airflow).
- **Recommandation** : reprendre les fonctions de l'étape 3 et les inclure dans le DAG.
- **Vigilance** : importer les bons opérateurs ; éviter les tâches trop longues / non modulaires ;
  **`PythonOperator` les plus simples possible** ; **choix du type de base pertinent ?** ; base
  **sécurisée** : **authentification**, **accès limité aux rôles autorisés**, **chiffrement des données sensibles**.
- **Ressources** : doc du paquet Python Airflow, Quickstart Docker, tuto DAG `PythonOperator`, *Building an ETL Pipeline with Airflow*.

## DAG prévu : `checkit_multimodal_etl`
```
prepare_lot ──► extract_factcheck ────┐
            ├─► extract_newsdata ─────┼──► transform ──► load_staging ──► merge_publications
            └─► extract_globalvoices ─┘
```
- Imports Airflow 3 : `from airflow.sdk import DAG` ; `from airflow.providers.standard.operators.python import PythonOperator`.
- Chaque tâche = **un appel** à une fonction de `checkit` ; passage de **chemins** via XCom.
- `schedule` quotidien (ou toutes les 6 h selon quotas), `catchup=False`, `max_active_runs=1`,
  `retries=2` + `retry_delay`, `execution_timeout` par tâche.
- Les extractions sont **indépendantes** : l'échec d'une source ne doit pas bloquer les autres
  (`trigger_rule="all_done"` sur `transform` + contrôle du nombre minimal de sources réussies).

## Choix de la base : PostgreSQL (à argumenter)
- Données **structurées et stables** après transformation (schéma commun) ; **relations** naturelles
  (publication ↔ images ↔ verdict ↔ source ↔ run) ; **contraintes d'intégrité** (unicité de l'URL, clés étrangères).
- Chargement **idempotent** par upsert (`INSERT … ON CONFLICT`, comme le tutoriel Airflow).
- `JSONB` pour conserver la charge brute variable d'une source → flexibilité « NoSQL » si besoin.
- Images : **pas de binaires en base** → fichiers sur disque (ou stockage objet type S3/MinIO en
  production), référencés par chemin + sha256.
- Alternative NoSQL (MongoDB) : pertinente si les schémas des sources divergeaient fortement ; ici le
  besoin d'**analyse** (KPI, jointures) et d'**intégrité** favorise le relationnel.

## Sécurité (déjà en place — cf. étape 0)
- Authentification **SCRAM-SHA-256**, port lié à `127.0.0.1`, secrets dans `.env` (non versionné).
- **Moindre privilège** : `checkit_etl` (écriture), `checkit_reader` (lecture seule, dashboard), aucun droit `PUBLIC`.
- **Chiffrement** de la donnée personnelle (l'**auteur** : personne à l'origine d'une allégation,
  journaliste) avec `pgp_sym_encrypt` (`pgcrypto`) → colonne `auteur_chiffre` ; clé dans `.env`
  (`WAREHOUSE_ENCRYPTION_KEY`), jamais en base ; le tableau de bord (`checkit_reader`) ne voit que
  le chiffré. Réversible (et non empreinte salée) : l'attribution CC BY de Global Voices exige de
  pouvoir citer l'auteur. Clé Fernet d'Airflow pour les Connections.
- À discuter : TLS entre conteneurs, rotation des mots de passe, Airflow Connection vs variables d'environnement.

## Tâches
- [x] Schéma physique (DDL) `checkit/load/schema.sql` : une table par entité du L4 (`sources`,
  `lots_extraction`, `publications`, `images`, `verificateurs`, `verifications`, `labels`,
  `rejets`) + `metriques_taches` (KPI étape 5). Cardinalités 0..1 par clé primaire = clé
  étrangère (`publication_id`) ; règles métier en `CHECK` (label ↔ cible binaire, image valide ↔
  sans motif de rejet, fichier conservé ↔ statut `stockee`) ; images hors base (chemin + SHA-256) ;
  rapport de qualité du lot en `jsonb`. Idempotent, testé avec le rôle `checkit_etl`
- [x] `checkit/load/` : `warehouse.py` (connexion rôle `checkit_etl`, `cree_schema()`),
  `staging.py` (`charge_staging()` : Parquet du lot → `stg_publications` / `stg_rejets`, tables
  non journalisées, fermées à `checkit_reader` car l'auteur y est en clair), `merge.py`
  (`fusionne()` : upsert des lots et publications, auteur chiffré, entités 0..1 remplacées, rejets du
  lot remplacés, staging vidé) ; une étape = une transaction ; CLI `python -m checkit.load` ;
  tests d'intégration dans une transaction annulée. Lot du 07/10 : 298 publications, 196 images
  (121 valides), 98 vérifications, 23 vérificateurs, 93 labels, 2 rejets ; 2e chargement → 0
  insertion, 0 modification
- [x] DAG `dags/checkit_multimodal_etl.py` : `prepare_lot` (schéma + identifiant du lot) → 3
  extractions en parallèle → `transform` (`trigger_rule="all_done"`, au moins
  `MIN_SOURCES_EXTRAITES` sources) → `load_staging` → `merge_publications` ; un appel par tâche à
  `checkit/orchestration.py`, seul le `run_id` passe par XCom ; `@daily`, `catchup=False`,
  `max_active_runs=1`, 2 nouvelles tentatives, `execution_timeout` (10 min, 45 min pour les
  extractions : Global Voices a pris 19 min 28 s au 1er run, à cause du Crawl-delay) ; chaque fin de tâche
  enregistrée dans `metriques_taches` (callbacks `checkit/load/metrics.py`). `compute_kpis`
  reporté à l'étape 5 (tableau de bord). Image Airflow reconstruite (`protego` manquant)
- [x] Exécution complète en local + captures UI (`docs/captures/etape4/01` à `07`) : run planifié
  du 14/10, 7 tâches en succès au 1er essai, 19 min 44 s (Global Voices 19 min 28 s) ; lot
  `20261014T143405Z` : 300 publications, dont 148 nouvelles (152 déjà connues depuis le 07/10) ;
  `load_staging` + `merge_publications` rejouées (essai 2) → 0 insertion, 0 modification
- [x] Test d'échec contrôlé (`docker/echec_controle.yml` : clé Google invalide dans le seul
  scheduler, `.env` intact) : `extract_factcheck` → HTTP 400, 2 nouvelles tentatives puis échec
  (rouge), consigné dans `metriques_taches` (`echec` + erreur) ; les 2 autres sources, la
  transformation (2 sources ≥ `MIN_SOURCES_EXTRAITES`) et le chargement réussissent (lot
  `20261014T162800Z` : 200 publications). Le run est marqué **réussi** (sa dernière tâche réussit) :
  l'échec reste visible au niveau de la tâche
