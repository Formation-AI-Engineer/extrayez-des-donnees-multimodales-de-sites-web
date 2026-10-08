import pytest

from checkit.transform.labels import etiquette, normalise_label, projection_binaire


@pytest.mark.parametrize(("notation", "expected"), [
    # notations simples, toutes langues et casses
    ("Faux", "faux"), ("FAUX", "faux"), ("faux", "faux"), ("False", "faux"), ("Fake", "faux"),
    ("Pants on Fire", "faux"), ("Plutôt faux", "faux"), ("Mostly False", "faux"),
    ("Trompeur", "trompeur"), ("Misleading", "trompeur"), ("MISSING CONTEXT", "trompeur"),
    ("Manque de contexte", "trompeur"), ("Distorts the facts", "trompeur"),
    ("Vrai", "vrai"), ("True", "vrai"), ("Accurate", "vrai"), ("Correct Attribution", "vrai"),
    ("Unproven", "non_verifiable"), ("Unsupported", "non_verifiable"),
    # nuances : « en partie vrai » n'est pas vrai, « plutôt vrai » l'est
    ("En partie vrai", "trompeur"), ("Half True", "trompeur"), ("Mixture", "trompeur"),
    ("C’est plus compliqué", "trompeur"), ("Plutôt Vrai", "vrai"), ("Mostly True", "vrai"),
    # « incorrect » contient « correct »
    ("Incorrect", "faux"), ("Incorrect Attribution", "faux"),
    # médias truqués
    ("Altered video", "faux"), ("Altered Image", "faux"), ("Vidéo manipulée", "faux"),
    ("Made With AI", "faux"),
    # phrases entières : seule la première proposition compte
    ("False. The video shows a tent on fire beside the church.", "faux"),
    ("This is false. These figures come from a data error.", "faux"),
    ("Misleading. The graph depicts border crossings, not net migration.", "trompeur"),
    ("The post and similar claims are misleading: the interpretation ignores…", "trompeur"),
    # hors vrai / faux, ou non reconnu → pas de label
    ("Originated as Satire", None), ("Parody Post", None), ("Church Unhurt", None),
    ("International law prohibits an occupying power from holding its own elections.", None),
    ("", None), (None, None),
])
def test_normalise_label(notation, expected):
    assert normalise_label(notation) == expected


def test_projection_binaire():
    assert [projection_binaire(x) for x in ("faux", "trompeur", "vrai", "non_verifiable", None)] \
        == [1, 1, 0, None, None]


def test_etiquette_from_fact_check():
    assert etiquette("factcheck", "Plutôt faux") == {
        "label": "faux", "label_binaire": 1, "label_origine": "fact_check"}


def test_etiquette_proxy_is_opt_in():
    assert etiquette("globalvoices", None)["label"] is None  # aucun proxy par défaut
    assert etiquette("globalvoices", None, ["globalvoices"]) == {
        "label": "vrai", "label_binaire": 0, "label_origine": "proxy"}


def test_unknown_fact_check_rating_is_not_turned_into_proxy():
    assert etiquette("factcheck", "Church Unhurt", ["factcheck"])["label"] is None
