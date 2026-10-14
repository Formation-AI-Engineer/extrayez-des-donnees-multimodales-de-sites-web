"""Fonctions appelées par les tâches du DAG Airflow ``checkit_multimodal_etl``.

Chaque fonction enchaîne au plus quelques appels au paquet ``checkit`` et renvoie un petit
dictionnaire (sérialisable en XCom, visible dans l'UI). Elles ne dépendent pas d'Airflow : on les
teste et on les rejoue sans lui. Les tâches se passent l'identifiant du lot (``run_id``), jamais
les données : celles-ci transitent par des fichiers (``data/``) et par l'entrepôt.
"""

from checkit.config import Settings, get_settings
from checkit.extract import factcheck, globalvoices, newsdata
from checkit.extract.http import HttpClient
from checkit.extract.storage import new_run_id
from checkit.load.merge import fusionne
from checkit.load.staging import charge_staging
from checkit.load.warehouse import cree_schema, get_engine
from checkit.logging_utils import get_logger
from checkit.transform.pipeline import transforme

logger = get_logger(__name__)

EXTRACTORS = {
    factcheck.SOURCE: factcheck.extract,
    newsdata.SOURCE: newsdata.extract,
    globalvoices.SOURCE: globalvoices.extract,
}


def prepare_lot() -> str:
    """Crée le schéma de l'entrepôt si besoin et attribue l'identifiant du lot."""
    with get_engine("etl").begin() as conn:
        cree_schema(conn)
    run_id = new_run_id()
    logger.info("nouveau lot %s", run_id)
    return run_id


def extrait(source: str, run_id: str) -> dict:
    """Extrait une source dans le lot ``run_id`` (un fichier JSONL par source).

    Le nombre de requêtes HTTP, par domaine, mesure le coût de l'extraction (quotas d'API).
    """
    client = HttpClient()
    path = EXTRACTORS[source](run_id=run_id, client=client)
    with path.open(encoding="utf-8") as f:
        nb = sum(1 for _ in f)
    return {"source": source, "run_id": run_id, "elements": nb, "fichier": path.name,
            "requetes_http": client.request_count,
            "requetes_par_domaine": dict(client.requests_by_domain)}


def sources_extraites(run_id: str, settings: Settings | None = None) -> list[str]:
    """Sources dont le fichier brut du lot existe (extraction réussie)."""
    settings = settings or get_settings()
    return sorted(p.parent.name for p in settings.raw_dir.glob(f"*/{run_id}.jsonl"))


def transforme_lot(run_id: str, settings: Settings | None = None) -> dict:
    """Transforme le lot si assez de sources ont été extraites (``MIN_SOURCES_EXTRAITES``)."""
    settings = settings or get_settings()
    sources = sources_extraites(run_id, settings)
    if len(sources) < settings.min_sources_extraites:
        raise RuntimeError(f"Lot {run_id} : {len(sources)} source(s) extraite(s) {sources}, "
                           f"minimum {settings.min_sources_extraites}")
    if missing := sorted(set(EXTRACTORS) - set(sources)):
        logger.warning("lot %s transformé sans : %s", run_id, ", ".join(missing))
    rapport = transforme(run_id, settings)
    return {"run_id": run_id, "sources": sources, "entrees": sum(rapport["entrees"].values()),
            "publications": sum(rapport["sorties"].values()),
            "rejets": sum(rapport["rejets"].values()), "images_valides": rapport["images_valides"]}


def charge_staging_lot(run_id: str) -> dict:
    """Copie le lot transformé dans les tables de transit de l'entrepôt."""
    with get_engine("etl").begin() as conn:
        return {"run_id": run_id} | charge_staging(conn, run_id)


def fusionne_lot(run_id: str) -> dict:
    """Fusionne le staging dans les tables de l'entrepôt (upsert, auteur chiffré)."""
    with get_engine("etl").begin() as conn:
        return {"run_id": run_id} | fusionne(conn, run_id)
