"""Accès à l'entrepôt : connexion avec le rôle d'écriture, création du schéma, lot à charger.

Les fonctions de chargement reçoivent une **connexion** SQLAlchemy et laissent l'appelant décider
de la transaction (``with get_engine().begin() as conn: ...``) : une étape = une transaction, et les
tests peuvent tout annuler par un ``rollback``.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Connection, Engine, create_engine

from checkit.config import Settings, get_settings
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

SCHEMA = "checkit"
DDL_PATH = Path(__file__).with_name("schema.sql")


def get_engine(role: str = "etl", settings: Settings | None = None) -> Engine:
    """Moteur SQLAlchemy de l'entrepôt pour le rôle ``etl`` (écriture) ou ``reader``."""
    settings = settings or get_settings()
    return create_engine(settings.warehouse_url(role), pool_pre_ping=True)


def cree_schema(conn: Connection) -> None:
    """Crée les tables de l'entrepôt si besoin (DDL idempotent, cf. ``schema.sql``)."""
    conn.exec_driver_sql(DDL_PATH.read_text(encoding="utf-8"))
    logger.info("schéma %s à jour (%s)", SCHEMA, DDL_PATH.name)


def date_collecte(run_id: str) -> datetime:
    """``20261007T155606Z`` → instant de collecte du lot (UTC)."""
    return datetime.strptime(run_id, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def dernier_lot_transforme(settings: Settings | None = None) -> str:
    """Identifiant du lot transformé le plus récent (d'après les rapports de qualité)."""
    settings = settings or get_settings()
    runs = sorted(p.stem for p in (settings.processed_dir / "rapports").glob("*.json"))
    if not runs:
        raise FileNotFoundError(f"Aucun lot transformé dans {settings.processed_dir}")
    return runs[-1]


def lit_rapport(run_id: str, settings: Settings | None = None) -> dict:
    """Rapport de qualité du lot : compteurs et chemins des fichiers exportés."""
    settings = settings or get_settings()
    path = settings.processed_dir / "rapports" / f"{run_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Lot {run_id} non transformé : {path} introuvable")
    return json.loads(path.read_text(encoding="utf-8"))
