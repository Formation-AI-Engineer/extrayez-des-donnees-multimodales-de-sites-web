"""Chargement dans l'entrepôt.

Les tests d'intégration tournent sur l'entrepôt local (docker compose) **dans une transaction
annulée à la fin** : ils ne laissent aucune trace. Ils sont ignorés si l'entrepôt est injoignable.
"""

import pandas as pd
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from checkit.config import Settings
from checkit.load import __main__ as cli
from checkit.load.merge import fusionne
from checkit.load.staging import STG_PUBLICATIONS, charge_staging, colonnes_staging
from checkit.load.warehouse import cree_schema, date_collecte, dernier_lot_transforme, get_engine
from checkit.transform.export import exporte
from checkit.transform.schema import COLUMNS, empty_row

RUN = "20261007T100000Z"
CLE = "cle-de-test"


def publication(pid: str, source: str = "newsdata", **values) -> dict:
    row = empty_row() | {
        "publication_id": pid, "source": source, "extraction_run_id": RUN,
        "source_type": {"newsdata": "presse", "factcheck": "fact_check",
                        "globalvoices": "media_citoyen"}[source],
        "collected_at": "2026-10-07T10:00:00Z", "url": f"https://site.fr/{pid}",
        "domaine": "site.fr", "titre": f"Titre {pid}", "contenu": "Un contenu assez long.",
        "langue": "fr", "date_publication": "2026-10-06T08:00:00Z", "image_statut": "absente",
        "longueur_texte": 30, "a_label": False, "a_image": False, "empreinte_contenu": pid * 4,
    }
    return row | values


def lot(settings: Settings) -> None:
    """Exporte un petit lot transformé : un article illustré, une allégation vérifiée, un rejet."""
    df = pd.DataFrame([
        publication("a" * 16, auteur="Jeanne Martin", image_statut="controlee",
                    image_url="https://site.fr/a.jpg", image_format="JPEG", image_largeur=800,
                    image_hauteur=450, image_valide=True, a_image=True),
        publication("b" * 16, source="factcheck", auteur="Personne citée",
                    verdict_original="Faux", verdict_titre="Non, ce n'est pas vrai",
                    verificateur="Factuel AFP", url_verification="https://afp.com/v",
                    label="faux", label_binaire=1, label_origine="fact_check", a_label=True),
    ], columns=list(COLUMNS))
    rejets = pd.DataFrame([{"publication_id": "c" * 16, "source": "factcheck",
                            "extraction_run_id": RUN, "url": "https://site.fr/c",
                            "titre": "Sans date", "motif": "date absente ou invalide"}])
    rapport = {"run_id": RUN, "entrees": {"factcheck": 2, "newsdata": 1},
               "rejets": {"date absente ou invalide": 1},
               "sorties": {"factcheck": 1, "newsdata": 1}}
    exporte(df, rejets, rapport, RUN, settings)


# --- tests unitaires (sans base) ---

def test_staging_columns_follow_transform_schema():
    publications = colonnes_staging()[STG_PUBLICATIONS]
    assert list(publications) == list(COLUMNS)
    assert publications["collected_at"] == "timestamptz"
    assert publications["image_valide"] == "boolean"
    assert publications["label_binaire"] == "bigint"


def test_date_collecte_is_utc():
    assert date_collecte(RUN).isoformat() == "2026-10-07T10:00:00+00:00"


def test_dernier_lot_transforme(settings):
    with pytest.raises(FileNotFoundError):
        dernier_lot_transforme(settings)
    lot(settings)
    assert dernier_lot_transforme(settings) == RUN


def test_merge_refuses_without_encryption_key(settings):
    with pytest.raises(ValueError, match="WAREHOUSE_ENCRYPTION_KEY"):
        fusionne(None, RUN, settings)


def test_cli_failure_gives_exit_code_1(monkeypatch):
    def absent(settings=None):
        raise FileNotFoundError("Aucun lot transformé")

    monkeypatch.setattr(cli, "dernier_lot_transforme", absent)
    assert cli.main([]) == 1


# --- tests d'intégration (entrepôt local, transaction annulée) ---

@pytest.fixture
def warehouse(tmp_path):
    """Connexion au rôle d'écriture, dans une transaction annulée à la fin du test."""
    settings = Settings(data_dir=tmp_path / "data", warehouse_encryption_key=CLE)
    engine = get_engine("etl", settings)
    try:
        conn = engine.connect()
    except OperationalError:
        pytest.skip("entrepôt PostgreSQL injoignable (docker compose up -d warehouse-db)")
    transaction = conn.begin()
    cree_schema(conn)
    lot(settings)
    yield conn, settings
    transaction.rollback()
    conn.close()


