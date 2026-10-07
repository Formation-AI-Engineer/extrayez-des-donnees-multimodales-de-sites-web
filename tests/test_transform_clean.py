import unicodedata
from datetime import UTC, datetime

import pytest

from checkit.transform.clean import nettoie_texte, normalise_date, normalise_langue

NOW = datetime(2026, 10, 7, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(("raw", "expected"), [
    ("<p>L&#8217;Équateur  débat</p>\n<p>sur l&#39;IA</p>", "L’Équateur débat sur l'IA"),
    ("Qui parle d&#39;intelligence artificielle ?", "Qui parle d'intelligence artificielle ?"),
    ("  texte​ avec\x00 contrôles\t et\nsauts  ", "texte avec contrôles et sauts"),
    ("<div class='wp-caption'><img src='a.jpg'/></div>", None),  # que du HTML, pas de texte
    ("<div class='wp-caption'><img src='a.jpg'/><p class='wp-caption-text'>Photo : X (CC BY)"
     "</p></div><p>Le corps de l'article.</p>", "Le corps de l'article."),  # légende retirée
    ("", None),
    (None, None),
])
def test_nettoie_texte(raw, expected):
    assert nettoie_texte(raw) == expected


def test_nettoie_texte_normalises_unicode():
    decomposed = unicodedata.normalize("NFD", "élection")  # « e » + accent combinant

    assert nettoie_texte(decomposed) == "élection"
    assert len(nettoie_texte(decomposed)) == len("élection")


def test_nettoie_texte_is_idempotent():
    once = nettoie_texte("<p>L&#8217;Équateur</p>")

    assert nettoie_texte(once) == once


@pytest.mark.parametrize(("raw", "expected"), [
    ("2026-08-12T00:00:00Z", datetime(2026, 8, 12, tzinfo=UTC)),
    ("2026-10-07 03:56:08", datetime(2026, 10, 7, 3, 56, 8, tzinfo=UTC)),  # NewsData, UTC
    ("2026-09-28T16:12:00", datetime(2026, 9, 28, 16, 12, tzinfo=UTC)),  # WordPress date_gmt
    ("2026-10-07T10:00:00+02:00", datetime(2026, 10, 7, 8, 0, tzinfo=UTC)),
    ("2027-01-01T00:00:00Z", None),  # futur
    ("1970-01-01T00:00:00Z", None),  # aberrant
    ("hier", None),
    (None, None),
])
def test_normalise_date(raw, expected):
    assert normalise_date(raw, now=NOW) == expected


@pytest.mark.parametrize(("raw", "expected"), [
    ("french", "fr"), ("English", "en"), ("fr", "fr"), ("en-US", "en"), ("de", None), (None, None),
])
def test_normalise_langue(raw, expected):
    assert normalise_langue(raw) == expected
