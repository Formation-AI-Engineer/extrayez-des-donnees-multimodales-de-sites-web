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
extract_factcheck ─┐
extract_rss ───────┼──► transform ──► load_staging ──► merge_publications ──► compute_kpis
extract_newsdata ──┘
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
- **Chiffrement / pseudonymisation** des données sensibles via `pgcrypto` (ex. hash salé des noms
  d'auteurs / comptes de réseaux sociaux) ; clé Fernet d'Airflow pour les Connections.
- À discuter : TLS entre conteneurs, rotation des mots de passe, Airflow Connection vs variables d'environnement.

## Tâches
- [ ] Schéma physique (DDL) `checkit/load/schema.sql` : `sources`, `publications`, `images`, `verdicts`, `pipeline_runs`, `task_metrics`
- [ ] `checkit/load/` : création idempotente du schéma, staging + upsert, journalisation
- [ ] DAG `dags/checkit_multimodal_etl.py`
- [ ] Exécution complète en local + captures UI (graphe, Gantt, logs d'une tâche, historique de runs)
- [ ] Test d'échec contrôlé (clé API invalide) → retries puis échec visible
