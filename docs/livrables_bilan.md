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

- [x] `Camara_Lamine_1_rapport_exploration_102026.pdf` (8 pages)
- [x] `Camara_Lamine_2_scripts_extraction_102026.zip` (`checkit/extract/` + `config`, `logging_utils`)
- [x] `Camara_Lamine_3_pipeline_transformation_102026.zip` (`checkit/transform/` + `config`, `logging_utils`)
- [x] `Camara_Lamine_4_schema_donnees_102026.pdf` (5 pages ; source Mermaid dans `docs/modele_conceptuel_donnees.md`)
- [x] `Camara_Lamine_5_flux_etl_airflow_102026.py` + `…_preuves_102026.zip` (14 captures, journaux Airflow des runs du 14/10, de l'échec contrôlé et du 15/10)
- [x] `Camara_Lamine_6_dashboard_kpi_102026.py`
- [x] `Camara_Lamine_7_plan_monitoring_102026.pdf` (5 pages)
- [x] Zip de dépôt `Extrayez_des_donnees_multimodales_de_sites_web_Camara_Lamine.zip` (8 fichiers)
- Reconstruction : `uv run --with mistune python scripts/export_pdf.py` puis
  `uv run python scripts/package_livrables.py` (zips et copies `.py` non versionnés, PDF versionnés)
- [ ] Vérifier avec le mentor : livrables multi-fichiers (paquet `checkit`) → dossier zippé accepté ?

## Démonstration (préparation)

Objectif : montrer que le pipeline **répond au besoin de CheckIt.AI** (données texte + image
labellisées, collectées automatiquement, contrôlées, stockées en sécurité) — environ **15 min**.
Un run complet dure 19 à 24 min (Crawl-delay de Global Voices) : il ne peut pas se terminer pendant
la démo, on le **lance au début** et on s'appuie sur les runs déjà exécutés.

### Avant la séance (30 min avant)
- [ ] `docker compose up -d` puis `docker compose ps` : tous les services `healthy`.
- [ ] `uv run streamlit run dashboard/app.py` → http://localhost:8501.
- [ ] Onglets ouverts : Airflow (http://localhost:8081, connecté), tableau de bord, terminal à la
  racine du projet, `docs/plan_monitoring.md`.
- [ ] Quota NewsData : un run de plus ≈ 10 crédits sur 200 (pas de risque).
- [ ] Plan B si Docker ne démarre pas : captures `docs/captures/etape4/` et `etape5/`, PDF de
  `livrables/`.

### Déroulé
| Temps | Partie | À montrer | Message |
|-------|--------|-----------|---------|
| 1 min | Contexte | Schéma d'architecture du README | 3 sources par API officielle : labels (Google Fact Check), volume (NewsData), texte + image réutilisables (Global Voices, CC BY) |
| 3 min | Orchestration | Airflow : graphe du DAG (8 tâches), bouton *Déclencher*, puis la grille des runs | Extractions en parallèle, une source en panne n'arrête pas le lot (`all_done`), 2 nouvelles tentatives, délais maximaux, `controle_qualite` en dernier |
| 2 min | Journaux | Logs de `extract_globalvoices` (respect du `robots.txt`), `transform` (bilan du lot), `controle_qualite` du 15/10 (2 `WARNING`) | Tout est tracé, par tâche et par essai |
| 3 min | Entrepôt | `scripts/demo_requetes.sql` (rôle lecture seule) | Lots, rejets motivés (publications, images), texte + image, allégation + verdict normalisé, alertes ; auteur chiffré, tables de transit fermées |
| 3 min | Tableau de bord | Verdict du dernier lot, évolution des KPI, lot du 14/10 16:28 en rouge, exemples texte + image | Précision, rapidité, fiabilité, coût ; seuils réglables |
| 2 min | Incidents | Grille Airflow : échec contrôlé du 14/10 (HTTP 400, 3 essais) et incident AVIF du 15/10 (2 essais en échec, correction, relance) | Les problèmes sont détectés, isolés et corrigés ; procédures dans le plan de monitoring |
| 1 min | Limites | § 9 du plan de monitoring, § 8 de L1 | Pas encore d'exemple à la fois labellisé et illustré ; pas de notification active ; collecte complète à chaque run |

### Commandes utiles pendant la démo
```bash
docker compose exec airflow-scheduler airflow dags trigger checkit_multimodal_etl   # lancer un run
docker compose exec -T warehouse-db sh -c 'PGPASSWORD="$WAREHOUSE_READER_PASSWORD" psql -h localhost -U checkit_reader -d checkit' < scripts/demo_requetes.sql
```
Rejouer l'échec contrôlé en direct est possible (`docker/echec_controle.yml`, cf. README) mais le
run dure ≈ 20 min : à ne lancer que si le temps le permet, et à annuler ensuite
(`docker compose up -d airflow-scheduler`).

## Session de bilan (5 étapes)
1. Démonstration de l'efficacité du pipeline.
2. Fiche d'autoévaluation + commentaires de la colonne « Notes ».
3. Difficultés rencontrées (→ `points_mentor.md`).
4. Points forts.
5. Actions à mener : cours à revoir, éléments à approfondir, points de vigilance.

### 3. Difficultés rencontrées
Détail et décisions : [`points_mentor.md`](points_mentor.md).

| Difficulté | Comment elle a été traitée |
|------------|----------------------------|
| **Droits d'usage** : la plupart des éditeurs et fact-checkers (AFP, franceinfo, Snopes, PolitiFact, Le Monde, France 24) s'opposent à la fouille de données | Périmètre réduit à 3 API officielles ; images conservées seulement sous licence libre ; verdicts des sites fermés récupérés via Google |
| **Aucun exemple à la fois labellisé et illustré** : les labels viennent de Google Fact Check (sans image), les images de Global Voices / NewsData (sans label) | Risque documenté (L1 § 7 et § 8), indicateurs `a_label` / `a_image`, proxy « vrai » prévu mais désactivé |
| **Labels en texte libre** (~90 formulations) et classes déséquilibrées (≈ 10 % de « vrai ») | Table de correspondance documentée ; KPI d'équilibre des classes en avertissement |
| **Machine limitée** (WSL2, 8 Go de RAM, disque lent) | `LocalExecutor`, healthchecks allongés, tableau de bord hors Docker, `docker compose stop` en fin de séance |
| **Airflow 3.3** : documentation et tutoriels écrits pour 2.x ; image à reconstruire après chaque dépendance ; `airflow tasks clear` sans effet | Imports `airflow.sdk`, reconstruction documentée, relances par l'API REST |
| **Durée des runs** (≈ 20 min imposées par le Crawl-delay de Global Voices) | Délai maximal des extractions porté à 45 min ; durée suivie par un KPI |
| **Incidents réels** : image AVIF qui violait une contrainte de la base (15/10), fausses alertes du contrôle qualité | Contrainte corrigée par migration, contrôle exclu de sa propre évaluation, écart minimal sur les durées ; retour d'expérience dans le plan de monitoring |

### 4. Points forts
- **Pipeline complet et automatisé** : 3 sources → transformation → entrepôt → contrôle qualité,
  planifié chaque jour par Airflow ; 4 lots et 659 publications chargés du 07 au 15/10.
- **Robustesse démontrée** : une source en panne n'arrête pas le lot (échec contrôlé du 14/10),
  nouvelles tentatives, délais maximaux, chargement idempotent (lot rejoué → 0 modification),
  transformation reproductible à l'octet près.
- **Qualité mesurée** : KPI en 4 familles (précision, rapidité, fiabilité, coût), seuils calibrés
  sur les runs réels, run en échec en cas d'alerte critique ; tableau de bord en lecture seule.
- **Sécurité et conformité** : rôles séparés (écriture / lecture seule), SCRAM, port limité à
  `127.0.0.1`, auteurs chiffrés (`pgcrypto`), staging fermé au lecteur, secrets hors dépôt ;
  CGU et `robots.txt` vérifiés pour chaque source, Crawl-delay respecté.
- **Code maintenable** : paquet `checkit` indépendant d'Airflow, 171 tests (dont intégration sur
  l'entrepôt dans une transaction annulée), ruff ; documentation par étape, livrables reconstruits
  par script.
- **Honnêteté sur les limites** : ce qui n'existe pas (notifications, mesure CPU / mémoire) est
  présenté comme évolution, pas comme fait.

### 5. Actions à mener
**Cours et notions à revoir**
- Airflow 3 : notifiers et callbacks (`on_failure_callback`), *assets* et planification par
  données, API REST.
- Monitoring d'un pipeline en production : Prometheus / Grafana, alerting, SLA.
- Constitution d'un jeu d'entraînement multimodal : biais de modalité, rééquilibrage des classes,
  séparation entraînement / test sans fuite.

**Éléments à approfondir**
- Notifications actives (e-mail ou Slack) sur alerte critique.
- Collecte incrémentale (62 % de publications déjà connues le 15/10).
- Source d'exemples **labellisés avec image** sous licence compatible, pour rendre le jeu
  réellement multimodal.
- Mesure des ressources (CPU, mémoire) à chaque run ; purge automatique des journaux.
- TLS entre conteneurs et rotation des mots de passe.

**Points de vigilance**
- Droits d'usage : revérifier CGU et quotas chaque mois (une source peut changer ses conditions).
- Seuils d'alerte au bord des valeurs observées (images, classes) : à recalibrer après un mois.
- Clé `WAREHOUSE_ENCRYPTION_KEY` : à sauvegarder hors de la machine (sans elle, les auteurs sont
  illisibles).
- Questions encore ouvertes : [`points_mentor.md` § 6](points_mentor.md#6-questions-ouvertes).
