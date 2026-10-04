# Livrables et bilan

## Rappel (énoncé)
| Activité | Livrables |
|----------|-----------|
| Mission — Concevez une stratégie d'extraction de données multimodales pour entraîner un détecteur de fake news | 1. Rapport d'exploration de données (Markdown/PDF) |
| | 2. Scripts d'extraction automatisée (.py ou .ipynb) |
| | 3. Pipeline de transformation reproductible (.py ou .ipynb) |
| | 4. Schéma de données finalisé (PDF ou Mermaid) |
| | 5. Flux ETL (Airflow, .py) |
| | 6. Tableau de bord KPI de l'ETL (.py ou .ipynb) |
| | 7. Plan de monitoring (Markdown ou PDF) |

+ **démonstration** pendant la session de bilan : le pipeline d'extraction, transformation et
orchestration répond aux besoins de l'entreprise.

## Nommage et dépôt
Zip **`Titre_du_projet_nom_prenom`** ; chaque livrable nommé
**`Nom_Prenom_n°_nom_du_livrable_mmaaaa`** (date de démarrage → **102026**).

- [ ] `Camara_Lamine_1_rapport_exploration_102026.pdf`
- [ ] `Camara_Lamine_2_scripts_extraction_102026` (.py ou dossier zippé `checkit/extract/`)
- [ ] `Camara_Lamine_3_pipeline_transformation_102026` (.py ou dossier zippé `checkit/transform/`)
- [ ] `Camara_Lamine_4_schema_donnees_102026.pdf` (+ source Mermaid)
- [ ] `Camara_Lamine_5_flux_etl_airflow_102026.py` (+ captures UI et logs d'exécution)
- [ ] `Camara_Lamine_6_dashboard_kpi_102026.py`
- [ ] `Camara_Lamine_7_plan_monitoring_102026.pdf`
- [ ] Vérifier avec le mentor : livrables multi-fichiers (paquet `checkit`) → dossier zippé accepté ?

## Démonstration (préparation)
1. `docker compose up -d` → UI Airflow : DAG, graphe, déclenchement manuel.
2. Suivre un run : logs d'une extraction (quotas, retries), transformation (rejets motivés), chargement.
3. Requête SQL (rôle lecture) : publications + image + verdict.
4. Tableau de bord : KPI du run, comparaison des sources, échantillon texte + image.
5. Montrer un échec contrôlé et la réaction du pipeline (retry, isolement, alerte).

## Session de bilan (5 étapes)
1. Démonstration de l'efficacité du pipeline.
2. Fiche d'autoévaluation + commentaires de la colonne « Notes ».
3. Difficultés rencontrées (→ `points_mentor.md`).
4. Points forts.
5. Actions à mener : cours à revoir, éléments à approfondir, points de vigilance.
