"""Contrôle des images à l'extraction, et stockage seulement quand la licence le permet.

Pour chaque URL d'image : téléchargement limité en taille, vérification que c'est bien une image
lisible (Pillow), empreinte SHA-256 et dimensions. Le fichier n'est **écrit sur disque** que si
l'appelant le demande (``store=True``), c'est-à-dire pour les images sous licence libre :
les autres sont seulement **vérifiées** puis oubliées (cf. droits d'usage, rapport L1).

Une image en échec ne lève jamais d'exception : le motif est consigné dans le champ ``error``,
pour que l'élément soit gardé et que l'étape 3 décide quoi en faire.
"""

import hashlib
import io

import requests
from PIL import Image

from checkit.config import Settings, get_settings
from checkit.extract.http import (
    CrawlDelayTooLongError,
    HttpClient,
    RetryableHTTPError,
    RobotsDisallowedError,
)
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}


def empty_result(url: str | None, error: str | None = None) -> dict:
    """Résultat de contrôle vierge (image non téléchargée, avec le motif ``error``)."""
    return {"url": url, "valid": False, "http_status": None, "content_type": None,
            "format": None, "width": None, "height": None, "bytes": None, "sha256": None,
            "stored_path": None, "error": error}


def check_image(client: HttpClient, url: str | None, store: bool = False,
                settings: Settings | None = None) -> dict:
    """Télécharge et contrôle une image ; l'enregistre dans ``data/images/`` si ``store``."""
    settings = settings or get_settings()
    result = empty_result(url)
    if not url:
        result["error"] = "pas d'URL"
        return result

    try:
        response = client.get(url, stream=True)
        result["http_status"] = response.status_code
        result["content_type"] = response.headers.get("Content-Type", "").split(";")[0] or None
        if response.status_code != 200:
            result["error"] = f"HTTP {response.status_code}"
            return result
        data = response.raw.read(settings.image_max_bytes + 1, decode_content=True)
        response.close()
    except CrawlDelayTooLongError as exc:
        result["error"] = str(exc)
        return result
    except RobotsDisallowedError:
        result["error"] = "interdite par robots.txt"
        return result
    except (RetryableHTTPError, requests.RequestException) as exc:
        result["error"] = f"réseau : {type(exc).__name__}"
        return result

    if len(data) > settings.image_max_bytes:
        result["error"] = f"trop volumineuse (> {settings.image_max_bytes} octets)"
        return result

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()  # détecte un fichier tronqué ou corrompu
        with Image.open(io.BytesIO(data)) as img:  # verify() rend l'objet inutilisable
            result.update(format=img.format, width=img.width, height=img.height)
    except Exception as exc:  # noqa: BLE001 — tout fichier illisible est un rejet, pas un crash
        result["error"] = f"illisible : {type(exc).__name__}"
        return result

    result.update(valid=True, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())

    if store:
        ext = EXTENSIONS.get(result["format"], "bin")
        path = settings.images_dir / f"{result['sha256']}.{ext}"
        if not path.exists():  # même contenu = même nom : dédoublonnage gratuit
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        result["stored_path"] = str(path.relative_to(settings.data_path))
    return result
