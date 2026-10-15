# Fiche de suivi — Projet 12

**Sujet** : Extrayez des données multimodales de sites web — pipeline ETL texte + image pour le détecteur de fake news de **CheckIt.AI**
**Finalité** : ≥ 3 sources qualifiées → extraction automatisée → transformation reproductible → chargement en base sécurisée,
orchestré par **Airflow**, suivi par un **tableau de bord KPI** et un **plan de monitoring**.
**Structure officielle** : 1 ressource pédagogique (Airflow) + 1 mission en 5 étapes + livrables/bilan,
plus une **étape 0** de préparation d'environnement.
**Entreprise fictive** : CheckIt.AI (Ingénieur Data junior).
**Dépôt** : [`Formation-AI-Engineer/extrayez-des-donnees-multimodales-de-sites-web`](https://github.com/Formation-AI-Engineer/extrayez-des-donnees-multimodales-de-sites-web) (branche `main`).

## Documents du projet

| Document | Description |
|----------|-------------|
| [`contexte_general.md`](contexte_general.md) | Contexte, objectifs, mission, livrables, stack, vigilance |
| [`points_mentor.md`](points_mentor.md) | Contraintes, décisions, écarts & questions pour le mentor |
| [`etape0_preparation_environnement.md`](etape0_preparation_environnement.md) | uv + Docker Compose (Airflow 3.3 + PostgreSQL sécurisé) + structure |
| [`ressource_airflow_pipeline.md`](ressource_airflow_pipeline.md) | Notes sur *Building a Simple Data Pipeline* (Airflow) |
| [`mission_etape1_exploration_sources.md`](mission_etape1_exploration_sources.md) | Sources candidates, critères de qualification, rapport (L1) |
| [`mission_etape2_scripts_extraction.md`](mission_etape2_scripts_extraction.md) | Extracteurs modulaires, logs, retries, quotas (L2) |
| [`mission_etape3_pipeline_transformation.md`](mission_etape3_pipeline_transformation.md) | Nettoyage, validation texte-image, Parquet (L3) + modèle conceptuel (L4) |
| [`modele_conceptuel_donnees.md`](modele_conceptuel_donnees.md) | Modèle conceptuel des données (L4) : entités, relations, rôle des champs |
| [`table_correspondance_labels.md`](table_correspondance_labels.md) | Notations des fact-checkers → faux / trompeur / vrai / non vérifiable |
| [`mission_etape4_orchestration_airflow.md`](mission_etape4_orchestration_airflow.md) | DAG ETL, chargement PostgreSQL, sécurité de la base (L5) |
| [`mission_etape5_kpi_monitoring.md`](mission_etape5_kpi_monitoring.md) | KPI, tableau de bord Streamlit (L6), plan de monitoring (L7) |
| [`livrables_bilan.md`](livrables_bilan.md) | Packaging, nommage, autoévaluation, démonstration, bilan |

## Livrables

| Livrable | Étape | Statut |
|----------|-------|--------|
| `pyproject.toml` + env uv (Python 3.12) + `.env` / `.env.example` | 0 | [x] |
| Docker Compose : Airflow 3.3.2 (LocalExecutor) + PostgreSQL métadonnées + entrepôt sécurisé (rôles etl / reader) | 0 | [x] |
| Structure de dossiers + `.gitignore` + `README.md` + paquet `checkit` (config, logging) | 0 | [x] |
| DAG `checkit_smoke_test` exécuté avec succès (import `checkit` + droits des 2 rôles) | 0 | [x] |
| Premier commit + dépôt GitHub | 0 | [x] |
| Notes sur la ressource Airflow (tutoriel transposé Airflow 3 : staging → fusion, upsert) | R | [x] |
| Inventaire ≥ 3 sources (idéalement 5+) : modalités, format, langue, labels, droits (CGU vérifiées), méthode d'extraction | 1 | [x] |
| Tests de faisabilité (appel API / RSS / HTML réels, présence d'images exploitables) — `notebooks/01_exploration_sources.ipynb` | 1 | [x] |
| Définition des champs indispensables par publication + format de sortie | 1 | [x] |
| **L1** — Rapport d'exploration des sources (`docs/rapport_exploration_sources.md`) — reste : relecture finale, PDF | 1 | [~] |
| Extracteurs par source (connexion → parsing → nettoyage minimal → sauvegarde brute JSONL) | 2 | [x] |
| Téléchargement / vérification des images (format, accessibilité) | 2 | [x] |
| Logs, try/except, retries + backoff, paramètres configurables, respect des quotas | 2 | [x] |
| **L2** — Scripts d'extraction automatisée | 2 | [x] |
| Pipeline lecture → traitement → export (Parquet), journalisé et reproductible | 3 | [x] |
| Normalisation des labels de véracité (mapping des notations des fact-checkers) | 3 | [x] |
| **L3** — Pipeline de transformation reproductible | 3 | [x] |
| **L4** — Schéma de données (modèle conceptuel Mermaid ; PDF au packaging) | 3 | [x] |
| Schéma physique PostgreSQL + chargement idempotent (upsert) | 4 | [x] |
| **L5** — DAG ETL Airflow + preuves d'exécution (logs, captures UI) | 4 | [x] |
| Collecte des métriques d'exécution (`metriques_taches`, `kpi_lots`, `alertes` ; tâche `controle_qualite`) | 5 | [x] |
| **L6** — Tableau de bord KPI Streamlit | 5 | [x] |
| **L7** — Plan de monitoring (seuils, alertes, fréquences, gestion des erreurs ; PDF au packaging) | 5 | [x] |
| Tests unitaires et d'intégration (171, entrepôt dans une transaction annulée) + lint ruff | 2–5 | [x] |
| Zip `Titre_du_projet_nom_prenom` + fichiers `Camara_Lamine_n°_livrable_102026` | Bilan | [ ] |
| Fiche d'autoévaluation + préparation de la démonstration | Bilan | [ ] |

Légende : `[ ]` à faire · `[~]` en cours · `[x]` fait

## Vision d'ensemble

```
Étape 0 ──► Ressource ──► Étape 1 ──► Étape 2 ──► Étape 3 ──► Étape 4 ──► Étape 5 ──► Bilan
   │            │            │           │            │            │            │          │
 uv + docker  tutoriel    ≥ 3 sources  extracteurs  nettoyage    DAG Airflow  KPI        zip +
 Airflow 3    Airflow     qualifiées   modulaires   validation   extract →    dashboard  autoéval
 PostgreSQL   (DAG ETL)   + rapport    JSONL +      texte-image  transform →  Streamlit  + démo
 sécurisé                 (L1)         images (L2)  Parquet (L3) load (L5)    + plan de  mentor
                                                    schéma (L4)               monitoring
                                                                              (L6, L7)
```

## Points de vigilance transverses
Voir [`contexte_general.md`](contexte_general.md#points-de-vigilance-transverses-énoncé) — en particulier
**opinion ≠ désinformation**, **association texte-image dans la même entrée**, **droits d'usage**, **sécurité de la base**.
