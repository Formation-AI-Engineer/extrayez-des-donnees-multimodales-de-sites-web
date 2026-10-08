"""Normalisation des labels de véracité : notation libre d'un fact-checker → catégorie commune.

Les fact-checkers notent chacun à leur façon (« Faux », « False », « Pants on Fire »,
« Plutôt faux », « Altered video »…), parfois avec une phrase entière (« False. The video shows a
tent on fire beside the church. »). On ramène ces notations à **quatre catégories** :

- ``faux`` : affirmation fausse, ou image / vidéo truquée ou générée par IA ;
- ``trompeur`` : en partie vrai, sorti de son contexte, exagéré ;
- ``vrai`` : affirmation exacte ;
- ``non_verifiable`` : preuves insuffisantes pour trancher.

Une notation qui ne relève pas du vrai / faux (satire, parodie, notation ambiguë comme
« Church Unhurt ») donne ``None`` : la publication est gardée, mais sans label.

Projection binaire (cible de classification) : ``faux`` et ``trompeur`` → 1 (désinformation),
``vrai`` → 0, ``non_verifiable`` → ``None``.

La correspondance est documentée dans ``docs/table_correspondance_labels.md``.
"""

import re
import unicodedata

FAUX, TROMPEUR, VRAI, NON_VERIFIABLE = "faux", "trompeur", "vrai", "non_verifiable"
LABELS = (FAUX, TROMPEUR, VRAI, NON_VERIFIABLE)

BINAIRE = {FAUX: 1, TROMPEUR: 1, VRAI: 0, NON_VERIFIABLE: None}

# Notations exactes (après mise en minuscules et suppression des accents), lues en premier :
# elles lèvent les ambiguïtés des mots-clés (« plutôt vrai » contient « vrai », « incorrect
# attribution » contient « correct »).
TABLE: dict[str, str | None] = {
    # --- échelle PolitiFact (Truth-O-Meter) et équivalents ---
    "true": VRAI, "vrai": VRAI, "accurate": VRAI, "correct": VRAI, "exact": VRAI,
    "mostly true": VRAI, "plutot vrai": VRAI,
    "half true": TROMPEUR, "en partie vrai": TROMPEUR, "partly true": TROMPEUR,
    "partly false": TROMPEUR, "en partie faux": TROMPEUR, "mixture": TROMPEUR,
    "mostly false": FAUX, "plutot faux": FAUX,
    "false": FAUX, "faux": FAUX, "pants on fire": FAUX, "fake": FAUX,
    # --- échelle Snopes (attribution des citations) ---
    "correct attribution": VRAI, "incorrect attribution": FAUX, "misattributed": FAUX,
    # --- notations hors vrai / faux : pas de label ---
    "satire": None, "labeled satire": None, "originated as satire": None, "parody post": None,
    "parodie": None, "legend": None, "outdated": None,
}

# Sinon : mots-clés cherchés dans la **première proposition** de la notation (avant le premier
# « . » ou « : »), dans cet ordre. Les nuances passent avant « faux » / « vrai » : « en partie
# vrai » est trompeur, pas vrai.
KEYWORDS: list[tuple[str, str | None]] = [
    (r"satire|satiri|parod", None),
    (r"unproven|unsupported|unverified|no evidence|non prouve|inverifiable"
     r"|insuffisant", NON_VERIFIABLE),
    (r"misleading|trompeu|missing context|manque de contexte|out of context|hors contexte"
     r"|distort|exagg|exager|partly|partially|en partie|half|mixed|mixture|plus complique"
     r"|cherry", TROMPEUR),
    (r"\bfalse\b|\bfaux\b|\bfausse|\bfake\b|incorrect|erron|inexact|wrong|altered|manipul"
     r"|doctored|edited|retouch|montage|made with ai|ai[- ]generated|genere par (l')?ia"
     r"|deepfake|scam|arnaque|hoax|canular|misattribut|baseless", FAUX),
    (r"\btrue\b|\bvrai\b|accurate|\bcorrect\b|\bexact\b", VRAI),
]

_FIRST_CLAUSE = re.compile(r"[.:;]\s")


def _simplifie(value: str) -> str:
    """Minuscules, sans accents, apostrophes et espaces normalisés : ``« Plutôt Vrai »`` →
    ``"plutot vrai"``."""
    text = unicodedata.normalize("NFD", value.strip().lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("’", "'").replace("«", "").replace("»", "")
    return re.sub(r"\s+", " ", text).strip(" .!")


def normalise_label(notation: str | None) -> str | None:
    """Notation d'un fact-checker → ``faux`` / ``trompeur`` / ``vrai`` / ``non_verifiable``.

    ``None`` si la notation est vide, hors du vrai / faux (satire) ou non reconnue.
    """
    if not notation:
        return None
    text = _simplifie(notation)
    if text in TABLE:
        return TABLE[text]
    first_clause = _FIRST_CLAUSE.split(text + " ", maxsplit=1)[0]
    if first_clause in TABLE:
        return TABLE[first_clause]
    for pattern, label in KEYWORDS:
        if re.search(pattern, first_clause):
            return label
    return None


def projection_binaire(label: str | None) -> int | None:
    """1 = désinformation (faux, trompeur), 0 = vrai, ``None`` sinon."""
    return BINAIRE.get(label) if label else None


def etiquette(source: str, notation: str | None,
              proxy_vrai_sources: list[str] | tuple[str, ...] = ()) -> dict:
    """Colonnes ``label``, ``label_binaire``, ``label_origine`` d'une publication.

    - une notation de fact-checker reconnue → ``label_origine = "fact_check"`` ;
    - sinon, si la source figure dans ``proxy_vrai_sources`` (contenus de médias considérés
      comme fiables), ``vrai`` par **proxy** → ``label_origine = "proxy"`` ;
    - sinon, pas de label.

    La liste des sources « proxy » est vide par défaut : ce choix de modélisation est un
    paramètre (``LABEL_PROXY_VRAI_SOURCES``), pas une règle cachée dans le code.
    """
    label = normalise_label(notation)
    if label is not None:
        origine = "fact_check"
    elif notation is None and source in proxy_vrai_sources:
        label, origine = VRAI, "proxy"
    else:
        origine = None
    return {"label": label, "label_binaire": projection_binaire(label), "label_origine": origine}
