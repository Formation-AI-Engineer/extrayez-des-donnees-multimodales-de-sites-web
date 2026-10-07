"""Extracteur Global Voices (API REST WordPress ``/wp-json/wp/v2/posts``).

Les articles de Global Voices sont publiés sous **Creative Commons BY 3.0** : texte complet
réutilisable à condition de citer **l'auteur**, de lier **l'article original** et **la licence**
(politique d'attribution du site). L'API ne donne pas le nom de l'auteur (``/users`` est protégé,
et sur le site français l'auteur WordPress est le traducteur) : on le lit dans la balise
``<meta name="author">`` de la page de l'article.

Les **photos de tiers** gardent leur propre licence, indiquée dans la légende
(``wp-caption-text``). La première image de l'article n'est téléchargée et stockée que si sa
légende indique une licence libre (CC, domaine public) ; sinon elle est seulement décrite.

Le ``robots.txt`` du site demande ``Crawl-delay: 10`` : une page d'article toutes les 10 s.

Découpage : connexion (``_posts``, ``_author``) → parsing (``first_image``, ``image_licence``)
→ sauvegarde (``write_jsonl`` + ``data/images/``).
"""

import math
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from checkit.config import Settings, get_settings, split_csv
from checkit.extract.http import HttpClient, RetryableHTTPError, RobotsDisallowedError
from checkit.extract.images import check_image, empty_result
from checkit.extract.storage import envelope, new_run_id, write_jsonl
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

SOURCE = "globalvoices"
SITES = {"fr": "https://fr.globalvoices.org", "en": "https://globalvoices.org"}
TEXT_LICENCE = "CC BY 3.0"
TEXT_LICENCE_URL = "https://creativecommons.org/licenses/by/3.0/"
POST_FIELDS = "id,date_gmt,modified_gmt,link,title,content,excerpt,categories,tags,class_list"
PER_PAGE_MAX = 100  # maximum autorisé par l'API WordPress

FREE_LICENCE = "libre (CC / domaine public)"
# Licence d'une image d'après sa légende : règles appliquées dans l'ordre (cf. notebook 01)
IMAGE_LICENCE_RULES = [
    (FREE_LICENCE,
     r"\bCC[ -]?(BY|0)|creative commons|domaine public|public domain|wikimedia"),
    ("fair use / capture d'écran", r"fair use|usage loyal|capture d.écran|screenshot|screengrab"),
    ("utilisée avec permission",
     r"with permission|avec (la )?permission|avec l.autorisation|courtesy"),
    ("banque d'images / Canva", r"canva|shutterstock|unsplash|pexels|pixabay|getty|adobe stock"),
]


# --- parsing ---------------------------------------------------------------------------------
def first_image(html: str, base_url: str) -> tuple[str | None, str]:
    """URL absolue et légende (crédit compris) de la première image d'un article WordPress."""
    soup = BeautifulSoup(html, "lxml")
    img = soup.find("img")
    if img is None or not img.get("src"):
        return None, ""
    box = img.find_parent(class_="wp-caption")
    caption = box.find(class_="wp-caption-text") if box else None
    text = caption.get_text(" ", strip=True) if caption else (img.get("alt") or "")
    return urljoin(base_url, img["src"]), text


def image_licence(caption: str) -> str:
    for name, pattern in IMAGE_LICENCE_RULES:
        if re.search(pattern, caption, re.IGNORECASE):
            return name
    return "non précisée" if caption else "pas de légende"


# --- connexion -------------------------------------------------------------------------------
def _posts(client: HttpClient, site: str, per_page: int, page: int) -> list[dict]:
    """Une page d'articles (les plus récents d'abord) ; liste vide après la dernière page."""
    response = client.get(f"{site}/wp-json/wp/v2/posts",
                          params={"per_page": per_page, "page": page, "_fields": POST_FIELDS})
    if response.status_code == 400:  # WordPress : numéro de page au-delà de la dernière
        return []
    response.raise_for_status()
    return response.json()


def _author(client: HttpClient, link: str) -> str | None:
    """Nom de l'auteur original, lu dans la page de l'article (``None`` en cas d'échec)."""
    try:
        response = client.get(link)
        response.raise_for_status()
    except (RobotsDisallowedError, RetryableHTTPError, requests.RequestException) as exc:
        logger.warning("%s : auteur illisible pour %s (%s)", SOURCE, link, exc)
        return None
    meta = BeautifulSoup(response.text, "lxml").find("meta", attrs={"name": "author"})
    return meta.get("content") if meta else None


# --- extraction ------------------------------------------------------------------------------
def extract(settings: Settings | None = None, max_items: int | None = None,
            run_id: str | None = None, client: HttpClient | None = None) -> Path:
    """Récupère les derniers articles de chaque site (une langue = un site) et écrit le JSONL.

    ``max_items`` (par défaut ``MAX_ITEMS_PER_SOURCE``) est réparti équitablement entre les
    langues.
    """
    settings = settings or get_settings()
    client = client or HttpClient(settings)
    run_id = run_id or new_run_id()
    max_items = max_items or settings.max_items_per_source

    languages = [lang for lang in split_csv(settings.globalvoices_languages) if lang in SITES]
    per_language = math.ceil(max_items / len(languages))

    items: list[dict] = []
    for language in languages:
        site = SITES[language]
        kept, page = 0, 1
        per_page = min(PER_PAGE_MAX, per_language)  # fixe : « page=2 » dépend de per_page
        while kept < per_language and len(items) < max_items:
            posts = _posts(client, site, per_page, page)
            for post in posts:
                if kept >= per_language or len(items) >= max_items:
                    break
                items.append(_collect(client, settings, run_id, post, language, site))
                kept += 1
            if len(posts) < per_page:
                break  # dernière page atteinte
            page += 1
        logger.info("%s : %s → %d articles", SOURCE, language, kept)

    stored = sum(bool(item["image"]["stored_path"]) for item in items)
    logger.info("%s : %d articles, %d images libres stockées, %d requêtes HTTP", SOURCE,
                len(items), stored, client.request_count)
    return write_jsonl(SOURCE, run_id, items, settings)


def _collect(client: HttpClient, settings: Settings, run_id: str, post: dict,
             language: str, site: str) -> dict:
    """Un article : auteur (page), image (téléchargée seulement si libre), enveloppe."""
    image_url, caption = first_image(post.get("content", {}).get("rendered", ""), site)
    licence = image_licence(caption)
    if licence == FREE_LICENCE:
        image = check_image(client, image_url, store=True, settings=settings)
    else:
        image = empty_result(image_url, f"non téléchargée : licence {licence}")
    image.update(caption=caption, licence=licence)

    context = {
        "language": language,
        "site": site,
        "author": _author(client, post["link"]),
        "text_licence": TEXT_LICENCE,
        "text_licence_url": TEXT_LICENCE_URL,
    }
    return envelope(SOURCE, run_id, post, image=image, context=context)
