"""Export d'un lot transformé : Parquet partitionné par date d'extraction + rapport de qualité.

Arborescence (``data/processed/``) ::

    publications/date_extraction=2026-10-07/20261007T155606Z.parquet
    rejets/date_extraction=2026-10-07/20261007T155606Z.parquet
    rapports/20261007T155606Z.json

Le partitionnement ``clé=valeur`` est lu directement par pandas / pyarrow
(``pd.read_parquet("data/processed/publications")`` ajoute la colonne ``date_extraction``).
Rejouer un lot **remplace** ses fichiers : l'export est idempotent.
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from checkit.config import Settings, get_settings
from checkit.logging_utils import get_logger
from checkit.transform.schema import COLUMNS

logger = get_logger(__name__)

REJET_COLUMNS = ["publication_id", "source", "extraction_run_id", "url", "titre", "motif"]


def date_lot(run_id: str) -> str:
    """``20261007T155606Z`` → ``2026-10-07`` (clé de partition)."""
    return datetime.strptime(run_id, "%Y%m%dT%H%M%SZ").date().isoformat()


def applique_schema(df: pd.DataFrame) -> pd.DataFrame:
    """Colonnes du schéma commun, dans son ordre, avec ses types."""
    out = pd.DataFrame(index=df.index)
    for name, column in COLUMNS.items():
        values = df[name] if name in df else pd.Series(None, index=df.index, dtype="object")
        if column.dtype.startswith("datetime64"):
            out[name] = pd.to_datetime(values, utc=True).astype(column.dtype)
        else:
            out[name] = values.astype(column.dtype)
    return out.reset_index(drop=True)


def _ecrit_parquet(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)


def exporte(df: pd.DataFrame, rejets: pd.DataFrame, rapport: dict, run_id: str,
            settings: Settings | None = None) -> dict[str, str]:
    """Écrit publications, rejets et rapport du lot ; renvoie les chemins (relatifs à data/)."""
    settings = settings or get_settings()
    partition = f"date_extraction={date_lot(run_id)}"
    paths = {
        "publications": settings.processed_dir / "publications" / partition / f"{run_id}.parquet",
        "rejets": settings.processed_dir / "rejets" / partition / f"{run_id}.parquet",
        "rapport": settings.processed_dir / "rapports" / f"{run_id}.json",
    }
    fichiers = {k: str(p.relative_to(settings.data_path)) for k, p in paths.items()}

    _ecrit_parquet(applique_schema(df), paths["publications"])
    rejets = rejets.reindex(columns=REJET_COLUMNS).astype("string")
    _ecrit_parquet(rejets.reset_index(drop=True), paths["rejets"])

    paths["rapport"].parent.mkdir(parents=True, exist_ok=True)
    paths["rapport"].write_text(
        json.dumps(rapport | {"fichiers": fichiers}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    logger.info("export : %d publications, %d rejets → %s", len(df), len(rejets),
                paths["publications"].parent)
    return fichiers
