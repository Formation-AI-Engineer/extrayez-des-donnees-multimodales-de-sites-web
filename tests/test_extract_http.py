import pytest
import requests
import responses

from checkit.extract.http import (
    CrawlDelayTooLongError,
    HttpClient,
    RetryableHTTPError,
    RobotsDisallowedError,
)

API = "https://api.example.org/items"


@responses.activate
def test_retries_on_503_then_succeeds(settings):
    responses.get(API, status=503)
    responses.get(API, status=503)
    responses.get(API, json={"ok": True})

    response = HttpClient(settings).get(API)

    assert response.json() == {"ok": True}
    assert len([c for c in responses.calls if c.request.url.startswith(API)]) == 3


@responses.activate
def test_gives_up_after_max_retries(settings):
    responses.get(API, status=503)

    with pytest.raises(RetryableHTTPError):
        HttpClient(settings).get(API)

    assert len([c for c in responses.calls if c.request.url.startswith(API)]) == 3


@responses.activate
def test_client_errors_are_not_retried(settings):
    responses.get(API, status=401)

    response = HttpClient(settings).get(API)

    assert response.status_code == 401
    assert len([c for c in responses.calls if c.request.url.startswith(API)]) == 1


@responses.activate
def test_retry_after_header_is_respected(settings):
    client = HttpClient(settings)
    rejected = requests.Response()
    rejected.status_code = 429
    rejected.url = API
    rejected.headers["Retry-After"] = "7"

    class State:  # objet minimal imitant l'état de tenacity
        attempt_number = 1

        class outcome:  # noqa: N801
            @staticmethod
            def exception():
                return RetryableHTTPError(rejected)

    assert client._wait_time(State) == 7


@responses.activate
def test_robots_txt_wildcards_are_honoured(settings):
    responses.get("https://site.example/robots.txt", body="User-agent: *\nDisallow: */feed/\n")
    responses.get("https://site.example/news/", body="ok")
    client = HttpClient(settings)

    with pytest.raises(RobotsDisallowedError):
        client.get("https://site.example/fr/feed/")
    assert client.get("https://site.example/news/").text == "ok"


@responses.activate
def test_robots_txt_can_be_bypassed_for_keyed_apis(settings):
    responses.get("https://api.example.org/robots.txt", body="User-agent: *\nDisallow: /api/\n")
    responses.get("https://api.example.org/api/1/latest", json={"ok": True})
    client = HttpClient(settings)

    with pytest.raises(RobotsDisallowedError):
        client.get("https://api.example.org/api/1/latest")
    response = client.get("https://api.example.org/api/1/latest", respect_robots=False)
    assert response.json() == {"ok": True}


@responses.activate
def test_user_agent_is_sent(settings):
    responses.get(API, json={})

    HttpClient(settings).get(API)

    sent = [c for c in responses.calls if c.request.url.startswith(API)][0]
    assert sent.request.headers["User-Agent"] == settings.http_user_agent


@responses.activate
def test_crawl_delay_from_robots_txt(settings):
    responses.get("https://slow.example/robots.txt", body="User-agent: *\nCrawl-delay: 10\n")
    client = HttpClient(settings)

    assert client.allowed_by_robots("https://slow.example/page")
    assert client.delay_for("slow.example") == 10
    assert client.delay_for("other.example") == settings.request_delay_seconds


@responses.activate
def test_site_with_excessive_crawl_delay_is_skipped(settings):
    responses.get("https://slow.example/robots.txt", body="User-agent: *\nCrawl-delay: 120\n")
    responses.get("https://slow.example/photo.jpg", body=b"...")
    client = HttpClient(settings)

    with pytest.raises(CrawlDelayTooLongError, match="120 s"):
        client.get("https://slow.example/photo.jpg")
    assert not any(c.request.url.endswith("photo.jpg") for c in responses.calls)


@responses.activate
def test_ssl_errors_are_not_retried(settings):
    responses.get(API, body=requests.exceptions.SSLError("record layer failure"))

    with pytest.raises(requests.exceptions.SSLError):
        HttpClient(settings).get(API)
    assert len([c for c in responses.calls if c.request.url.startswith(API)]) == 1
