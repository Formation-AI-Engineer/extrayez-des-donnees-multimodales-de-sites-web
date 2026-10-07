"""Extracteur Google Fact Check Tools API (endpoint ``claims:search``).

Chaque élément renvoyé est une **allégation** (*claim*) avec un ou plusieurs avis de fact-checkers
(*claimReview* : éditeur, URL de l'article, verdict textuel, date). On ne garde que ces
**métadonnées** : les pages des fact-checkers ne sont jamais ouvertes (leurs CGU l'interdisent,
cf. rapport L1), il n'y a donc pas d'image pour cette source.

Découpage : connexion (``_search``, une page de résultats) → parsing (``_claim_key``,
dédoublonnage) → sauvegarde (``write_jsonl``).
"""

import math
from pathlib import Path

from checkit.config import Settings, get_settings, split_csv
from checkit.extract.http import HttpClient
from checkit.extract.storage import envelope, new_run_id, write_jsonl
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

SOURCE = "factcheck"
API_URL = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
PAGE_SIZE = 50


def _search(client: HttpClient, query: str, language: str, page_size: int,
            page_token: str | None = None) -> dict:
    """Une page de résultats ; lève une ``HTTPError`` sur 4xx (clé invalide, quota…)."""
    params = {"query": query, "languageCode": language, "pageSize": page_size}
    if page_token:
        params["pageToken"] = page_token
    headers = {"X-Goog-Api-Key": client.settings.google_factcheck_api_key}
    # API officielle à clé : ses CGU font foi, pas le robots.txt (cf. http.py)
    response = client.get(API_URL, params=params, headers=headers, respect_robots=False)
    response.raise_for_status()
    return response.json()


def _claim_key(claim: dict) -> str:
    """Identifiant d'une allégation : l'URL de son premier avis, à défaut son texte.

    Une même allégation peut remonter pour plusieurs requêtes (« vaccin » et « santé ») : on ne
    la garde qu'une fois.
    """
    reviews = claim.get("claimReview") or [{}]
    return reviews[0].get("url") or claim.get("text", "")


def extract(settings: Settings | None = None, max_items: int | None = None,
            run_id: str | None = None, client: HttpClient | None = None) -> Path:
    """Interroge l'API pour chaque couple (requête, langue) et écrit le JSONL brut.

    ``max_items`` (par défaut ``MAX_ITEMS_PER_SOURCE``) est réparti équitablement entre les
    couples, pour ne pas remplir tout le quota avec la première requête.
    """
    settings = settings or get_settings()
    if not settings.google_factcheck_api_key:
        raise RuntimeError("GOOGLE_FACTCHECK_API_KEY manquante dans .env")
    client = client or HttpClient(settings)
    run_id = run_id or new_run_id()
    max_items = max_items or settings.max_items_per_source

    pairs = [(q, lang) for q in split_csv(settings.factcheck_queries)
             for lang in split_csv(settings.factcheck_languages)]
    per_pair = math.ceil(max_items / len(pairs))

    items: list[dict] = []
    seen: set[str] = set()
    for query, language in pairs:
        kept, page_token = 0, None
        while kept < per_pair and len(items) < max_items:
            page = _search(client, query, language, min(PAGE_SIZE, per_pair - kept), page_token)
            for claim in page.get("claims", []):
                key = _claim_key(claim)
                if key in seen or kept >= per_pair or len(items) >= max_items:
                    continue
                seen.add(key)
                items.append(envelope(SOURCE, run_id, claim,
                                      context={"query": query, "language": language}))
                kept += 1
            page_token = page.get("nextPageToken")
            if not page_token:  # plus de résultats pour ce couple
                break
        logger.info("%s : « %s » (%s) → %d allégations", SOURCE, query, language, kept)

    logger.info("%s : %d allégations, %d requêtes HTTP", SOURCE, len(items), client.request_count)
    return write_jsonl(SOURCE, run_id, items, settings)
