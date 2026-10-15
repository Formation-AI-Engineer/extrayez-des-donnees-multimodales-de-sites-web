# Ressource pédagogique — *Building a Simple Data Pipeline* (Apache Airflow)

Tutoriel officiel (3ᵉ de la série *Tutorials* de la doc Airflow 3.3.2) :
https://airflow.apache.org/docs/apache-airflow/stable/tutorial/pipeline.html

## Pourquoi (énoncé)
Comprendre comment structurer un **DAG** (*Directed Acyclic Graph*) qui orchestre **extraction →
transformation → chargement**, configurer des **tâches automatisées** et leurs **dépendances**, pour
concevoir ensuite le flux ETL de la mission (étape 4).

## Ce que construit le tutoriel
DAG `process_employees` qui :
1. **crée deux tables** PostgreSQL via `SQLExecuteQueryOperator` (provider `common.sql`) :
   `employees_temp` (**staging**, recréée à chaque exécution) et `employees` (**table finale**) ;
2. **`get_data`** (`@task`) : télécharge un CSV avec `requests`, le sauvegarde, puis le charge en
   masse dans la table de staging avec `PostgresHook.copy_expert("COPY … FROM STDIN …")` ;
3. **`merge_data`** (`@task`) : déduplique (`SELECT DISTINCT`) et fusionne dans la table finale par
   **upsert** `INSERT … ON CONFLICT ("Serial Number") DO UPDATE` ;
4. dépendances : `[create_employees_table, create_employees_temp_table] >> get_data() >> merge_data()`.

Configuration : Airflow via le `docker-compose.yaml` officiel, **connexion Airflow** `tutorial_pg_conn`
créée dans l'UI (*Admin → Connections*), planification quotidienne (`schedule="0 0 * * *"`).

## Concepts à retenir (vocabulaire de soutenance)
| Concept | Définition / rôle |
|---------|-------------------|
| **DAG** | Graphe orienté **acyclique** de tâches : définit l'ordre d'exécution, pas les données |
| **Tâche / opérateur** | Unité d'exécution (`PythonOperator`, `SQLExecuteQueryOperator`, `@task` TaskFlow) |
| **Dépendances** | `a >> b` : b démarre quand a réussit ; listes `[a, b] >> c` pour le parallélisme |
| **Hook** | Client réutilisable vers un système externe (`PostgresHook`) |
| **Connection** | Identifiants stockés par Airflow (chiffrés avec la **clé Fernet**), référencés par `conn_id` |
| **Staging + upsert** | Charger le brut dans une table tampon puis fusionner → chargement **idempotent** (relancer = même résultat) |
| **Planification** | `schedule` (cron / preset), `start_date`, `catchup` |
| **XCom** | Petits messages entre tâches (valeurs de retour) — pas pour des volumes de données |

## Transposition à la mission CheckIt.AI
- Même découpage : `extract_<source>` (en parallèle) → `transform` → `load` (staging + upsert sur
  l'URL canonique / hash de la publication) → `compute_kpis`.
- L'énoncé demande des **`PythonOperator` simples** : nos tâches appelleront les fonctions du paquet
  `checkit` (`airflow.providers.standard.operators.python.PythonOperator`). Le TaskFlow `@task` du
  tutoriel est équivalent ; à mentionner au mentor.
- Entre tâches, on passe des **chemins de fichiers** (JSONL / Parquet) via XCom, jamais les données.

## Regard critique (à discuter avec le mentor)
- `merge_data` **avale les exceptions** (`except Exception: return 1`) : la tâche apparaît **réussie**
  dans Airflow alors que la fusion a échoué → à ne pas reproduire ; laisser l'exception remonter (ou
  la relancer après log) pour que les retries et alertes fonctionnent.
- Identifiants par défaut (`airflow/airflow`) et base de métadonnées d'Airflow réutilisée comme base
  de données métier → dans notre projet : **entrepôt séparé**, rôles dédiés, secrets dans `.env`.
- `DROP TABLE` de staging à chaque run : simple mais empêche deux runs concurrents
  (→ `max_active_runs=1` ou staging par `run_id`).

## Notes personnelles
- [x] Tutoriel transposé dans le projet (étape 4, 14/10/2026) : chargement en table de transit
  puis fusion par upsert (`INSERT … ON CONFLICT`), PostgreSQL via `docker compose`. Écarts
  assumés : Airflow 3.3 (imports `airflow.sdk`), `PythonOperator` au lieu de `@task`, entrepôt
  séparé de la base d'Airflow, exceptions remontées (pas avalées), staging vidé au lieu de
  `DROP TABLE`. Difficultés : image Airflow à reconstruire après chaque dépendance,
  `airflow tasks clear` sans effet (relances par l'API REST).
