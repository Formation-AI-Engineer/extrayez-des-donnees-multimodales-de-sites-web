# Mission — Étape 5 : Évaluez et visualisez les performances

## Énoncé
Définir des **indicateurs de performance (KPI)** pour évaluer l'efficacité du pipeline (**précision
des données, rapidité, coût**). Créer un **tableau de bord** pour les visualiser et un **plan de
monitoring** pour suivre le pipeline en production.

- **Prérequis** : pipeline ETL finalisé (étape 4).
- **Livrable L6** : **tableau de bord KPI de l'ETL** (.py/.ipynb) — ex. % de données valides, temps d'exécution.
- **Livrable L7** : **plan de monitoring** (Markdown/PDF) — logs, alertes, fréquences de vérification.
- **Recommandations** : mesurer **précision** (% d'entrées valides), **rapidité** (temps par tâche),
  **coût** (ressources) ; librairies graphiques recommandées par Streamlit ; inclure **seuils d'alerte**,
  **gestion des erreurs**, **fréquence des vérifications**.
- **Vigilance** : tableau de bord **lisible par un public non technique** ; plan de monitoring
  **cohérent avec les automatisations**.
- **Outils / ressources** : Streamlit, doc Streamlit, *Streamlit : vos premiers pas*.

## KPI proposés
| Famille | KPI | Calcul | Seuil d'alerte (à calibrer) |
|---------|-----|--------|------------------------------|
| Précision / qualité | Taux d'entrées valides | valides / extraites | < 70 % |
| | Taux d'images exploitables | images valides / publications | < 80 % |
| | Couverture des labels | publications labellisées / total | suivi |
| | Taux de doublons | doublons / extraites | > 30 % |
| | Équilibre des classes | répartition `vrai` / `faux` / … | une classe < 10 % |
| Rapidité | Durée du run et par tâche | fin − début (Airflow / `task_metrics`) | > 2× médiane |
| | Débit | publications / minute | suivi |
| | Fraîcheur | collecte − publication (médiane) | > 48 h |
| Fiabilité | Taux de succès des runs / tâches | runs réussis / total | échec 2 runs consécutifs |
| | Erreurs par source | HTTP 4xx/5xx, timeouts | > 10 % des requêtes |
| Coût | Quota API consommé | crédits utilisés / quota | > 80 % du quota |
| | Volume stocké | taille `data/images` + base | croissance anormale |
| | Ressources | CPU / RAM / durée × ressources | suivi |

## Tableau de bord (Streamlit)
- Lecture seule via le rôle **`checkit_reader`**.
- Haut de page : **tuiles** (publications collectées, % valides, dernier run, statut) en langage simple.
- Évolution par run (courbes), comparaison par source (barres), durée par tâche, répartition des labels,
  échantillon de publications (texte + vignette) pour **montrer** le multimodal pendant la démo.

## Plan de monitoring (L7 — trame)
1. **Ce qu'on surveille** : KPI ci-dessus + santé des services (healthchecks Docker, scheduler).
2. **Où** : logs Airflow par tâche, `logs/checkit.log`, tables `pipeline_runs` / `task_metrics`, tableau de bord.
3. **Alertes** : seuils, canal (callback `on_failure_callback` → e-mail / Slack / log), destinataire.
4. **Fréquences** : à chaque run (contrôles automatiques dans le DAG), quotidien (revue du dashboard),
   hebdomadaire (dérive des sources, structure HTML/API modifiée, équilibre des classes), mensuel (CGU, quotas, coûts).
5. **Gestion des erreurs** : retries, isolement des sources, reprise idempotente, procédure de relance.
6. **Cohérence** avec les automatisations du DAG (chaque alerte correspond à un mécanisme réel).

## Tâches
- [x] Collecte des métriques : `metriques_taches` (étape 4, callbacks) + requêtes HTTP par domaine
  dans le résultat des extractions ; `checkit/kpi.py` : `kpis_lot()` (précision, rapidité,
  fiabilité, coût) et `evalue_alertes()` (seuils `KPI_*` du `.env`, messages en langage simple).
  `pipeline_runs` non créée : dérivable de `metriques_taches`
- [x] Tâche `controle_qualite` (au lieu de `compute_kpis`) : dernière du DAG, `all_done`, sans
  nouvelle tentative ; KPI → `kpi_lots`, alertes → `alertes` ; **échoue en cas d'alerte critique**
  (source manquante, tâche en échec, données inexploitables, lot non chargé) → run en échec.
  Historique recalculé pour les 3 lots : le lot de l'échec contrôlé lève 2 alertes critiques
- [x] `dashboard/app.py` (Streamlit + Plotly), rôle `checkit_reader` : verdict du lot (icône +
  libellé), 5 chiffres-clés, alertes en phrases, évolution par lot, sources, verdicts, durées par
  étape, fraîcheur, coût (requêtes, quota NewsData, volumes), exemples texte + image, définitions.
  Une couleur fixe par source (palette validée daltonisme). Captures : `docs/captures/etape5/`
- [x] Plan de monitoring [`docs/plan_monitoring.md`](plan_monitoring.md) : périmètre, ce qu'on
  surveille, où, KPI et seuils (calibrés sur les lots du 07 au 15/10), mécanismes automatiques,
  fréquences (run / jour / semaine / mois), procédures d'incident, retour d'expérience (incidents
  des 14 et 15/10), limites et évolutions ; export PDF au packaging
