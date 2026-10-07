import json
from collections import Counter

import pytest
import requests
import responses
from responses import matchers

from checkit.extract import factcheck
from checkit.extract.storage import read_jsonl


def claim(n: int) -> dict:
    return {"text": f"Allégation {n}", "claimant": "X",
            "claimReview": [{"publisher": {"name": "AFP Factuel"},
                             "url": f"https://factuel.afp.com/{n}", "textualRating": "Faux"}]}


@pytest.fixture
def fc_settings(settings):
    settings.factcheck_queries = "vaccin,climat"
    settings.factcheck_languages = "fr"
    return settings


@responses.activate
def test_paginates_and_deduplicates(fc_settings):
    responses.get(factcheck.API_URL,
                  match=[matchers.query_param_matcher({"query": "vaccin", "languageCode": "fr",
                                                       "pageSize": "3"})],
                  json={"claims": [claim(1), claim(2)], "nextPageToken": "p2"})
    responses.get(factcheck.API_URL,
                  match=[matchers.query_param_matcher({"query": "vaccin", "languageCode": "fr",
                                                       "pageSize": "1", "pageToken": "p2"})],
                  json={"claims": [claim(3)]})
    responses.get(factcheck.API_URL,  # « climat » ramène une allégation déjà vue
                  match=[matchers.query_param_matcher({"query": "climat", "languageCode": "fr",
                                                       "pageSize": "3"})],
                  json={"claims": [claim(3), claim(4)]})

    path = factcheck.extract(fc_settings, max_items=6, run_id="20261007T100000Z")

    items = read_jsonl(path)
    assert [i["record"]["text"] for i in items] == [f"Allégation {n}" for n in (1, 2, 3, 4)]
    assert items[3]["context"] == {"query": "climat", "language": "fr"}
    assert items[0]["source"] == "factcheck" and "image" not in items[0]


@responses.activate
def test_api_key_sent_in_header_not_url(fc_settings):
    responses.get(factcheck.API_URL, json={"claims": [claim(1)]})

    factcheck.extract(fc_settings, max_items=2)

    sent = [c.request for c in responses.calls if c.request.url.startswith(factcheck.API_URL)]
    assert sent[0].headers["X-Goog-Api-Key"] == "test-google-key"
    assert "test-google-key" not in sent[0].url


@responses.activate
def test_invalid_key_raises(fc_settings):
    responses.get(factcheck.API_URL, status=403, json={"error": {"message": "API key not valid"}})

    with pytest.raises(requests.HTTPError):
        factcheck.extract(fc_settings)


def test_missing_key_is_reported(fc_settings):
    fc_settings.google_factcheck_api_key = ""

    with pytest.raises(RuntimeError, match="GOOGLE_FACTCHECK_API_KEY"):
        factcheck.extract(fc_settings)


@responses.activate
def test_every_query_language_pair_gets_its_share(fc_settings):
    fc_settings.factcheck_queries = "vaccin,immigration,climat,élection,guerre,santé"
    fc_settings.factcheck_languages = "fr,en"
    counter = iter(range(10_000))

    def many_claims(request):
        size = int(request.params["pageSize"])
        return 200, {}, json.dumps({"claims": [claim(next(counter)) for _ in range(size)]})

    responses.add_callback(responses.GET, factcheck.API_URL, callback=many_claims)

    items = read_jsonl(factcheck.extract(fc_settings, max_items=100))

    per_pair = Counter((i["context"]["query"], i["context"]["language"]) for i in items)
    assert len(items) == 100
    assert len(per_pair) == 12 and min(per_pair.values()) == 8  # « santé » (en) compris
