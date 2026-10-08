"""Pipeline de transformation d'un lot : lecture → traitement → export.

1. **lecture** : enveloppes JSONL du lot (``mapping.lire_brut``) ;
2. **mapping** : une ligne du schéma commun par élément (``mapping.mapper_source``) ;
3. **nettoyage** : texte, dates, langue (``clean``) ; label (``labels``) ; image (``images``) ;
4. **rejets** : publication inexploitable (sans URL, sans texte, langue ou date invalide) ;
5. **association texte-image**, **colonnes générées**, **dédoublonnage** ;
6. **export** : Parquet + rapport de qualité (``export``).

Chaque étape logue ses entrées, sorties et rejets (avec motif) : ces compteurs alimentent le
rapport de qualité, puis les KPI de l'étape 5.

**Reproductibilité** : aucune étape ne dépend de l'heure d'exécution (une date est jugée
« future » par rapport à sa date de **collecte**), ni de l'ordre des fichiers ; le même lot
donne donc toujours la même sortie.
"""

import hashlib
from collections import Counter

import pandas as pd

from checkit.config import Settings, get_settings, split_csv
from checkit.logging_utils import get_logger
from checkit.transform.clean import nettoie_texte, normalise_date, normalise_langue
from checkit.transform.dedup import deduplique
from checkit.transform.export import exporte
from checkit.transform.images import valide_image, verifie_association
from checkit.transform.labels import etiquette
from checkit.transform.mapping import latest_run_id, lire_brut, mapper_source
from checkit.transform.schema import COLUMNS

logger = get_logger(__name__)

TEXT_FIELDS = ("titre", "contenu", "auteur", "editeur", "verdict_titre", "verificateur")
DATE_FIELDS = ("date_publication", "date_verification")


def nettoie_publication(row: dict, settings: Settings) -> dict:
    """Nettoie une ligne mappée (texte, dates, langue) et calcule label et validité de l'image."""
    row = dict(row)
    collected_at = normalise_date(row["collected_at"])
    row["collected_at"] = collected_at
    for field in TEXT_FIELDS:
        row[field] = nettoie_texte(row[field])
    for field in DATE_FIELDS:
        row[field] = normalise_date(row[field], now=collected_at)
    row["langue"] = normalise_langue(row["langue"])
    row.update(etiquette(row["source"], row["verdict_original"],
                         split_csv(settings.label_proxy_vrai_sources)))
    row.update(valide_image(row, settings))
    return row


def motif_rejet(row: dict, settings: Settings) -> str | None:
    """Motif pour lequel une publication est inexploitable, ``None`` si elle est gardée."""
    if not row["url"]:
        return "pas d'URL"
    texte = " ".join(filter(None, (row["titre"], row["contenu"])))
    if len(texte) < settings.text_min_chars:
        return "texte vide ou trop court"
    if row["langue"] is None:
        return "langue non gérée"
    if row["date_publication"] is None:
        return "date absente ou invalide"
    return None


def empreinte_contenu(titre, contenu, image_sha256) -> str:
    parts = [v if isinstance(v, str) else "" for v in (titre, contenu, image_sha256)]
    return hashlib.sha256("\x1f".join(parts).casefold().encode()).hexdigest()


def genere_colonnes(df: pd.DataFrame) -> pd.DataFrame:
    """Colonnes dérivées : longueur du texte, présence d'un label / d'une image, empreinte."""
    df = df.copy()
    df["longueur_texte"] = df["titre"].fillna("").str.len() + df["contenu"].fillna("").str.len()
    df["a_label"] = df["label"].notna()
    df["a_image"] = df["image_valide"].fillna(False).astype(bool)
    df["empreinte_contenu"] = [empreinte_contenu(t, c, i) for t, c, i in
                               zip(df["titre"], df["contenu"], df["image_sha256"], strict=True)]
    return df


def _compte(df: pd.DataFrame, column: str) -> dict:
    """Effectifs par valeur (``"aucun"`` pour une valeur manquante), triés pour la lisibilité."""
    counts = df[column].astype("string").fillna("aucun").value_counts()
    return {str(k): int(v) for k, v in counts.sort_index().items()}


def transforme(run_id: str | None = None, settings: Settings | None = None) -> dict:
    """Transforme le lot ``run_id`` (défaut : le plus récent) ; renvoie le rapport de qualité."""
    settings = settings or get_settings()
    run_id = run_id or latest_run_id(settings)
    logger.info("=== transformation du lot %s ===", run_id)

    items = lire_brut(run_id, settings)
    rows = [nettoie_publication(mapper_source(item), settings) for item in items]
    logger.info("mapping et nettoyage : %d publications", len(rows))

    gardees, rejets = [], []
    for row in rows:
        motif = motif_rejet(row, settings)
        if motif:
            rejets.append(row | {"motif": motif})
        else:
            gardees.append(row)
    logger.info("contrôles : %d gardées, %d rejetées", len(gardees), len(rejets))

    df = pd.DataFrame(gardees, columns=list(COLUMNS))
    df = genere_colonnes(verifie_association(df))
    df, doublons = deduplique(df)
    rejets_df = pd.concat([pd.DataFrame(rejets), doublons], ignore_index=True)

    rapport = {
        "run_id": run_id,
        "entrees": dict(sorted(Counter(row["source"] for row in rows).items())),
        "rejets": _compte(rejets_df, "motif"),
        "sorties": _compte(df, "source"),
        "labels": _compte(df, "label"),
        "label_origine": _compte(df, "label_origine"),
        "images_valides": int(df["a_image"].sum()),
        "images_rejetees": _compte(df[~df["a_image"]], "image_rejet"),
        "langues": _compte(df, "langue"),
    }
    rapport["fichiers"] = exporte(df, rejets_df, rapport, run_id, settings)
    logger.info("lot %s : %d entrées → %d publications (%d rejets)", run_id, len(rows), len(df),
                len(rejets_df))
    return rapport

