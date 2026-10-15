"""Indicateurs de performance (KPI) du pipeline et alertes associées.

Source unique des définitions : la tâche de contrôle du DAG et le tableau de bord appellent les
mêmes fonctions, donc affichent les mêmes chiffres. Les KPI d'un lot sont calculés depuis
l'entrepôt (lecture seule suffisante) :

- **précision** : taux d'entrées valides, de doublons, de nouveautés, d'images valides,
  couverture des labels, équilibre des classes, sources extraites ;
- **rapidité** : durée du run et de chaque tâche, fraîcheur des publications ;
- **fiabilité** : tâches en échec, taux de succès ;
- **coût** : requêtes HTTP par source, crédits NewsData consommés dans la journée, volume stocké.

Les seuils d'alerte sont réglables (``KPI_*`` dans ``.env``). Gravité ``critique`` : le lot est
incomplet ou inexploitable (le contrôle met le run en échec) ; ``avertissement`` : à surveiller.
"""

import json
from pathlib import Path

from sqlalchemy import Connection, text

from checkit.config import Settings, get_settings

# Libellés lisibles par un non-spécialiste (alertes, tableau de bord)
NOMS_SOURCES = {"factcheck": "Google Fact Check", "globalvoices": "Global Voices",
                "newsdata": "NewsData.io"}
NOMS_TACHES = {
    "prepare_lot": "Préparation du lot",
    "extract_factcheck": "Extraction Google Fact Check",
    "extract_newsdata": "Extraction NewsData.io",
    "extract_globalvoices": "Extraction Global Voices",
    "transform": "Nettoyage et contrôle",
    "load_staging": "Chargement (transit)",
    "merge_publications": "Chargement (tables finales)",
    "controle_qualite": "Contrôle qualité",
}


def nom_source(source: str) -> str:
    return NOMS_SOURCES.get(source, source)


def nom_tache(task_id: str) -> str:
    return NOMS_TACHES.get(task_id, task_id)


LOT = """
SELECT lot_id, date_collecte, nb_entrees, nb_rejets, nb_publications, rapport,
       (SELECT array_agg(source_id ORDER BY source_id) FROM sources) AS sources_attendues,
       (SELECT count(*) FROM publications p WHERE p.lot_id = l.lot_id) AS nouvelles_publications
FROM lots_extraction l WHERE lot_id = :lot
"""

# Une ligne par tâche du lot : statut et résultat de sa dernière exécution (une relance peut
# réparer un échec), durée de sa première (une relance ne mesure plus le run d'origine)
TACHES = """
SELECT task_id,
       (array_agg(statut ORDER BY fin DESC))[1] AS statut,
       (array_agg(details ORDER BY fin DESC))[1] AS details,
       (array_agg(debut ORDER BY fin))[1] AS debut,
       (array_agg(fin ORDER BY fin))[1] AS fin,
       (array_agg(extract(epoch FROM fin - debut)::float ORDER BY fin))[1] AS duree_s
FROM metriques_taches WHERE lot_id = :lot
  AND task_id <> 'controle_qualite'  -- le contrôle évalue le pipeline, pas lui-même
GROUP BY task_id
"""

# Médiane des durées réussies de chaque tâche, hors lot évalué
MEDIANES = """
SELECT task_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM fin - debut))
       AS mediane_s, count(*) AS n
FROM metriques_taches WHERE statut = 'succes' AND lot_id IS DISTINCT FROM :lot
GROUP BY task_id
"""

FRAICHEUR = """
SELECT source_id, percentile_cont(0.5) WITHIN GROUP (
           ORDER BY extract(epoch FROM collecte_le - date_publication) / 3600) AS heures
FROM publications WHERE lot_id = :lot GROUP BY source_id ORDER BY source_id
"""

# Crédits NewsData : une requête vers l'API = un crédit, quota remis à zéro chaque jour
CREDITS_NEWSDATA_JOUR = """
SELECT coalesce(sum((details->'requetes_par_domaine'->>'newsdata.io')::int), 0)
FROM metriques_taches
WHERE task_id = 'extract_newsdata' AND fin::date = (
    SELECT fin::date FROM metriques_taches
    WHERE lot_id = :lot AND task_id = 'extract_newsdata' ORDER BY fin DESC LIMIT 1)
"""


def _ratio(num: float | None, den: float | None) -> float | None:
    return round(num / den, 4) if num is not None and den else None


def _taille_mo(path: Path) -> float:
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0
    return round(total / 1e6, 1)


