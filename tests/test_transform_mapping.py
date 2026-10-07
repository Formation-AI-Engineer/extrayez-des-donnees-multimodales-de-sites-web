import pytest

from checkit.extract.storage import envelope, write_jsonl
from checkit.transform.mapping import latest_run_id, lire_brut, mapper_source, publication_id
from checkit.transform.schema import COLUMNS

RUN = "20261007T100000Z"

FACTCHECK = envelope("factcheck", RUN, {
    "text": "Le vaccin engendre des fausses couches", "claimant": "Sources multiples",
    "claimDate": "2026-08-12T00:00:00Z",
    "claimReview": [{"publisher": {"name": "Factuel AFP", "site": "factuel.afp.com"},
                     "url": "https://factuel.afp.com/doc.afp.com.C4XJ863",
                     "title": "Les textos de Fauci relancent de fausses allégations",
                     "reviewDate": "2026-08-19T10:58:00Z", "textualRating": "Trompeur",
                     "languageCode": "fr"}]},
    context={"query": "vaccin", "language": "fr"})

NEWSDATA = envelope("newsdata", RUN, {
    "article_id": "a1", "link": "https://www.ladepeche.fr/2026/10/07/octobre-rose.php",
    "title": "Octobre rose", "description": "Une marche…",
    "content": "ONLY AVAILABLE IN PAID PLANS",
    "language": "french", "pubDate": "2026-10-07 03:56:08", "creator": ["Correspondant"],
    "source_name": "Ladepeche"},
    image={"url": "https://cdn.ladepeche.fr/a.jpg", "valid": True, "stored_path": None,
           "sha256": "abc", "format": "JPEG", "width": 800, "height": 450, "error": None})

GLOBALVOICES = envelope("globalvoices", RUN, {
    "id": 303793, "link": "https://fr.globalvoices.org/2026/09/28/303793/",
    "date_gmt": "2026-09-28T16:12:00", "title": {"rendered": "Qui parle d&#39;IA ?"},
    "content": {"rendered": "<p>L&#8217;Équateur débat</p>"}},
    image={"url": "https://globalvoices.org/x.webp", "valid": False, "stored_path": None,
           "error": "non téléchargée : licence utilisée avec permission",
           "licence": "utilisée avec permission"},
    context={"language": "fr", "author": "Carlos E. Flores", "text_licence": "CC BY 3.0",
             "text_licence_url": "https://creativecommons.org/licenses/by/3.0/"})


def test_every_row_has_exactly_the_schema_columns():
    for item in (FACTCHECK, NEWSDATA, GLOBALVOICES):
        assert list(mapper_source(item)) == list(COLUMNS)


def test_factcheck_keeps_review_title_out_of_the_text():
    row = mapper_source(FACTCHECK)

    assert row["titre"] == "Le vaccin engendre des fausses couches"
    assert row["contenu"] is None
    assert row["verdict_titre"].startswith("Les textos de Fauci")
    assert (row["verdict_original"], row["verificateur"]) == ("Trompeur", "Factuel AFP")
    assert row["source_type"] == "fact_check" and row["image_statut"] == "absente"
    assert row["domaine"] == "factuel.afp.com"


def test_newsdata_mapping():
    row = mapper_source(NEWSDATA)

    assert row["contenu"] == "Une marche…"  # description, pas le contenu masqué
    assert (row["auteur"], row["editeur"], row["domaine"]) == ("Correspondant", "Ladepeche",
                                                               "ladepeche.fr")
    assert row["image_statut"] == "controlee" and row["image_path"] is None


def test_globalvoices_mapping_keeps_attribution():
    row = mapper_source(GLOBALVOICES)

    assert (row["auteur"], row["licence_texte"]) == ("Carlos E. Flores", "CC BY 3.0")
    assert row["image_statut"] == "non_telechargee"
    assert row["image_licence"] == "utilisée avec permission"


def test_publication_id_is_stable_and_source_specific():
    url = "https://example.org/a"

    assert publication_id("newsdata", url) == publication_id("newsdata", url)
    assert publication_id("newsdata", url) != publication_id("globalvoices", url)
    assert publication_id("newsdata", None) is None


def test_lire_brut_reads_all_sources_of_a_run(settings):
    write_jsonl("factcheck", RUN, [FACTCHECK], settings)
    write_jsonl("newsdata", RUN, [NEWSDATA], settings)
    write_jsonl("newsdata", "20261001T000000Z", [NEWSDATA], settings)  # autre lot

    assert [i["source"] for i in lire_brut(RUN, settings)] == ["factcheck", "newsdata"]
    assert latest_run_id(settings) == RUN
    with pytest.raises(FileNotFoundError):
        lire_brut("20990101T000000Z", settings)
