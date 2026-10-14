"""Suivi des tâches du DAG dans ``metriques_taches`` (durée, statut, volumes) : KPI de l'étape 5.

``enregistre_metrique`` sert de *callback* Airflow (``on_success_callback`` /
``on_failure_callback``) : il lit le contexte de la tâche et n'importe rien d'Airflow. Une erreur
d'enregistrement est consignée sans faire échouer la tâche suivie.
"""

import json
from datetime import UTC, datetime

from sqlalchemy import text

from checkit.load.warehouse import get_engine
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

INSERT_METRIQUE = """
INSERT INTO metriques_taches (dag_id, dag_run_id, task_id, lot_id, debut, fin, statut,
    nb_entrees, nb_sorties, details)
VALUES (:dag_id, :dag_run_id, :task_id, :lot_id, :debut, :fin, :statut, :nb_entrees,
    :nb_sorties, CAST(:details AS jsonb))
"""

# Clé du résultat d'une tâche → volume entrant / sortant
ENTREES = ("entrees", "stg_publications")
SORTIES = ("elements", "publications", "publications_inserees")


def metrique(context: dict, statut: str) -> dict:
    """Ligne de ``metriques_taches`` déduite du contexte d'une tâche Airflow."""
    ti = context["ti"]
    resultat = ti.xcom_pull(task_ids=ti.task_id) if statut == "succes" else None
    resultat = resultat if isinstance(resultat, dict) else {}
    exception = context.get("exception")
    details = resultat | ({"erreur": repr(exception)} if exception else {})
    return {
        "dag_id": ti.dag_id, "dag_run_id": ti.run_id, "task_id": ti.task_id,
        "lot_id": resultat.get("run_id") or ti.xcom_pull(task_ids="prepare_lot"),
        "debut": ti.start_date or datetime.now(UTC), "fin": datetime.now(UTC),
        "statut": statut,
        "nb_entrees": next((resultat[k] for k in ENTREES if k in resultat), None),
        "nb_sorties": next((resultat[k] for k in SORTIES if k in resultat), None),
        "details": json.dumps(details, ensure_ascii=False, default=str),
    }


def enregistre_metrique(context: dict, statut: str = "succes") -> None:
    try:
        ligne = metrique(context, statut)
        with get_engine("etl").begin() as conn:
            conn.execute(text(INSERT_METRIQUE), ligne)
    except Exception:  # noqa: BLE001 — le suivi ne doit pas faire échouer la tâche suivie
        logger.exception("métrique de tâche non enregistrée")


def enregistre_echec(context: dict) -> None:
    enregistre_metrique(context, "echec")