def kpis_lot(conn: Connection, lot_id: str, settings: Settings | None = None) -> dict:
    """KPI du lot ``lot_id`` (dictionnaire plat, sérialisable en JSON)."""
    settings = settings or get_settings()
    lot = conn.execute(text(LOT), {"lot": lot_id}).mappings().one_or_none()
    if lot is None:
        raise LookupError(f"Lot {lot_id} absent de l'entrepôt")
    rapport = lot["rapport"]

    # --- précision ---
    doublons = sum(n for motif, n in rapport["rejets"].items() if motif.startswith("doublon"))
    images_proposees = lot["nb_publications"] - rapport["images_rejetees"].get("pas d'image", 0)
    labels = {k: v for k, v in rapport["labels"].items() if k != "aucun"}
    desinformation = labels.get("faux", 0) + labels.get("trompeur", 0)
    binaires = desinformation + labels.get("vrai", 0)
    sources = sorted(rapport["entrees"])

    # --- rapidité, fiabilité, coût (tâches du DAG ; absentes pour un lot chargé hors Airflow) ---
    taches = [dict(t) for t in conn.execute(text(TACHES), {"lot": lot_id}).mappings()]
    echecs = sorted(t["task_id"] for t in taches if t["statut"] == "echec")
    requetes = {t["task_id"].removeprefix("extract_"): t["details"]["requetes_http"]
                for t in taches
                if t["task_id"].startswith("extract_") and "requetes_http" in (t["details"] or {})}

    return {
        "lot_id": lot_id,
        "date_collecte": lot["date_collecte"].isoformat(),
        # précision
        "sources_attendues": len(lot["sources_attendues"]),
        "sources_extraites": len(sources),
        "sources": sources,
        "sources_manquantes": sorted(set(lot["sources_attendues"]) - set(sources)),
        "entrees": lot["nb_entrees"],
        "publications": lot["nb_publications"],
        "nouvelles_publications": lot["nouvelles_publications"],
        "rejets": lot["nb_rejets"] - doublons,
        "doublons": doublons,
        "taux_valides": _ratio(lot["nb_publications"], lot["nb_entrees"]),
        "taux_doublons": _ratio(doublons, lot["nb_entrees"]),
        # part des publications jamais vues dans un lot précédent (suivi, sans alerte)
        "taux_nouveautes": _ratio(lot["nouvelles_publications"], lot["nb_publications"]),
        "images_proposees": images_proposees,
        "images_valides": rapport["images_valides"],
        "taux_images_valides": _ratio(rapport["images_valides"], images_proposees),
        "labels": labels,
        "couverture_labels": _ratio(sum(labels.values()), lot["nb_publications"]),
        "part_classe_minoritaire": _ratio(min(desinformation, binaires - desinformation),
                                          binaires),
        # rapidité
        "duree_run_s": round((max(t["fin"] for t in taches) - min(t["debut"] for t in taches))
                             .total_seconds()) if taches else None,
        "durees_taches_s": {t["task_id"]: round(t["duree_s"], 1) for t in taches},
        "fraicheur_h": {r.source_id: round(r.heures, 1)
                        for r in conn.execute(text(FRAICHEUR), {"lot": lot_id})},
        # fiabilité
        "taches_en_echec": echecs,
        "taux_succes_taches": _ratio(len(taches) - len(echecs), len(taches)),
        # coût
        "requetes_http": requetes,
        "credits_newsdata_jour": conn.execute(text(CREDITS_NEWSDATA_JOUR),
                                              {"lot": lot_id}).scalar_one() or None,
        "volume_base_mo": round(conn.execute(text(
            "SELECT pg_database_size(current_database())")).scalar_one() / 1e6, 1),
        "volume_images_mo": _taille_mo(settings.images_dir),
    }


def medianes_durees(conn: Connection, lot_id: str) -> dict[str, tuple[float, int]]:
    """Médiane historique (s) et nombre de mesures des durées réussies de chaque tâche."""
    return {r.task_id: (r.mediane_s, r.n)
            for r in conn.execute(text(MEDIANES), {"lot": lot_id})}


def alerte(kpi: str, valeur, seuil, gravite: str, message: str) -> dict:
    return {"kpi": kpi, "valeur": valeur, "seuil": seuil, "gravite": gravite, "message": message}


