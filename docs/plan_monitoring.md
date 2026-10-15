# Plan de monitoring — pipeline ETL CheckIt.AI (L7)

Ce plan décrit comment surveiller le pipeline qui collecte chaque jour des publications
multimodales (texte + image) pour entraîner un détecteur de désinformation : **ce qu'on
surveille**, **où** trouver l'information, **quand** s'alerter, **à quelle fréquence** vérifier et
**comment réagir** à un incident.

Chaque alerte correspond à un **mécanisme réellement en place** dans le pipeline. Ce qui n'existe
pas encore est signalé comme tel (§ 9).

## 1. Périmètre

```
Google Fact Check ┐
NewsData.io ──────┼─► extraction ─► transformation ─► chargement ─► contrôle qualité
Global Voices ────┘   (data/raw)     (data/processed)   (entrepôt)    (KPI + alertes)
```

| Composant | Rôle | Hébergement |
|-----------|------|-------------|
| DAG `checkit_multimodal_etl` | Orchestration quotidienne (`@daily`), 8 tâches | Airflow 3 (Docker, LocalExecutor) |
| Entrepôt `checkit` | Publications, images, labels, métriques, KPI, alertes | PostgreSQL 16 (Docker) |
| Base d'Airflow | États des runs et des tâches | PostgreSQL 16 (Docker, non exposée) |
| Fichiers `data/` | JSONL bruts, Parquet transformés, images sous licence libre | Disque local |
| Tableau de bord | Lecture des KPI pour un public non technique | Streamlit (local) |

## 2. Ce qu'on surveille

| Niveau | Question | Indicateurs |
|--------|----------|-------------|
| **Services** | Les briques tournent-elles ? | Santé des conteneurs (healthchecks), scheduler actif |
| **Exécution** | Le run s'est-il bien passé ? | État de chaque tâche, nouvelles tentatives, durées |
| **Qualité des données** | Les données sont-elles exploitables pour l'IA ? | Taux de données valides, d'images valides, labels, équilibre des classes, doublons, nouveautés, fraîcheur |
| **Coût** | Le pipeline reste-t-il dans ses quotas et ressources ? | Requêtes HTTP par source, crédits NewsData, volume de la base et des images |

## 3. Où trouver l'information

| Source | Contenu | Accès |
|--------|---------|-------|
| **Interface Airflow** | Graphe et grille des runs, état et durée des tâches, logs de chaque essai, journal d'audit | http://localhost:8081 |
| **Logs des tâches** | Un fichier par tâche et par essai, erreurs avec leur trace | `logs/airflow/dag_id=checkit_multimodal_etl/run_id=…/task_id=…/attempt=N.log` |
| **Log applicatif** | Messages du paquet `checkit` (extraction, rejets, fusion) | `logs/checkit.log` |
| **`metriques_taches`** | Une ligne par fin de tâche : début, fin, statut, volumes, erreur, requêtes HTTP | Entrepôt (callbacks du DAG) |
| **`lots_extraction.rapport`** | Rapport de qualité du lot : entrées, rejets par motif, labels, images, langues | Entrepôt (JSON) |
| **`kpi_lots`** / **`alertes`** | KPI de chaque lot et alertes levées par le contrôle qualité | Entrepôt |
| **Tableau de bord** | Verdict du lot, chiffres-clés, évolutions, coût, exemples | http://localhost:8501 |
| **Docker** | Santé des conteneurs | `docker compose ps`, `docker compose logs <service>` |

Les rôles d'accès sont séparés : le tableau de bord lit l'entrepôt avec le rôle **lecture seule**
`checkit_reader`, qui ne voit ni les tables de transit ni le nom des auteurs (chiffré).

## 4. Indicateurs et seuils d'alerte

Calculés par `checkit/kpi.py` à la fin de chaque run (tâche `controle_qualite`), avec des seuils
réglables dans `.env` (`KPI_*`). Gravité **critique** : le lot est incomplet ou inexploitable ;
**avertissement** : exploitable mais à surveiller.

