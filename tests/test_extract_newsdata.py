import pytest
import requests
import responses
from responses import matchers

from checkit.extract import newsdata
from checkit.extract.storage import read_jsonl


def article(n: int, image_url: str | None = None) -> dict:
    return {"article_id": f"a{n}", "title": f"Article {n}", "description": "…",
            "content": "ONLY AVAILABLE IN PAID PLANS", "image_url": image_url}


@pytest.fixture
def nd_settings(settings):
    settings.newsdata_languages = "fr,en"
    settings.newsdata_categories = "politics, health"
    return settings


def page_matcher(language: str, page: str | None = None):
    params = {"language": language, "category": "politics,health", "removeduplicate": "1"}
    if page:
        params["page"] = page
    return [matchers.query_param_matcher(params)]


@responses.activate
def test_paginates_per_language_and_checks_images(nd_settings, png_bytes):
    img = "https://cdn.example.org/a1.png"
    responses.get(img, body=png_bytes, content_type="image/png")
    responses.get(newsdata.API_URL, match=page_matcher("fr"),
                  json={"status": "success", "results": [article(1, img), article(2)],
                        "nextPage": "p2"})
    responses.get(newsdata.API_URL, match=page_matcher("fr", "p2"),
                  json={"status": "success", "results": [article(3)]})
    responses.get(newsdata.API_URL, match=page_matcher("en"),  # a3 déjà vu en français
                  json={"status": "success", "results": [article(3), article(4)]})

    path = newsdata.extract(nd_settings, max_items=6, run_id="20261007T100000Z")

    items = read_jsonl(path)
    assert [i["record"]["article_id"] for i in items] == ["a1", "a2", "a3", "a4"]
    assert items[0]["image"]["valid"] is True
    assert items[0]["image"]["stored_path"] is None  # contrôlée, pas stockée
    assert not nd_settings.images_dir.exists()
    assert items[1]["image"]["error"] == "pas d'URL"
    assert items[3]["context"]["language"] == "en"


@responses.activate
def test_api_key_sent_in_header_not_url(nd_settings):
    responses.get(newsdata.API_URL, json={"status": "success", "results": []})

    newsdata.extract(nd_settings, max_items=2)

    sent = [c.request for c in responses.calls if c.request.url.startswith(newsdata.API_URL)]
    assert sent[0].headers["X-ACCESS-KEY"] == "test-newsdata-key"
    assert "test-newsdata-key" not in sent[0].url


@responses.activate
def test_invalid_key_raises(nd_settings):
    responses.get(newsdata.API_URL, status=401,
                  json={"status": "error", "results": {"message": "API key is invalid"}})

    with pytest.raises(requests.HTTPError):
        newsdata.extract(nd_settings)


@responses.activate
def test_error_in_body_raises(nd_settings):
    responses.get(newsdata.API_URL, json={"status": "error", "results": {"message": "quota"}})

    with pytest.raises(RuntimeError, match="quota"):
        newsdata.extract(nd_settings)