def evalue_alertes(kpis: dict, medianes: dict[str, tuple[float, int]],
                   settings: Settings | None = None) -> list[dict]:
    """Alertes déclenchées par les KPI d'un lot, rédigées pour un lecteur non technique."""
    s = settings or get_settings()
    alertes = []
    if kpis["sources_extraites"] < kpis["sources_attendues"]:
        alertes.append(alerte(
            "sources_extraites", kpis["sources_extraites"], kpis["sources_attendues"], "critique",
            f"Lot incomplet : {kpis['sources_extraites']} source(s) sur "
            f"{kpis['sources_attendues']}, il manque "
            f"{', '.join(map(nom_source, kpis['sources_manquantes']))}"))
    if kpis["taches_en_echec"]:
        alertes.append(alerte(
            "taches_en_echec", len(kpis["taches_en_echec"]), 0, "critique",
            f"Étape(s) en échec : {', '.join(map(nom_tache, kpis['taches_en_echec']))}"))
    if kpis["taux_valides"] is not None and kpis["taux_valides"] < s.kpi_taux_valides_min:
        alertes.append(alerte(
            "taux_valides", kpis["taux_valides"], s.kpi_taux_valides_min, "critique",
            f"Seulement {kpis['taux_valides']:.0%} des données collectées sont exploitables "
            f"(minimum {s.kpi_taux_valides_min:.0%})"))
    if kpis["taux_doublons"] is not None and kpis["taux_doublons"] > s.kpi_taux_doublons_max:
        alertes.append(alerte(
            "taux_doublons", kpis["taux_doublons"], s.kpi_taux_doublons_max, "avertissement",
            f"{kpis['taux_doublons']:.0%} de doublons : les sources renvoient peu de nouveautés"))
    if (kpis["taux_images_valides"] is not None
            and kpis["taux_images_valides"] < s.kpi_taux_images_valides_min):
        alertes.append(alerte(
            "taux_images_valides", kpis["taux_images_valides"], s.kpi_taux_images_valides_min,
            "avertissement",
            f"Seulement {kpis['taux_images_valides']:.0%} des images proposées sont exploitables"))
    part = kpis["part_classe_minoritaire"]
    if part is not None and part < s.kpi_part_classe_min:
        alertes.append(alerte(
            "part_classe_minoritaire", part, s.kpi_part_classe_min, "avertissement",
            f"Classes déséquilibrées : la classe minoritaire ne représente que {part:.0%} "
            "des exemples labellisés"))
    for task_id, duree in kpis["durees_taches_s"].items():
        mediane, n = medianes.get(task_id, (None, 0))
        if (n >= 3 and mediane and duree > s.kpi_duree_facteur_max * mediane
                and duree - mediane > s.kpi_duree_ecart_min_s):  # pas pour 0 s → 2 s
            alertes.append(alerte(
                f"duree:{task_id}", duree, round(s.kpi_duree_facteur_max * mediane, 1),
                "avertissement",
                f"{nom_tache(task_id)} a duré {duree:.0f} s, plus de "
                f"{s.kpi_duree_facteur_max:g} fois sa durée habituelle ({mediane:.0f} s)"))
    credits = kpis["credits_newsdata_jour"]
    if credits and credits > s.kpi_quota_newsdata_max * s.newsdata_credits_jour:
        alertes.append(alerte(
            "credits_newsdata_jour", credits, s.newsdata_credits_jour, "avertissement",
            f"Quota NewsData du jour presque épuisé : {credits} crédits sur "
            f"{s.newsdata_credits_jour}"))
    return alertes


UPSERT_KPI = """
INSERT INTO kpi_lots (lot_id, dag_run_id, kpis, nb_critiques, nb_avertissements)
VALUES (:lot, :dag_run_id, CAST(:kpis AS jsonb), :nb_critiques, :nb_avertissements)
ON CONFLICT (lot_id) DO UPDATE SET
    dag_run_id = EXCLUDED.dag_run_id, calcule_le = now(), kpis = EXCLUDED.kpis,
    nb_critiques = EXCLUDED.nb_critiques, nb_avertissements = EXCLUDED.nb_avertissements
"""

INSERT_ALERTE = """
INSERT INTO alertes (lot_id, dag_run_id, kpi, valeur, seuil, gravite, message)
VALUES (:lot, :dag_run_id, :kpi, :valeur, :seuil, :gravite, :message)
"""


def enregistre_controle(conn: Connection, lot_id: str | None, dag_run_id: str | None,
                        kpis: dict | None, alertes: list[dict]) -> None:
    """Enregistre les KPI et les alertes d'un lot ; un nouveau contrôle remplace le précédent."""
    nb_critiques = sum(a["gravite"] == "critique" for a in alertes)
    if lot_id:
        conn.execute(text("DELETE FROM alertes WHERE lot_id = :lot"), {"lot": lot_id})
    if kpis is not None:
        conn.execute(text(UPSERT_KPI), {
            "lot": lot_id, "dag_run_id": dag_run_id,
            "kpis": json.dumps(kpis, ensure_ascii=False, default=str),
            "nb_critiques": nb_critiques, "nb_avertissements": len(alertes) - nb_critiques})
    for a in alertes:
        conn.execute(text(INSERT_ALERTE), {"lot": lot_id, "dag_run_id": dag_run_id} | a)
