"""DAG ETL CheckIt.AI : extraction des 3 sources → transformation → chargement dans l'entrepôt.

    prepare_lot ──► extract_factcheck ────┐
                ├─► extract_newsdata ─────┼──► transform ──► load_staging ──► merge_publications
                └─► extract_globalvoices ─┘                                         │
                                                                     controle_qualite ◄┘

- Chaque tâche est un ``PythonOperator`` qui appelle **une** fonction de ``checkit.orchestration``
  (code métier testé hors d'Airflow) ; seul l'identifiant du lot circule par XCom.
- Les extractions sont indépendantes : l'échec d'une source n'empêche pas la transformation
  (``trigger_rule="all_done"``), qui vérifie qu'au moins ``MIN_SOURCES_EXTRAITES`` sources ont
  produit leur fichier.
- Chargement idempotent (upsert) : relancer une tâche ou un run ne crée pas de doublon.
- Chaque fin de tâche (succès ou échec) est consignée dans ``metriques_taches`` (KPI étape 5).
- ``controle_qualite`` tourne toujours en dernier : il calcule les KPI du lot, enregistre KPI et
  alertes, et **échoue en cas d'alerte critique** (source manquante, tâche en échec, données
  inexploitables) : le run passe alors en échec au lieu de rester vert.
"""

from datetime import datetime, timedelta
from functools import partial

from airflow.providers.standard.operators.python import PythonOperator
from airflow.sdk import DAG

from checkit.load.metrics import enregistre_echec, enregistre_metrique
from checkit.orchestration import (
    EXTRACTORS,
    charge_staging_lot,
    controle_lot,
    extrait,
    fusionne_lot,
    prepare_lot,
    transforme_lot,
)

RUN_ID = "{{ ti.xcom_pull(task_ids='prepare_lot') }}"

default_args = {
    "owner": "checkit",
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "execution_timeout": timedelta(minutes=10),
    "on_success_callback": partial(enregistre_metrique, statut="succes"),
    "on_failure_callback": enregistre_echec,
}

with DAG(
    dag_id="checkit_multimodal_etl",
    description="Extraction multimodale (Google Fact Check, NewsData.io, Global Voices) → "
                "transformation → entrepôt PostgreSQL",
    start_date=datetime(2026, 10, 1),
    schedule="@daily",  # quota NewsData.io (offre gratuite) : un lot par jour
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["checkit", "etl"],
) as dag:
    prepare = PythonOperator(task_id="prepare_lot", python_callable=prepare_lot)

    extractions = [
        PythonOperator(
            task_id=f"extract_{source}",
            python_callable=extrait,
            op_kwargs={"source": source, "run_id": RUN_ID},
            # délais de politesse (Crawl-delay) : Global Voices ≈ 20 min pour 100 articles
            execution_timeout=timedelta(minutes=45),
        )
        for source in EXTRACTORS
    ]

    transform = PythonOperator(
        task_id="transform",
        python_callable=transforme_lot,
        op_kwargs={"run_id": RUN_ID},
        trigger_rule="all_done",  # même si une extraction a échoué
    )

    load_staging = PythonOperator(
        task_id="load_staging", python_callable=charge_staging_lot, op_kwargs={"run_id": RUN_ID})

    merge = PythonOperator(
        task_id="merge_publications", python_callable=fusionne_lot, op_kwargs={"run_id": RUN_ID})

    controle = PythonOperator(
        task_id="controle_qualite",
        python_callable=controle_lot,
        op_kwargs={"run_id": RUN_ID, "dag_run_id": "{{ run_id }}"},
        trigger_rule="all_done",  # même après un échec : c'est lui qui le signale au niveau du run
        retries=0,  # un contrôle relancé donnerait le même verdict
    )

    prepare >> extractions >> transform >> load_staging >> merge >> controle