| Famille | Indicateur | Calcul | Seuil | Gravité | Réaction attendue |
|---------|-----------|--------|-------|---------|-------------------|
| Précision | Sources collectées | sources du lot / sources déclarées | < 3 | **critique** | § 7.1 |
| Fiabilité | Étapes en échec | tâches du run en échec (hors contrôle) | ≥ 1 | **critique** | § 7 |
| Fiabilité | Lot chargé | lot présent dans l'entrepôt | absent | **critique** | § 7.3 |
| Précision | Données exploitables | publications gardées / entrées | < 70 % | **critique** | § 7.2 |
| Précision | Doublons | doublons du lot / entrées | > 30 % | avertissement | Vérifier les paramètres de requête des sources |
| Précision | Images exploitables | images valides / images proposées | < 50 % | avertissement | Lire les motifs de rejet (format, taille, visuel générique) |
| Précision | Équilibre des classes | classe minoritaire / exemples « vrai / faux » | < 10 % | avertissement | Signaler à l'équipe IA (rééquilibrage, autre source) |
| Rapidité | Durée d'une étape | durée / médiane historique (≥ 3 mesures) | > 2 × et + 60 s | avertissement | Source lente (Crawl-delay, API) : comparer aux runs précédents |
| Coût | Quota NewsData | crédits du jour / 200 | > 80 % | avertissement | Réduire `MAX_ITEMS_PER_SOURCE` ou les catégories |
| Précision | Couverture des labels | publications labellisées / publications | — | suivi | — |
| Précision | Nouveautés | publications jamais vues / publications | — | suivi | Baisse durable : envisager une collecte incrémentale |
| Rapidité | Durée du run, fraîcheur | fin − début ; collecte − publication (médiane) | — | suivi | — |
| Coût | Requêtes HTTP, volumes | par source ; taille de la base et de `data/images` | — | suivi | Croissance anormale : § 7.6 |

**Calibrage** (lots du 07 au 15/10/2026) : données exploitables 99–100 %, images exploitables
49–62 %, classe minoritaire 8–10 %, durée d'un run 19–24 min (dont ~20 min pour Global Voices,
imposées par son Crawl-delay) ; le 15/10, premier run mesuré : 317 requêtes HTTP, dont 10 crédits
NewsData. Les seuils sont à réviser après un mois de fonctionnement (§ 6).

## 5. Mécanismes automatiques

Ce que le pipeline fait **seul**, sans intervention :

| Risque | Mécanisme | Où |
|--------|-----------|-----|
| Erreur réseau, quota ou serveur momentanés (429, 5xx) | Jusqu'à 5 essais par requête, attente doublée à chaque essai (1, 2, 4… s) | `checkit/extract/http.py` |
| Site qui demande de ralentir | `robots.txt` et Crawl-delay respectés ; site abandonné au-delà de 30 s | `checkit/extract/http.py` |
| Tâche en échec | 2 nouvelles tentatives à 2 min d'intervalle, puis échec visible | `default_args` du DAG |
| Tâche bloquée | Délai maximal : 10 min par tâche, 45 min par extraction | `execution_timeout` |
| Panne d'une source | Les autres continuent ; la transformation exige au moins 2 sources sur 3 | `trigger_rule="all_done"`, `MIN_SOURCES_EXTRAITES` |
| Run incomplet qui passerait pour réussi | `controle_qualite` tourne toujours en dernier et **échoue en cas d'alerte critique** : le run passe en rouge | `checkit/orchestration.py` |
| Doublons en cas de relance | Chargement idempotent (upsert) ; la fusion refuse un staging vide ou incomplet | `checkit/load/merge.py` |
| Données incohérentes | Contraintes de la base (label ↔ cible, image valide ↔ format autorisé…) : la transaction est annulée | `checkit/load/schema.sql` |
| Données personnelles exposées | Auteurs chiffrés ; tables de transit fermées à la lecture et vidées après fusion | `checkit/load/` |
| Traçabilité | Chaque fin de tâche consignée dans `metriques_taches` (succès ou échec, erreur) | callbacks du DAG |
| Service arrêté | Healthchecks (10 s pour les bases, 30 s pour Airflow) et redémarrage automatique | `docker-compose.yml` |

## 6. Fréquences de vérification

| Quand | Qui / quoi | Vérifications |
|-------|-----------|---------------|
| **À chaque run** (quotidien, automatique) | `controle_qualite` | KPI calculés, alertes enregistrées, run en échec si alerte critique |
| **Chaque jour** (≈ 5 min) | Responsable du pipeline | Bandeau du tableau de bord (✅ / ⚠️ / ⛔) ; si ⛔ : lire les alertes puis appliquer § 7 ; vérifier que le run du jour a bien eu lieu |
| **Chaque semaine** (≈ 30 min) | Responsable du pipeline | Tendances : images exploitables, nouveautés, durées, équilibre des classes ; motifs de rejet nouveaux (format d'image, structure d'API modifiée) ; espace disque (`du -sh data logs`) |
| **Chaque mois** | Responsable + équipe IA | Conditions d'usage et licences des sources ; offre et quota NewsData ; révision des seuils `KPI_*` ; mises à jour de sécurité (image Airflow, dépendances) ; purge des logs Airflow anciens |

## 7. Gestion des incidents

