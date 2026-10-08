import hashlib

import pandas as pd
import pytest

from checkit.transform.images import valide_image, verifie_association
from tests.conftest import make_image_bytes


def stored_row(settings, data: bytes, name: str = "a.png", **overrides) -> dict:
    path = settings.images_dir / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    row = {"image_statut": "stockee", "image_path": f"images/{name}",
           "image_sha256": hashlib.sha256(data).hexdigest()}
    return row | overrides


def test_stored_image_is_valid(settings):
    row = stored_row(settings, make_image_bytes("PNG", (400, 300)))

    assert valide_image(row, settings) == {"image_valide": True, "image_rejet": None}


@pytest.mark.parametrize(("setup", "motif"), [
    (lambda s: stored_row(s, make_image_bytes("PNG", (400, 300)), image_path="images/x.png"),
     "fichier absent"),
    (lambda s: stored_row(s, make_image_bytes("PNG", (400, 300)), image_sha256="0" * 64),
     "fichier modifié (empreinte)"),
    (lambda s: stored_row(s, make_image_bytes("PNG", (80, 80))), "trop petite : 80×80"),
    (lambda s: stored_row(s, make_image_bytes("GIF", (400, 300)), "a.gif"),
     "format non autorisé : GIF"),
    (lambda s: stored_row(s, b"<html>pas une image</html>", "a.jpg"),
     "illisible : UnidentifiedImageError"),
])
def test_stored_image_rejections(settings, setup, motif):
    assert valide_image(setup(settings), settings) == {"image_valide": False, "image_rejet": motif}


def test_checked_but_not_stored_image_is_judged_on_metadata(settings):
    row = {"image_statut": "controlee", "image_format": "JPEG", "image_largeur": 800,
           "image_hauteur": 450}

    assert valide_image(row, settings)["image_valide"] is True
    assert valide_image(row | {"image_largeur": 80}, settings)["image_rejet"] == \
        "trop petite : 80×450"


@pytest.mark.parametrize(("statut", "motif"), [
    ("absente", "pas d'image"), ("non_telechargee", "non téléchargée (licence non libre)"),
    ("invalide", "invalide à l'extraction"),
])
def test_unusable_statuses(settings, statut, motif):
    assert valide_image({"image_statut": statut}, settings) == {"image_valide": False,
                                                                "image_rejet": motif}


def frame(rows: list[tuple[str, str | None, str | None]]) -> pd.DataFrame:
    return pd.DataFrame([{"url": u, "image_url": i, "image_sha256": h,
                          "image_valide": i is not None, "image_rejet": None}
                         for u, i, h in rows])


def test_generic_file_names_are_rejected():
    df = verifie_association(frame([
        ("https://a.fr/1", "https://a.fr/img/lazy_extralarge.jpg", "h1"),
        ("https://a.fr/2", "https://a.fr/img/site-logo.png", "h2"),
        ("https://a.fr/3", "https://a.fr/img/silicon-valley.jpg", "h3"),  # « icon » dans un mot
        ("https://a.fr/4", None, None),
    ]))

    assert df["image_valide"].tolist() == [False, False, True, False]
    assert df["image_rejet"].iloc[0] == "image générique (nom de fichier)"


def test_same_image_on_many_articles_is_generic():
    df = verifie_association(frame([
        ("https://a.fr/1", "https://a.fr/x.jpg", "same"),
        ("https://a.fr/2", "https://a.fr/y.jpg", "same"),
        ("https://a.fr/3", "https://a.fr/z.jpg", "same"),
        ("https://a.fr/4", "https://a.fr/t.jpg", "other"),
        ("https://a.fr/4", "https://a.fr/t.jpg", "other"),  # même article en double : 1 seul
    ]))

    assert df["image_valide"].tolist() == [False, False, False, True, True]
    assert df["image_rejet"].iloc[0] == "image générique (3 articles)"
