import hashlib

import responses

from checkit.extract.http import HttpClient
from checkit.extract.images import check_image
from checkit.extract.storage import envelope, read_jsonl, write_jsonl

IMG = "https://cdn.example.org/photo.png"


def test_write_jsonl_round_trip(settings):
    items = [envelope("demo", "20261007T100000Z", {"title": "Élection : vrai ou faux ?"})]

    path = write_jsonl("demo", "20261007T100000Z", items, settings)

    assert path == settings.raw_dir / "demo" / "20261007T100000Z.jsonl"
    assert read_jsonl(path)[0]["record"]["title"] == "Élection : vrai ou faux ?"
    assert not path.with_suffix(".jsonl.tmp").exists()


@responses.activate
def test_valid_image_is_checked_but_not_stored_by_default(settings, png_bytes):
    responses.get(IMG, body=png_bytes, content_type="image/png")

    result = check_image(HttpClient(settings), IMG, settings=settings)

    assert result["valid"] is True
    assert (result["format"], result["width"], result["height"]) == ("PNG", 64, 48)
    assert result["sha256"] == hashlib.sha256(png_bytes).hexdigest()
    assert result["stored_path"] is None
    assert not settings.images_dir.exists()


@responses.activate
def test_image_is_stored_under_its_hash_when_allowed(settings, png_bytes):
    responses.get(IMG, body=png_bytes, content_type="image/png")

    result = check_image(HttpClient(settings), IMG, store=True, settings=settings)

    stored = settings.data_path / result["stored_path"]
    assert stored.name == f"{result['sha256']}.png"
    assert stored.read_bytes() == png_bytes


@responses.activate
def test_not_an_image_is_rejected(settings):
    responses.get(IMG, body=b"<html>404 Not Found</html>", content_type="text/html")

    result = check_image(HttpClient(settings), IMG, store=True, settings=settings)

    assert result["valid"] is False
    assert result["error"].startswith("illisible")
    assert result["stored_path"] is None


@responses.activate
def test_too_large_image_is_rejected(settings):
    responses.get(IMG, body=b"x" * (settings.image_max_bytes + 10), content_type="image/png")

    result = check_image(HttpClient(settings), IMG, settings=settings)

    assert result["valid"] is False
    assert result["error"].startswith("trop volumineuse")


@responses.activate
def test_http_error_and_missing_url(settings):
    responses.get(IMG, status=404)
    client = HttpClient(settings)

    assert check_image(client, IMG, settings=settings)["error"] == "HTTP 404"
    assert check_image(client, None, settings=settings)["error"] == "pas d'URL"
