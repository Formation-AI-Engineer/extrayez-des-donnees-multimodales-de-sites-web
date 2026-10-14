"""Chargement d'un lot transformé dans les tables de transit (staging).

Les tables ``stg_publications`` et ``stg_rejets`` reprennent telles quelles les colonnes de l'export
Parquet (``checkit/transform/schema.py``) : le passage au modèle normalisé et le chiffrement ont
lieu ensuite, dans la fusion (``merge.py``). Elles sont recréées à chaque lot, **non journalisées**
(données temporaires, rechargeables) et **fermées au rôle lecture seule** : elles contiennent le nom
des auteurs en clair, jusqu'à ce que la fusion les vide.
"""

import pandas as pd
from sqlalchemy import Connection

from checkit.config import Settings, get_settings
from checkit.load.warehouse import SCHEMA, lit_rapport
from checkit.logging_utils import get_logger
from checkit.transform.export import REJET_COLUMNS
from checkit.transform.schema import COLUMNS

logger = get_logger(__name__)

STG_PUBLICATIONS = "stg_publications"
STG_REJETS = "stg_rejets"

# Type pandas de l'export → type PostgreSQL
SQL_TYPES = {
    "string": "text",
    "datetime64[ns, UTC]": "timestamptz",
    "Int64": "bigint",
    "boolean": "boolean",
}


def colonnes_staging() -> dict[str, dict[str, str]]:
    """Colonnes (nom → type SQL) de chaque table de transit."""
    return {
        STG_PUBLICATIONS: {name: SQL_TYPES[col.dtype] for name, col in COLUMNS.items()},
        STG_REJETS: dict.fromkeys(REJET_COLUMNS, "text"),
    }


def _recree(conn: Connection, table: str, columns: dict[str, str], reader: str) -> None:
    quote = conn.dialect.identifier_preparer.quote
    cols = ",\n    ".join(f"{quote(name)} {sql_type}" for name, sql_type in columns.items())
    conn.exec_driver_sql(f"DROP TABLE IF EXISTS {SCHEMA}.{table}")
    conn.exec_driver_sql(f"CREATE UNLOGGED TABLE {SCHEMA}.{table} (\n    {cols}\n)")
    # Les privilèges par défaut du schéma donnent SELECT au rôle lecture seule : on le retire
    conn.exec_driver_sql(f"REVOKE ALL ON {SCHEMA}.{table} FROM {quote(reader)}")


def charge_staging(conn: Connection, run_id: str,
                   settings: Settings | None = None) -> dict[str, int]:
    """Copie les publications et les rejets du lot ``run_id`` dans les tables de transit."""
    settings = settings or get_settings()
    fichiers = lit_rapport(run_id, settings)["fichiers"]
    frames = {
        STG_PUBLICATIONS: pd.read_parquet(settings.data_path / fichiers["publications"]),
        STG_REJETS: pd.read_parquet(settings.data_path / fichiers["rejets"]),
    }

    counts = {}
    for table, columns in colonnes_staging().items():
        df = frames[table].reindex(columns=list(columns))
        _recree(conn, table, columns, settings.warehouse_reader_user)
        df.to_sql(table, conn, schema=SCHEMA, if_exists="append", index=False,
                  method="multi", chunksize=500)
        counts[table] = len(df)
    logger.info("staging du lot %s : %d publications, %d rejets", run_id,
                counts[STG_PUBLICATIONS], counts[STG_REJETS])
    return counts
