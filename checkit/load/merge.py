"""Fusion des tables de transit dans le modèle normalisé (une table par entité du L4).

Idempotente, en une transaction (celle de l'appelant) :

1. ``lots_extraction`` : upsert du lot et de son rapport de qualité ;
2. ``publications`` : upsert (``INSERT … ON CONFLICT``) ; une publication déjà connue n'est mise à
   jour que si son contenu a changé (empreinte) et garde le lot de sa 1re collecte ; l'auteur est
   **chiffré** (``pgp_sym_encrypt``) avec une clé qui ne quitte pas la configuration ;
3. ``images``, ``verifications``, ``labels`` (0..1 par publication) : remplacés pour les
   publications du lot ; ``verificateurs`` complété ;
4. ``rejets`` : remplacés pour le lot ;
5. tables de transit vidées (plus de nom d'auteur en clair).

Rejouer un lot laisse l'entrepôt inchangé.
"""

import json

from sqlalchemy import Connection, text

from checkit.config import Settings, get_settings
from checkit.load.warehouse import date_collecte, lit_rapport
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

UPSERT_LOT = """
INSERT INTO lots_extraction (lot_id, date_collecte, nb_entrees, nb_rejets, nb_publications, rapport)
VALUES (:lot, :date_collecte, :nb_entrees, :nb_rejets, :nb_publications, CAST(:rapport AS jsonb))
ON CONFLICT (lot_id) DO UPDATE SET
    date_collecte = EXCLUDED.date_collecte, nb_entrees = EXCLUDED.nb_entrees,
    nb_rejets = EXCLUDED.nb_rejets, nb_publications = EXCLUDED.nb_publications,
    rapport = EXCLUDED.rapport, charge_le = now()
"""

UPSERT_PUBLICATIONS = """
INSERT INTO publications (publication_id, source_id, lot_id, collecte_le, url, domaine, titre,
    contenu, langue, date_publication, auteur_chiffre, editeur, licence_texte, licence_texte_url,
    longueur_texte, empreinte_contenu)
SELECT publication_id, source, extraction_run_id, collected_at, url, domaine, titre,
    contenu, langue, date_publication, public.pgp_sym_encrypt(auteur, :cle), editeur,
    licence_texte, licence_texte_url, longueur_texte, empreinte_contenu
FROM stg_publications
ON CONFLICT (publication_id) DO UPDATE SET
    url = EXCLUDED.url, domaine = EXCLUDED.domaine, titre = EXCLUDED.titre,
    contenu = EXCLUDED.contenu, langue = EXCLUDED.langue,
    date_publication = EXCLUDED.date_publication, auteur_chiffre = EXCLUDED.auteur_chiffre,
    editeur = EXCLUDED.editeur, licence_texte = EXCLUDED.licence_texte,
    licence_texte_url = EXCLUDED.licence_texte_url, longueur_texte = EXCLUDED.longueur_texte,
    empreinte_contenu = EXCLUDED.empreinte_contenu, modifie_le = now()
WHERE publications.empreinte_contenu <> EXCLUDED.empreinte_contenu
RETURNING (xmax = 0) AS inseree
"""

# Entités 0..1 rattachées à une publication : remplacées pour les publications du lot
DU_LOT = "publication_id IN (SELECT publication_id FROM stg_publications)"

INSERT_VERIFICATEURS = """
INSERT INTO verificateurs (nom)
SELECT DISTINCT verificateur FROM stg_publications WHERE verificateur IS NOT NULL
ON CONFLICT (nom) DO NOTHING
"""