def count(conn, table: str, where: str = "true") -> int:
    return conn.execute(text(f"SELECT count(*) FROM {table} WHERE {where}")).scalar_one()


def test_load_lot_into_normalized_tables(warehouse):
    conn, settings = warehouse

    staged = charge_staging(conn, RUN, settings)
    merged = fusionne(conn, RUN, settings)

    assert staged == {"stg_publications": 2, "stg_rejets": 1}
    assert merged == {"publications_inserees": 2, "publications_modifiees": 0, "images": 1,
                      "verifications": 1, "labels": 1, "rejets": 1}
    lot_row = conn.execute(text(
        "SELECT nb_entrees, nb_rejets, nb_publications, rapport->>'run_id' "
        "FROM lots_extraction WHERE lot_id = :lot"), {"lot": RUN}).one()
    assert tuple(lot_row) == (3, 1, 2, RUN)
    verif = conn.execute(text(
        "SELECT v.nom, l.categorie, l.cible_binaire FROM verifications vf "
        "JOIN verificateurs v USING (verificateur_id) JOIN labels l USING (publication_id) "
        "WHERE publication_id = :pid"), {"pid": "b" * 16}).one()
    assert tuple(verif) == ("Factuel AFP", "faux", 1)
    assert count(conn, STG_PUBLICATIONS) == 0  # staging vidé après fusion


def test_author_is_encrypted(warehouse):
    conn, settings = warehouse
    charge_staging(conn, RUN, settings)
    fusionne(conn, RUN, settings)

    chiffre, clair = conn.execute(text(
        "SELECT auteur_chiffre, public.pgp_sym_decrypt(auteur_chiffre, :cle) FROM publications "
        "WHERE publication_id = :pid"), {"cle": CLE, "pid": "a" * 16}).one()
    assert b"Jeanne Martin" not in bytes(chiffre)
    assert clair == "Jeanne Martin"


def test_replaying_a_lot_changes_nothing(warehouse):
    conn, settings = warehouse
    charge_staging(conn, RUN, settings)
    fusionne(conn, RUN, settings)

    charge_staging(conn, RUN, settings)
    merged = fusionne(conn, RUN, settings)

    assert merged["publications_inserees"] == merged["publications_modifiees"] == 0
    assert count(conn, "publications", f"lot_id = '{RUN}'") == 2
    assert count(conn, "images", "publication_id = 'aaaaaaaaaaaaaaaa'") == 1
    assert count(conn, "rejets", f"lot_id = '{RUN}'") == 1


def test_reader_role_cannot_read_staging(warehouse):
    conn, settings = warehouse
    charge_staging(conn, RUN, settings)

    can_read = conn.execute(text(
        "SELECT has_table_privilege(:reader, 'checkit.stg_publications', 'SELECT'), "
        "has_table_privilege(:reader, 'checkit.publications', 'SELECT')"),
        {"reader": settings.warehouse_reader_user}).one()
    assert tuple(can_read) == (False, True)


def test_merge_refuses_staging_of_another_lot(warehouse):
    conn, settings = warehouse
    charge_staging(conn, RUN, settings)

    with pytest.raises(ValueError, match="Staging incohérent"):
        fusionne(conn, "20261008T000000Z", settings)


def test_merge_refuses_empty_staging(warehouse):
    """Fusion relancée seule : le staging a été vidé, elle ne doit rien effacer."""
    conn, settings = warehouse
    charge_staging(conn, RUN, settings)
    fusionne(conn, RUN, settings)

    with pytest.raises(ValueError, match="relancer load_staging"):
        fusionne(conn, RUN, settings)
    assert count(conn, "rejets", f"lot_id = '{RUN}'") == 1


def test_rejected_image_keeps_its_real_format(warehouse):
    """Une image refusée pour son format (ex. AVIF) se charge avec ce format (bug du 15/10)."""
    conn, settings = warehouse
    df = pd.DataFrame([publication(
        "d" * 16, image_statut="controlee", image_url="https://site.fr/d.avif",
        image_format="AVIF", image_largeur=600, image_hauteur=400, image_valide=False,
        image_rejet="format non autorisé : AVIF")], columns=list(COLUMNS))
    rapport = {"run_id": RUN, "entrees": {"newsdata": 1}, "rejets": {}, "sorties": {"newsdata": 1}}
    exporte(df, pd.DataFrame(), rapport, RUN, settings)
    charge_staging(conn, RUN, settings)

    assert fusionne(conn, RUN, settings)["images"] == 1
    assert conn.execute(text("SELECT format, valide FROM images WHERE publication_id = :p"),
                        {"p": "d" * 16}).one() == ("AVIF", False)
