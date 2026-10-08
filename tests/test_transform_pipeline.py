import json

import pandas as pd
import pytest

from checkit.extract.storage import envelope, write_jsonl
from checkit.transform.dedup import deduplique, url_canonique
from checkit.transform.export import applique_schema, date_lot
from checkit.transform.pipeline import genere_colonnes, transforme
from checkit.transform.schema import COLUMNS

RUN = "20261007T100000Z"


def claim(text: str, url: str, rating: str = "Faux", date: str | None = "2026-08-12T00:00:00Z"):
    return envelope("factcheck", RUN, {
        "text": text, "claimDate": date,
        "claimReview": [{"publisher": {"name": "Factuel AFP"}, "url": url,
                         "textualRating": rating, "languageCode": "fr"}]})


def article(title: str, url: str, description: str = "Une description assez longue."):
    return envelope("newsdata", RUN, {
        "link": url, "title": title, "description": description, "language": "french",
        "pubDate": "2026-10-07 03:56:08", "source_name": "Ladepeche"},
        image={"url": f"{url}/photo.jpg", "valid": True, "sha256": None, "format": "JPEG",
               "width": 800, "height": 450})


@pytest.mark.parametrize(("raw", "expected"), [
    ("http://www.Site.fr/a/?utm_source=x&id=2#top", "https://site.fr/a?id=2"),
    ("https://site.fr/a", "https://site.fr/a"),
    ("https://site.fr/", "https://site.fr/"),
    (None, None),
])
def test_url_canonique(raw, expected):
    assert url_canonique(raw) == expected


def test_deduplique_by_url_then_content():
    df = pd.DataFrame({
        "publication_id": ["b", "a", "c", "d"],
        "collected_at": ["2026-10-07T10:00:00", "2026-10-07T09:00:00", "2026-10-07T11:00:00",
                         "2026-10-07T12:00:00"],
        "url": ["https://site.fr/a?utm_source=x", "https://www.site.fr/a", "https://autre.fr/b",
                "https://miroir.fr/b"],
        "empreinte_contenu": ["h1", "h1", "h2", "h2"],
    })

    uniques, doublons = deduplique(df)

    assert uniques["publication_id"].tolist() == ["a", "c"]  # 1re collecte gardée
    assert dict(zip(doublons["publication_id"], doublons["motif"], strict=True)) == {
        "b": "doublon (URL)", "d": "doublon (contenu)"}


def test_genere_colonnes():
    df = genere_colonnes(pd.DataFrame({
        "titre": ["Titre", "Autre"], "contenu": ["Corps", None], "label": ["faux", None],
        "image_valide": [True, None], "image_sha256": ["h", None]}))

    assert df["longueur_texte"].tolist() == [10, 5]
    assert df["a_label"].tolist() == [True, False]
    assert df["a_image"].tolist() == [True, False]
    assert df["empreinte_contenu"].str.len().eq(64).all()


def test_applique_schema_orders_and_types_columns():
    out = applique_schema(pd.DataFrame({"titre": ["x"], "image_largeur": [800.0],
                                        "date_publication": ["2026-10-07T03:56:08+00:00"]}))

    assert list(out) == list(COLUMNS)
    assert str(out["image_largeur"].dtype) == "Int64"
    assert str(out["date_publication"].dtype) == "datetime64[ns, UTC]"


def test_date_lot():
    assert date_lot("20261007T155606Z") == "2026-10-07"


@pytest.fixture
def raw_run(settings):
    write_jsonl("factcheck", RUN, [
        claim("Le vaccin engendre des fausses couches", "https://factuel.afp.com/a"),
        claim("Une allégation sans date de publication", "https://factuel.afp.com/b",
              date=None),
        claim("Une allégation satirique très partagée", "https://factuel.afp.com/c",
              rating="Originated as Satire"),
    ], settings)
    write_jsonl("newsdata", RUN, [
        article("Octobre rose à Toulouse", "https://www.ladepeche.fr/1"),
        article("Octobre rose à Toulouse", "https://www.ladepeche.fr/1?utm_source=rss"),
        article("Court", "https://www.ladepeche.fr/2", description=""),
    ], settings)
    return settings


def test_transforme_end_to_end(raw_run):
    rapport = transforme(RUN, raw_run)

    assert rapport["entrees"] == {"factcheck": 3, "newsdata": 3}
    assert rapport["rejets"] == {"date absente ou invalide": 1, "doublon (URL)": 1,
                                 "texte vide ou trop court": 1}
    assert rapport["sorties"] == {"factcheck": 2, "newsdata": 1}
    assert rapport["labels"] == {"aucun": 2, "faux": 1}  # satire et article : pas de label
    assert rapport["images_valides"] == 1

    data = raw_run.data_path
    df = pd.read_parquet(data / rapport["fichiers"]["publications"])
    assert list(df) == list(COLUMNS) and len(df) == 3
    assert len(pd.read_parquet(data / rapport["fichiers"]["rejets"])) == 3
    assert json.loads((data / rapport["fichiers"]["rapport"]).read_text())["run_id"] == RUN


def test_transforme_is_reproducible(raw_run):
    first = transforme(RUN, raw_run)
    df_first = pd.read_parquet(raw_run.data_path / first["fichiers"]["publications"])
    second = transforme(RUN, raw_run)  # rejouer le lot remplace ses fichiers
    df_second = pd.read_parquet(raw_run.data_path / second["fichiers"]["publications"])

    assert first == second
    pd.testing.assert_frame_equal(df_first, df_second)


def test_proxy_label_is_applied_when_configured(raw_run):
    raw_run.label_proxy_vrai_sources = "newsdata"

    assert transforme(RUN, raw_run)["label_origine"] == {"aucun": 1, "fact_check": 1, "proxy": 1}