INSERT_ENFANTS = {
    "images": """
INSERT INTO images (publication_id, url, fichier, sha256, format, largeur, hauteur, licence,
    statut, valide, motif_rejet)
SELECT publication_id, image_url, image_path, image_sha256, image_format, image_largeur,
    image_hauteur, image_licence, image_statut, image_valide, image_rejet
FROM stg_publications WHERE image_statut <> 'absente'
""",
    "verifications": """
INSERT INTO verifications (publication_id, verificateur_id, notation_originale, titre_article,
    url, date_verification)
SELECT s.publication_id, v.verificateur_id, s.verdict_original, s.verdict_titre,
    s.url_verification, s.date_verification
FROM stg_publications s LEFT JOIN verificateurs v ON v.nom = s.verificateur
WHERE s.verdict_original IS NOT NULL
""",
    "labels": """
INSERT INTO labels (publication_id, categorie, cible_binaire, origine)
SELECT publication_id, label, label_binaire, label_origine
FROM stg_publications WHERE label IS NOT NULL
""",
}

INSERT_REJETS = """
INSERT INTO rejets (lot_id, publication_id, source_id, url, titre, motif)
SELECT :lot, publication_id, source, url, titre, motif FROM stg_rejets
"""


def _verifie_lot_staging(conn: Connection, run_id: str) -> None:
    """Refuse de fusionner si les tables de transit contiennent un autre lot."""
    lots = set(conn.execute(text(
        "SELECT DISTINCT extraction_run_id FROM stg_publications "
        "UNION SELECT DISTINCT extraction_run_id FROM stg_rejets")).scalars())
    if lots - {run_id}:
        raise ValueError(f"Staging incohérent : lot(s) {sorted(lots)} au lieu de {run_id}")


def _verifie_staging_complet(conn: Connection, run_id: str, attendues: int) -> None:
    """Refuse de fusionner si le staging ne contient pas tout le lot.

    Cas typique : fusion relancée seule, alors que la précédente a vidé le staging ; elle
    effacerait les rejets du lot sans rien recharger.
    """
    presentes = conn.execute(text("SELECT count(*) FROM stg_publications")).scalar_one()
    if presentes != attendues:
        raise ValueError(f"Staging incomplet pour le lot {run_id} : {presentes} publication(s) "
                         f"au lieu de {attendues} — relancer load_staging avant la fusion")


def fusionne(conn: Connection, run_id: str, settings: Settings | None = None) -> dict[str, int]:
    """Fusionne le lot ``run_id`` (déjà en staging) dans les tables de l'entrepôt."""
    settings = settings or get_settings()
    if not settings.warehouse_encryption_key:
        raise ValueError("WAREHOUSE_ENCRYPTION_KEY manquante : les auteurs ne peuvent pas être "
                         "chiffrés (cf. .env.example)")
    _verifie_lot_staging(conn, run_id)
    rapport = lit_rapport(run_id, settings)
    _verifie_staging_complet(conn, run_id, sum(rapport["sorties"].values()))

    conn.execute(text(UPSERT_LOT), {
        "lot": run_id, "date_collecte": date_collecte(run_id),
        "nb_entrees": sum(rapport["entrees"].values()),
        "nb_rejets": sum(rapport["rejets"].values()),
        "nb_publications": sum(rapport["sorties"].values()),
        "rapport": json.dumps(rapport, ensure_ascii=False),
    })

    inserees = conn.execute(text(UPSERT_PUBLICATIONS),
                            {"cle": settings.warehouse_encryption_key}).scalars().all()
    counts = {"publications_inserees": sum(inserees),
              "publications_modifiees": len(inserees) - sum(inserees)}

    conn.execute(text(INSERT_VERIFICATEURS))
    for table, insert in INSERT_ENFANTS.items():
        conn.execute(text(f"DELETE FROM {table} WHERE {DU_LOT}"))
        counts[table] = conn.execute(text(insert)).rowcount

    conn.execute(text("DELETE FROM rejets WHERE lot_id = :lot"), {"lot": run_id})
    counts["rejets"] = conn.execute(text(INSERT_REJETS), {"lot": run_id}).rowcount

    conn.execute(text("TRUNCATE stg_publications, stg_rejets"))
    logger.info("fusion du lot %s : %s", run_id, counts)
    return counts
