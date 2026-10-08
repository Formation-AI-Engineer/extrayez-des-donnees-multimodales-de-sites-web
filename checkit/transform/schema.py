"""Schéma commun d'une publication après transformation (une ligne = une publication).

Source unique de vérité : l'ordre et le type des colonnes de l'export Parquet, et la documentation
du modèle de données (L4 : rôle de chaque champ dans le cas d'usage).

Rôles : ``classification`` (cible ou variable explicative), ``NLP`` (texte à analyser), ``vision``
(image à analyser), ``traçabilité`` (provenance, rejouabilité), ``droits`` (licence, attribution),
``qualité`` (contrôles, KPI).
"""

from typing import NamedTuple


class Column(NamedTuple):
    dtype: str  # type pandas de l'export
    role: str
    description: str


COLUMNS: dict[str, Column] = {
    # --- identification et provenance ---
    "publication_id": Column("string", "traçabilité",
                             "Identifiant stable : empreinte de (source, url)"),
    "source": Column("string", "traçabilité", "Extracteur : factcheck, newsdata, globalvoices"),
    "source_type": Column("string", "classification",
                          "Nature de la source : fact_check, presse, media_citoyen"),
    "extraction_run_id": Column("string", "traçabilité", "Lot d'extraction (nom du JSONL brut)"),
    "collected_at": Column("datetime64[ns, UTC]", "traçabilité", "Date de collecte (UTC)"),
    "url": Column("string", "traçabilité", "URL de la publication (article ou vérification)"),
    "domaine": Column("string", "classification", "Domaine de l'URL (ex. ladepeche.fr)"),
    # --- contenu textuel ---
    "titre": Column("string", "NLP", "Titre de l'article, ou texte de l'allégation vérifiée"),
    "contenu": Column("string", "NLP", "Texte nettoyé (description ou article complet)"),
    "langue": Column("string", "NLP", "Code ISO 639-1 (fr, en)"),
    "date_publication": Column("datetime64[ns, UTC]", "classification",
                               "Date de publication (ou de l'allégation), UTC"),
    "auteur": Column("string", "droits",
                     "Auteur (attribution CC BY) ou personne à l'origine de l'allégation"),
    "editeur": Column("string", "classification", "Média ou site qui publie"),
    "licence_texte": Column("string", "droits", "Licence du texte si connue (ex. CC BY 3.0)"),
    "licence_texte_url": Column("string", "droits", "Lien vers la licence du texte"),
    # --- image ---
    "image_url": Column("string", "traçabilité", "URL d'origine de l'image"),
    "image_path": Column("string", "vision", "Fichier stocké (relatif à data/), si licence libre"),
    "image_sha256": Column("string", "qualité", "Empreinte du contenu de l'image"),
    "image_format": Column("string", "vision", "JPEG, PNG, WEBP…"),
    "image_largeur": Column("Int64", "vision", "Largeur en pixels"),
    "image_hauteur": Column("Int64", "vision", "Hauteur en pixels"),
    "image_licence": Column("string", "droits", "Licence de l'image d'après sa légende"),
    "image_statut": Column("string", "qualité",
                           "stockee, controlee, non_telechargee, absente, invalide"),
    "image_valide": Column("boolean", "vision",
                           "Image exploitable : lisible, intacte, format et taille corrects, "
                           "propre à la publication (pas un visuel générique)"),
    "image_rejet": Column("string", "qualité", "Motif du rejet de l'image (vide si valide)"),
    # --- vérification (fact-check) ---
    "verdict_original": Column("string", "traçabilité", "Notation du fact-checker, telle quelle"),
    "verdict_titre": Column("string", "traçabilité",
                            "Titre de l'article de vérification (révèle souvent le verdict : "
                            "à exclure des variables d'entraînement)"),
    "verificateur": Column("string", "traçabilité", "Fact-checker (ex. Factuel AFP)"),
    "url_verification": Column("string", "traçabilité", "Article de vérification"),
    "date_verification": Column("datetime64[ns, UTC]", "traçabilité", "Date de la vérification"),
    # --- label (cible de classification) ---
    "label": Column("string", "classification",
                    "Label normalisé : faux, trompeur, vrai, non_verifiable"),
    "label_binaire": Column("Int64", "classification",
                            "Cible binaire : 1 = désinformation (faux, trompeur), 0 = vrai"),
    "label_origine": Column("string", "classification",
                            "fact_check (notation d'un fact-checker) ou proxy (source réputée "
                            "fiable)"),
    # --- colonnes générées ---
    "longueur_texte": Column("Int64", "qualité", "Nombre de caractères du titre et du contenu"),
    "a_label": Column("boolean", "classification", "La publication a un label"),
    "a_image": Column("boolean", "vision", "La publication a une image valide"),
    "empreinte_contenu": Column("string", "qualité",
                                "SHA-256 du titre, du contenu et de l'image (dédoublonnage)"),
}


def empty_row() -> dict:
    """Ligne vide (toutes les colonnes à ``None``), à compléter par le mapping d'une source."""
    return dict.fromkeys(COLUMNS)
