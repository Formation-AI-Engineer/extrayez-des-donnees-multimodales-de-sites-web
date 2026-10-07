import pytest
import responses

from checkit.extract import globalvoices as gv
from checkit.extract.storage import read_jsonl

SITE = gv.SITES["fr"]
API = f"{SITE}/wp-json/wp/v2/posts"
FREE_IMG = "https://globalvoices.org/wp-content/uploads/libre.png"


def post(n: int, img: str | None = None, caption: str = "") -> dict:
    figure = (f'<div class="wp-caption"><img src="{img}"/>'
              f'<p class="wp-caption-text">{caption}</p></div>') if img else ""
    return {"id": n, "link": f"{SITE}/2026/10/0{n}/{n}/", "title": {"rendered": f"Article {n}"},
            "content": {"rendered": f"{figure}<p>Texte {n}</p>"}}


def article_page(author: str) -> str:
    return f'<html><head><meta name="author" content="{author}" /></head></html>'


@pytest.fixture
def gv_settings(settings):
    settings.globalvoices_languages = "fr"
    return settings


@pytest.mark.parametrize(("caption", "expected"), [
    ("Photo de X sur Flickr (CC BY-SA 2.0)", gv.FREE_LICENCE),
    ("Image venant de Pxhere ( CC0 – Domaine public)", gv.FREE_LICENCE),
    ("Capture d'écran de la vidéo YouTube", "fair use / capture d'écran"),
    ("Photo utilisée avec permission", "utilisée avec permission"),
    ("Image créée par l'auteur sur Canva", "banque d'images / Canva"),
    ("Manifestants à Lomé", "non précisée"),
    ("", "pas de légende"),
])
def test_image_licence(caption, expected):
    assert gv.image_licence(caption) == expected


def test_first_image_makes_url_absolute():
    html = '<div class="wp-caption"><img src="/img/a.jpg"/><p class="wp-caption-text">CC0</p></div>'

    assert gv.first_image(html, SITE) == (f"{SITE}/img/a.jpg", "CC0")
    assert gv.first_image("<p>sans image</p>", SITE) == (None, "")


@responses.activate
def test_free_image_stored_other_described_with_attribution(gv_settings, png_bytes):
    other_img = "https://globalvoices.org/wp-content/uploads/autre.png"
    responses.get(API, json=[post(1, FREE_IMG, "Photo Wikimedia (CC BY 2.0)"),
                             post(2, other_img, "Photo utilisée avec permission")])
    responses.get(FREE_IMG, body=png_bytes, content_type="image/png")
    responses.get(post(1)["link"], body=article_page("Carlos E. Flores"))
    responses.get(post(2)["link"], status=404)

    path = gv.extract(gv_settings, max_items=2, run_id="20261007T100000Z")

    first, second = read_jsonl(path)
    assert first["image"]["licence"] == gv.FREE_LICENCE
    assert (gv_settings.data_path / first["image"]["stored_path"]).read_bytes() == png_bytes
    assert first["context"]["author"] == "Carlos E. Flores"
    assert first["context"]["text_licence"] == "CC BY 3.0"
    assert second["image"]["stored_path"] is None
    assert second["image"]["error"] == "non téléchargée : licence utilisée avec permission"
    assert second["context"]["author"] is None  # page en erreur : élément gardé quand même
    assert not any(c.request.url == other_img for c in responses.calls)


@responses.activate
def test_pagination_keeps_page_size_fixed(gv_settings):
    gv_settings.globalvoices_languages = "fr,en"
    responses.get(API, json=[post(1), post(2)])
    responses.get(f"{gv.SITES['en']}/wp-json/wp/v2/posts", status=400,
                  json={"code": "rest_post_invalid_page_number"})

    items = read_jsonl(gv.extract(gv_settings, max_items=4))

    assert [i["record"]["id"] for i in items] == [1, 2]
    first_call = next(c for c in responses.calls if c.request.url.startswith(API))
    assert "per_page=2" in first_call.request.url and "page=1" in first_call.request.url

