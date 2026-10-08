"""Validation des images et de leur association au texte.

L'extraction a déjà contrôlé chaque image (HTTP, Pillow, empreinte) ; l'étape 3 **revérifie** ce
qui sera utilisé pour l'entraînement, sans réseau :

- ``valide_image()`` (une publication) : fichier stocké présent, lisible, intact (même SHA-256),
  format autorisé, dimensions suffisantes. Une image contrôlée mais non stockée (droits) est jugée
  sur les métadonnées relevées à l'extraction ;
- ``verifie_association()`` (tout le lot) : écarte les images **génériques** (logo, image
  d'attente, même image sur plusieurs articles), qui ne décrivent pas la publication.

L'association texte-image est garantie **par construction** : l'image vient de la même entrée
que le texte (champ de l'article NewsData, première image du corps d'un article Global Voices).

Résultat : ``image_valide`` (booléen) et ``image_rejet`` (motif, ``None`` si valide).
"""

import hashlib
import re

import pandas as pd
from PIL import Image

from checkit.config import Settings, get_settings
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

FORMATS_AUTORISES = {"JPEG", "PNG", "WEBP"}

# Nom de fichier typique d'une image qui n'illustre pas l'article
GENERIQUE = re.compile(r"(?<![a-z])(?:logo|placeholder|default|lazy|avatar|icon|sprite|blank"
                       r"|spacer|no[-_]?image|pixel)(?![a-z])", re.IGNORECASE)

# Au-delà de ce nombre d'articles différents, une même image est un visuel générique
MAX_ARTICLES_PAR_IMAGE = 2

MOTIFS_STATUT = {
    "absente": "pas d'image",
    "non_telechargee": "non téléchargée (licence non libre)",
    "invalide": "invalide à l'extraction",
}


def _controle_metadonnees(fmt: str | None, largeur, hauteur, settings: Settings) -> str | None:
    if fmt not in FORMATS_AUTORISES:
        return f"format non autorisé : {fmt}"
    if pd.isna(largeur) or pd.isna(hauteur):
        return "dimensions inconnues"
    if min(largeur, hauteur) < settings.image_min_side:
        return f"trop petite : {largeur}×{hauteur}"
    return None


def valide_image(row: dict, settings: Settings | None = None) -> dict:
    """``{"image_valide": bool, "image_rejet": motif | None}`` pour une publication."""
    settings = settings or get_settings()
    statut = row.get("image_statut")
    if statut in MOTIFS_STATUT:
        return {"image_valide": False, "image_rejet": MOTIFS_STATUT[statut]}

    if statut == "stockee":
        path = settings.data_path / row["image_path"]
        if not path.is_file():
            return {"image_valide": False, "image_rejet": "fichier absent"}
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != row.get("image_sha256"):
            return {"image_valide": False, "image_rejet": "fichier modifié (empreinte)"}
        try:
            with Image.open(path) as img:
                img.verify()
            with Image.open(path) as img:
                fmt, largeur, hauteur = img.format, img.width, img.height
        except Exception as exc:  # noqa: BLE001 — fichier illisible = rejet, pas un crash
            return {"image_valide": False, "image_rejet": f"illisible : {type(exc).__name__}"}
    else:  # "controlee" : vérifiée à l'extraction, non stockée
        fmt, largeur, hauteur = row.get("image_format"), row.get("image_largeur"), \
            row.get("image_hauteur")

    motif = _controle_metadonnees(fmt, largeur, hauteur, settings)
    return {"image_valide": motif is None, "image_rejet": motif}


def verifie_association(df: pd.DataFrame) -> pd.DataFrame:
    """Invalide les images génériques : nom de fichier typique, ou même image (empreinte,
    sinon URL) sur plus de ``MAX_ARTICLES_PAR_IMAGE`` articles différents."""
    df = df.copy()
    valides = df["image_valide"].fillna(False).astype(bool)

    nom = df["image_url"].fillna("").str.rsplit("/", n=1).str[-1]
    generique = valides & nom.str.contains(GENERIQUE)

    cle = df["image_sha256"].fillna(df["image_url"])
    nb_articles = df.groupby(cle)["url"].transform("nunique")
    partagee = valides & cle.notna() & (nb_articles > MAX_ARTICLES_PAR_IMAGE)

    df.loc[generique, "image_rejet"] = "image générique (nom de fichier)"
    df.loc[partagee & ~generique, "image_rejet"] = \
        "image générique (" + nb_articles[partagee & ~generique].astype(str) + " articles)"
    df.loc[generique | partagee, "image_valide"] = False
    logger.info("association texte-image : %d images génériques écartées",
                int((generique | partagee).sum()))
    return df
