"""DAG de vérification de l'environnement (étape 0) — déclenchement manuel uniquement.

Vérifie que les tâches Airflow importent le paquet `checkit` et joignent l'entrepôt PostgreSQL
avec chacun des deux rôles (écriture / lecture seule).
"""

from datetime import datetime

from airflow.providers.standard.operators.python import PythonOperator
from airflow.sdk import DAG


def check_package() -> str:
    from checkit import __version__
    from checkit.config import get_settings
    from checkit.logging_utils import get_logger

    logger = get_logger("smoke_test")
    settings = get_settings()
    logger.info("checkit %s — données dans %s", __version__, settings.data_path)
    settings.raw_dir.mkdir(parents=True, exist_ok=True)
    return __version__


def check_warehouse(role: str) -> str:
    from sqlalchemy import create_engine, text

    from checkit.config import get_settings

    engine = create_engine(get_settings().warehouse_url(role))
    with engine.connect() as conn:
        user = conn.execute(text("select current_user")).scalar_one()
        can_create = conn.execute(
            text("select has_schema_privilege(current_user, 'checkit', 'CREATE')")
        ).scalar_one()
    print(f"rôle {role} connecté en tant que {user} — CREATE sur schéma checkit : {can_create}")
    expected = role == "etl"
    if can_create != expected:
        raise RuntimeError(f"Droits inattendus pour le rôle {role} (CREATE={can_create})")
    return user


with DAG(
    dag_id="checkit_smoke_test",
    description="Vérifie l'import du paquet checkit et l'accès à l'entrepôt (rôles etl / reader)",
    start_date=datetime(2026, 10, 1),
    schedule=None,
    catchup=False,
    tags=["checkit", "setup"],
) as dag:
    package = PythonOperator(task_id="check_package", python_callable=check_package)
    warehouse_etl = PythonOperator(
        task_id="check_warehouse_etl", python_callable=check_warehouse, op_args=["etl"]
    )
    warehouse_reader = PythonOperator(
        task_id="check_warehouse_reader", python_callable=check_warehouse, op_args=["reader"]
    )

    package >> [warehouse_etl, warehouse_reader]
