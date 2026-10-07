"""Nettoyage des valeurs : texte, dates, langue.

Fonctions **pures** (même entrée → même sortie, sans effet de bord) : elles se testent une à une
et rendent le pipeline reproductible. Une valeur inexploitable donne ``None`` (jamais d'exception) ;
c'est le pipeline qui décide de rejeter la ligne et en consigne le motif.
"""

import html
import re
import unicodedata
from datetime import UTC, datetime, timedelta

from bs4 import BeautifulSoup

# Caractères de contrôle (sauf saut de ligne et tabulation, normalisés ensuite en espaces)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f​-‏  ﻿]")
_SPACES = re.compile(r"\s+")

# Éléments HTML qui ne sont pas le corps du texte : retirés avant extraction
NOT_BODY_TEXT = "figure, figcaption, .wp-caption, script, style"

MIN_DATE =datetime(1990, 1, 1, tzinfo=UTC)  # avant le web grand public : date aberrante

LANGUAGES = {"fr": "fr", "french": "fr", "français": "fr", "en": "en", "english": "en",
             "anglais": "en"}


def nettoie_texte(value: str | None) -> str | None:
    """HTML → texte brut, entités décodées, Unicode normalisé (NFC), espaces compactés.

    ``"<p>L&#8217;Équateur  débat</p>"`` → ``"L’Équateur débat"``.
    """
    if not value:
        return None
    text = value
    if "<" in text and ">" in text:  # balises HTML (WordPress) : on ne garde que le texte
        soup = BeautifulSoup(text, "lxml")
        for node in soup.select(NOT_BODY_TEXT):  # légendes et crédits photo, code
            node.decompose()
        text = soup.get_text(" ")
    text = html.unescape(text)  # entités restantes (titres WordPress : « d&#39;intelligence »)
    text = unicodedata.normalize("NFC", text)  # « é » composé ou décomposé → une seule forme
    text = _CONTROL.sub("", text)
    text = _SPACES.sub(" ", text).strip()
    return text or None


def normalise_date(value: str | None, now: datetime | None = None) -> datetime | None:
    """Date ISO 8601 ou ``"AAAA-MM-JJ HH:MM:SS"`` → ``datetime`` UTC.

    Une date sans fuseau est supposée en UTC (c'est le cas des trois sources : ``Z``,
    ``pubDateTZ = "UTC"``, ``date_gmt``). Une date illisible, antérieure à 1990 ou dans le futur
    (plus d'un jour d'avance, marge pour les fuseaux) donne ``None``.
    """
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    parsed = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    now = now or datetime.now(UTC)
    if parsed < MIN_DATE or parsed > now + timedelta(days=1):
        return None
    return parsed


def normalise_langue(value: str | None) -> str | None:
    """Langue déclarée par la source → code ISO 639-1 (``"french"`` → ``"fr"``)."""
    if not value:
        return None
    return LANGUAGES.get(value.strip().lower().split("-")[0])