Démarche commune : **(1)** lire l'alerte (tableau de bord ou `alertes`) → **(2)** ouvrir les logs
de la tâche en échec dans Airflow (case rouge → onglet *Journaux*) → **(3)** corriger la cause →
**(4)** relancer **seulement** les tâches concernées et leurs suivantes (Airflow : case de la tâche
→ *Effacer* / *Clear*, ou API REST `clearTaskInstances`). Le chargement idempotent garantit
qu'une relance ne crée pas de doublon.

### 7.1 Une source manque (alerte « Lot incomplet »)
| Erreur dans les logs | Cause probable | Action |
|----------------------|----------------|--------|
| HTTP 400 / 401 / 403 | Clé d'API invalide ou expirée | Vérifier la clé dans `.env`, puis `docker compose up -d` |
| HTTP 429 | Quota dépassé | Attendre la remise à zéro, réduire le volume collecté |
| HTTP 5xx, timeout | Service indisponible | Déjà relancé automatiquement ; relancer l'extraction plus tard |
| `RobotsDisallowedError`, `CrawlDelayTooLongError` | Le site a modifié son `robots.txt` | Ne pas contourner : réévaluer la source (droits d'usage) |

### 7.2 Données peu exploitables (alerte « Seulement X % … exploitables »)
Lire les rejets par motif (`rapport` du lot ou table `rejets`). Un motif massif et nouveau signale
en général un **changement de format chez la source** (champ renommé, dates différentes) : adapter
le mapping dans `checkit/transform/mapping.py`, ajouter un test, relancer `transform` et la suite.

### 7.3 Lot absent de l'entrepôt / chargement en échec
Lire l'erreur de `merge_publications` ou de `load_staging`. Une violation de contrainte (cf. § 8)
signale une donnée inattendue : corriger le code ou le schéma (migration rejouable dans
`schema.sql`), puis relancer `merge_publications` et `controle_qualite` — le staging contient
encore le lot tant que la fusion n'a pas réussi.

### 7.4 Contrôle qualité en échec sans autre tâche en échec
Le lot est chargé mais une alerte critique est levée (données exploitables sous le seuil) : les
données restent en base mais **ne doivent pas servir à l'entraînement** avant analyse.

### 7.5 Service arrêté ou « unhealthy »
`docker compose ps` puis `docker compose logs <service>`. Redémarrer : `docker compose up -d`.
DAG absent de l'interface : `docker compose exec airflow-scheduler airflow dags list-import-errors`
(dépendance manquante dans l'image → `docker compose up -d --build`).

### 7.6 Espace disque ou volume anormal
Les images ne sont stockées que sous licence libre ; les logs Airflow ne sont pas purgés
automatiquement : supprimer les dossiers de runs de plus de 30 jours dans `logs/airflow/`.

## 8. Retour d'expérience

| Date | Incident | Détection | Résolution |
|------|----------|-----------|------------|
| 14/10/2026 | **Échec contrôlé** : clé Google invalide | `extract_factcheck` rouge après 3 essais ; les 2 autres sources chargées | Clé rétablie. Constat : le run restait **vert** → ajout de `controle_qualite`, qui le met désormais en échec |
| 15/10/2026 | Une image AVIF, rejetée à juste titre, violait la contrainte de format de la table `images` : `merge_publications` en échec | Run **rouge**, alerte critique « Lot absent de l'entrepôt » | Contrainte limitée aux images valides (migration), test de non-régression, relance des 2 tâches : lot chargé sans doublon |
| 15/10/2026 | Le contrôle comptait son propre échec ; fausse alerte de durée (0 s → 2 s) | Alertes incohérentes lues dans le tableau de bord | Contrôle exclu de sa propre évaluation ; écart minimal de 60 s sur les durées |

## 9. Limites et évolutions

| Limite actuelle | Évolution prévue en production |
|-----------------|-------------------------------|
| Pas de notification active : les alertes sont visibles dans Airflow, le tableau de bord et la table `alertes`, mais personne n'est prévenu | Callback `on_failure_callback` de `controle_qualite` → e-mail ou Slack (notifiers Airflow) |
| CPU et mémoire non mesurés : le coût est approché par la durée et le nombre de requêtes | `docker stats` relevé à chaque run, ou exporteur Prometheus + Grafana |
| Une seule machine (8 Go de RAM) : Airflow, bases et tableau de bord partagent les ressources | Bases managées, Airflow sur un serveur dédié, tableau de bord conteneurisé |
| Logs non purgés automatiquement | Rotation des logs Airflow (tâche de maintenance mensuelle) |
| Collecte complète à chaque run (≈ 60 % de publications déjà connues le 15/10) | Collecte incrémentale (depuis la dernière date collectée) |
| Pas de chiffrement TLS entre conteneurs (réseau Docker interne, port de l'entrepôt limité à la machine) | TLS PostgreSQL dès que l'entrepôt quitte la machine locale |
