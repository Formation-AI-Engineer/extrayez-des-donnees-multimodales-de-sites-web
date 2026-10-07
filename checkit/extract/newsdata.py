"""Extracteur NewsData.io (endpoint ``/api/1/latest``).

Articles d'actualité de médias, filtrés par **catégorie** (pour écarter le bruit : sport,
promotions…) et par **langue**. Pas de label de véracité : la classe « vrai » est attribuée par
proxy à l'étape 3. Sur l'offre gratuite, ``content`` est masqué : on garde titre et description.

L'image (``image_url``) est **contrôlée mais pas stockée** : les CGU de NewsData ne donnent aucun
droit sur les contenus des médias (cf. rapport L1). Le résultat du contrôle va dans ``image``.

Quota : chaque page de résultats (10 articles sur l'offre gratuite) coûte **un crédit** ; le
nombre de crédits consommés est journalisé.
"""

import math
from pathlib import Path

from checkit.config import Settings, get_settings, split_csv
from checkit.extract.http import HttpClient
from checkit.extract.images import check_image
from checkit.extract.storage import envelope, new_run_id, write_jsonl
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

SOURCE = "newsdata"
API_URL = "https://newsdata.io/api/1/latest"


def _latest(client: HttpClient, language: str, categories: str,
            page: str | None = None) -> dict:
    """Une page de résultats ; lève une ``HTTPError`` sur 4xx (clé invalide, paramètre…)."""
    params = {"language": language, "category": categories, "removeduplicate": 1}
    if page:
        params["page"] = page
    headers = {"X-ACCESS-KEY": client.settings.newsdata_api_key}
    # API officielle à clé : ses CGU font foi, pas le robots.txt (cf. http.py)
    response = client.get(API_URL, params=params, headers=headers, respect_robots=False)
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "success":  # erreur signalée dans le corps de la réponse
        raise RuntimeError(f"NewsData : {payload.get('results')}")
    return payload


def extract(settings: Settings | None = None, max_items: int | None = None,
            run_id: str | None = None, client: HttpClient | None = None) -> Path:
    """Récupère les derniers articles pour chaque langue et écrit le JSONL brut.

    ``max_items`` (par défaut ``MAX_ITEMS_PER_SOURCE``) est réparti équitablement entre les
    langues.
    """
    settings = settings or get_settings()
    if not settings.newsdata_api_key:
        raise RuntimeError("NEWSDATA_API_KEY manquante dans .env")
    client = client or HttpClient(settings)
    run_id = run_id or new_run_id()
    max_items = max_items or settings.max_items_per_source

    languages = split_csv(settings.newsdata_languages)
    categories = ",".join(split_csv(settings.newsdata_categories))
    per_language = math.ceil(max_items / len(languages))

    items: list[dict] = []
    seen: set[str] = set()
    credits = 0
    for language in languages:
        kept, page = 0, None
        while kept < per_language and len(items) < max_items:
            payload = _latest(client, language, categories, page)
            credits += 1
            for article in payload.get("results", []):
                article_id = article.get("article_id")
                if article_id in seen or kept >= per_language or len(items) >= max_items:
                    continue
                seen.add(article_id)
                image = check_image(client, article.get("image_url"), store=False,
                                    settings=settings)
                items.append(envelope(SOURCE, run_id, article, image=image,
                                      context={"language": language, "categories": categories}))
                kept += 1
            page = payload.get("nextPage")
            if not page:
                break
        logger.info("%s : %s → %d articles", SOURCE, language, kept)

    valid = sum(item["image"]["valid"] for item in items)
    logger.info("%s : %d articles (%d images valides), %d crédits consommés", SOURCE,
                len(items), valid, credits)
    return write_jsonl(SOURCE, run_id, items, settings)
