"""Lecture des JSONL bruts et mapping de chaque source vers le schéma commun (``schema.py``).

Le mapping **renomme et sélectionne** : il ne nettoie pas (c'est le rôle de ``clean.py``). Une
fonction par source, car chaque API a sa structure ; ``mapper_source`` choisit la bonne d'après le
champ ``source`` de l'enveloppe.
"""

import hashlib
from collections.abc import Callable
from urllib.parse import urlparse

from checkit.config import Settings, get_settings
from checkit.extract.storage import read_jsonl
from checkit.logging_utils import get_logger
from checkit.transform.schema import empty_row

logger = get_logger(__name__)

SOURCE_TYPES = {"factcheck": "fact_check", "newsdata": "presse", "globalvoices": "media_citoyen"}


# --- lecture ---------------------------------------------------------------------------------
def latest_run_id(settings: Settings | None = None) -> str:
    """Identifiant du lot le plus récent présent dans ``data/raw/`` (toutes sources)."""
    settings = settings or get_settings()
    runs = sorted(p.stem for p in settings.raw_dir.glob("*/*.jsonl"))
    if not runs:
        raise FileNotFoundError(f"Aucun fichier brut dans {settings.raw_dir}")
    return runs[-1]


def lire_brut(run_id: str, settings: Settings | None = None) -> list[dict]:
    """Toutes les enveloppes du lot ``run_id``, toutes sources confondues."""
    settings = settings or get_settings()
    files = sorted(settings.raw_dir.glob(f"*/{run_id}.jsonl"))
    if not files:
        raise FileNotFoundError(f"Aucun fichier brut pour le lot {run_id}")
    items: list[dict] = []
    for path in files:
        source_items = read_jsonl(path)
        logger.info("lecture : %s → %d éléments", path.relative_to(settings.data_path),
                    len(source_items))
        items.extend(source_items)
    return items


# --- utilitaires -----------------------------------------------------------------------------
def publication_id(source: str, url: str | None) -> str | None:
    """Identifiant stable : même source et même URL → même identifiant, à chaque exécution."""
    if not url:
        return None
    return hashlib.sha256(f"{source}|{url}".encode()).hexdigest()[:16]


def domaine(url: str | None) -> str | None:
    if not url:
        return None
    host = urlparse(url).netloc.lower()
    return host.removeprefix("www.") or None


def _image_fields(image: dict | None) -> dict:
    """Champs ``image_*`` à partir du résultat de contrôle de l'extraction."""
    if not image or not image.get("url"):
        return {"image_statut": "absente"}
    if image.get("stored_path"):
        statut = "stockee"
    elif image.get("valid"):
        statut = "controlee"
    elif (image.get("error") or "").startswith("non téléchargée"):
        statut = "non_telechargee"
    else:
        statut = "invalide"
    return {
        "image_url": image["url"],
        "image_path": image.get("stored_path"),
        "image_sha256": image.get("sha256"),
        "image_format": image.get("format"),
        "image_largeur": image.get("width"),
        "image_hauteur": image.get("height"),
        "image_licence": image.get("licence"),
        "image_statut": statut,
    }


# --- mapping par source ----------------------------------------------------------------------
def map_factcheck(item: dict) -> dict:
    """Une allégation vérifiée. On retient le **premier** avis (97 % n'en ont qu'un).

    Le titre de l'article de vérification révèle souvent le verdict (« Les textos de Fauci
    relancent de **fausses** allégations ») : il va dans ``verdict_titre``, pas dans le texte.
    """
    claim = item["record"]
    review = (claim.get("claimReview") or [{}])[0]
    return {
        "url": review.get("url"),
        "titre": claim.get("text"),
        "langue": review.get("languageCode") or item.get("context", {}).get("language"),
        "date_publication": claim.get("claimDate") or review.get("reviewDate"),
        "auteur": claim.get("claimant"),
        "verdict_original": review.get("textualRating"),
        "verdict_titre": review.get("title"),
        "verificateur": (review.get("publisher") or {}).get("name"),
        "url_verification": review.get("url"),
        "date_verification": review.get("reviewDate"),
    }


def map_newsdata(item: dict) -> dict:
    """Un article de presse. ``content`` est masqué sur l'offre gratuite : on prend la
    description."""
    article = item["record"]
    return {
        "url": article.get("link"),
        "titre": article.get("title"),
        "contenu": article.get("description"),
        "langue": article.get("language"),
        "date_publication": article.get("pubDate"),  # pubDateTZ = "UTC"
        "auteur": ", ".join(article.get("creator") or []) or None,
        "editeur": article.get("source_name"),
        **_image_fields(item.get("image")),
    }


def map_globalvoices(item: dict) -> dict:
    """Un article Global Voices : texte complet (HTML), auteur et licence lus à l'extraction."""
    post, context = item["record"], item.get("context", {})
    return {
        "url": post.get("link"),
        "titre": (post.get("title") or {}).get("rendered"),
        "contenu": (post.get("content") or {}).get("rendered"),
        "langue": context.get("language"),
        "date_publication": post.get("date_gmt"),
        "auteur": context.get("author"),
        "editeur": "Global Voices",
        "licence_texte": context.get("text_licence"),
        "licence_texte_url": context.get("text_licence_url"),
        **_image_fields(item.get("image")),
    }


MAPPERS: dict[str, Callable[[dict], dict]] = {
    "factcheck": map_factcheck,
    "newsdata": map_newsdata,
    "globalvoices": map_globalvoices,
}


def mapper_source(item: dict) -> dict:
    """Enveloppe brute → ligne du schéma commun (valeurs encore brutes)."""
    source = item["source"]
    row = empty_row()
    row.update(image_statut="absente")
    row.update(MAPPERS[source](item))
    row.update(
        source=source,
        source_type=SOURCE_TYPES[source],
        extraction_run_id=item["run_id"],
        collected_at=item["collected_at"],
        publication_id=publication_id(source, row["url"]),
        domaine=domaine(row["url"]),
    )
    return row

