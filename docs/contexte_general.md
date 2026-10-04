# Contexte général — Projet 12

## Sujet
**Extrayez des données multimodales de sites web** (OpenClassrooms, parcours AI Engineer — catégorie DATA, 80 h).
Compétence visée : l'**industrialisation des traitements de données** — automatiser tout le parcours
d'une donnée, de son **extraction** à son **stockage**, en garantissant sa **maintenabilité** et son
**actualité** (un dataset constamment mis à jour garde le modèle d'IA pertinent).

Notions clés à maîtriser : extraction multimodale (texte + image) depuis APIs / datasets / sites web,
nettoyage et normalisation, **schéma de données** (modèle conceptuel vs physique), **reproductibilité**,
**planification**, **orchestration ETL avec Apache Airflow** (DAG, tâches, dépendances), journalisation,
gestion des erreurs, modularité, scalabilité, KPI et monitoring.

## Objectifs pédagogiques (énoncé)
1. **Définir des indicateurs de performance pertinents** (→ étape 5)
2. **Extraire** des données issues de toutes sources confondues pour les traiter ou les déplacer (→ étapes 1–2)
3. **Transformer** des données afin de les adapter à leur utilisation finale (→ étape 3)
4. **Charger** des données afin de les stocker dans un emplacement adapté (→ étape 4)

## Organisation du projet (énoncé : 2 activités)

| # | Activité | Contenu |
|---|----------|---------|
| R | **Ressource pédagogique** — *Building a Simple Data Pipeline* (doc officielle Apache Airflow) | Structurer un DAG ETL, tâches automatisées, dépendances |
| M | **Mission** — *Concevez une stratégie d'extraction de données multimodales pour entraîner un détecteur de fake news* | 5 étapes guidées → 7 livrables |

Clôture : **fiche d'autoévaluation** + **session de bilan** avec le mentor (démonstration du pipeline).

## Mission (résumé de l'énoncé)
Vous êtes **Ingénieur Data junior chez CheckIt.AI**, start-up qui développe des outils de **détection
automatique de désinformation**. Pour enrichir son moteur d'analyse, elle veut un **pipeline
d'acquisition de données multimodales (texte + image)**.

Objectif : un **système d'extraction automatisée** récupérant des **publications (articles ou posts)
incluant à la fois du texte et des images**, depuis **une ou plusieurs sources accessibles** (API, site
web…). Le lead technique prévient : la mission va « **bien au-delà d'un simple script** ».

| Étape | Intitulé | Livrable(s) |
|-------|----------|-------------|
| 1 | Explorez et qualifiez les sources de données (≥ 3 sources multimodales) | **L1** Rapport d'exploration des sources (MD/PDF) |
| 2 | Développez des scripts d'extraction automatisée | **L2** Scripts d'extraction (.py/.ipynb) |
| 3 | Implémentez un pipeline de transformation | **L3** Pipeline de transformation reproductible (.py/.ipynb) · **L4** Schéma de données (PDF/Mermaid) |
| 4 | Orchestrez le pipeline avec Airflow (chargement SQL/NoSQL) | **L5** Flux ETL Airflow (.py) + preuves d'exécution (logs, captures UI) |
| 5 | Évaluez et visualisez les performances | **L6** Tableau de bord KPI (.py/.ipynb) · **L7** Plan de monitoring (MD/PDF) |

Détail de chaque étape : fiches `mission_etapeN_*.md`.

## Livrables attendus (évalués)

| # | Livrable | Format |
|---|----------|--------|
| 1 | Rapport d'exploration de données | Markdown / PDF |
| 2 | Scripts d'extraction automatisée | .py / .ipynb |
| 3 | Pipeline de transformation reproductible | .py / .ipynb |
| 4 | Schéma de données finalisé | PDF / Mermaid |
| 5 | Flux ETL | Airflow, .py |
| 6 | Tableau de bord KPI de l'ETL | .py / .ipynb |
| 7 | Plan de monitoring | Markdown / PDF |

+ **démonstration** au bilan : prouver que le pipeline d'extraction / transformation / orchestration
répond aux besoins de l'entreprise.

Nommage : zip **`Titre_du_projet_nom_prenom`** contenant `Nom_Prenom_n°_nom_du_livrable_mmaaaa`.
Date de démarrage du projet : **octobre 2026** → suffixe **`102026`**
(ex. `Camara_Lamine_1_rapport_exploration_102026.md`).

## Stack technique (énoncé + choix)

| Besoin | Énoncé | Choix retenu (à valider avec le mentor) |
|--------|--------|------------------------------------------|
| Recherche de sources | Google Dataset Search, Hugging Face Datasets, Kaggle, public-apis.io | idem |
| Extraction | Requests, Feedparser, Beautiful Soup, Scrapy, Selenium | **Requests + Feedparser + Beautiful Soup** (canaux officiels d'abord ; Scrapy/Selenium seulement si indispensable) |
| Transformation | Python, Logging | **pandas + Pillow + pydantic**, export **Parquet** |
| Schéma | Mermaid, draw.io | **Mermaid** (versionnable, rendu GitHub) |
| Orchestration | Apache Airflow, `PythonOperator` | **Airflow 3.3** via Docker Compose (LocalExecutor) |
| Stockage | base SQL/NoSQL « adaptée » et sécurisée | **PostgreSQL 16** (schéma stable et relationnel, voir étape 4) ; images sur disque, référencées par chemin + hash |
| Tableau de bord | Streamlit (+ librairies graphiques recommandées) | **Streamlit + Plotly** |
| Environnement Python | — | **uv**, Python 3.12 (même version que l'image Airflow) |

## Points de vigilance transverses (énoncé)

- **Opinion controversée ≠ désinformation** : une opinion qui divise relève du subjectif et de la liberté
  d'expression ; la désinformation est **objectivement fausse** et diffusée **intentionnellement**.
  → Ne pas labelliser « faux » un contenu sur la seule base de sa source ou de son ton.
- **Association texte-image** : vérifier que l'image et le texte appartiennent bien à la **même entrée**
  (rappelé aux étapes 1 et 3).
- **Champs secondaires utiles** : URL, nom de domaine, fiabilité déclarée de la source, date.
- **Droits d'usage et légalité du scraping** : canaux officiels (API, RSS) d'abord ; respecter
  `robots.txt`, CGU, quotas et clés d'API. Ex. constaté : le RSS du Monde est réservé à un « usage
  strictement personnel, non professionnel et non collectif ».
- **Fiabilité des labels** (vrai/faux) : provenance du label (fact-checker, supervision distante…).
- **Modèle conceptuel ≠ schéma physique (SQL)** ; **exploration ≠ transformation**.
- **Airflow** : bien importer les opérateurs, tâches courtes et modulaires, `PythonOperator` simples.
- **Base de données sécurisée** : authentification, rôles à accès limité, chiffrement des données sensibles.
- **Tableau de bord lisible par un public non technique** ; plan de monitoring **cohérent avec les automatisations**.
- **Usage de l'IA** : reconstruire et comprendre le code ; être capable d'expliquer chaque décision au mentor.

## Ressources citées par l'énoncé
- Airflow : *Building a Simple Data Pipeline* (tutoriel officiel), doc du paquet Python, Quickstart Docker,
  tuto DAG `PythonOperator`, *Building an ETL Pipeline with Airflow*.
- Sources : article *Multimodal Fake News Detection: A Survey*, dataset **FakeNewsNet**, API **NewsData.io**.
- Extraction : cours *Learn Python Basics — Extract and Transform Data With Web Scraping*.
- Transformation : cours *Nettoyez et analysez votre jeu de données*.
- Tableau de bord : doc Streamlit, *Streamlit : vos premiers pas*, librairies graphiques recommandées par Streamlit.
