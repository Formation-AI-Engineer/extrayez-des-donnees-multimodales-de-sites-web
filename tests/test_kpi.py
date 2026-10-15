"""KPI du pipeline et alertes.

``evalue_alertes`` est testé sans base ; ``kpis_lot`` sur l'entrepôt local, dans une transaction
annulée à la fin (test ignoré si l'entrepôt est injoignable).
"""

import contextlib
import json
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from checkit import orchestration
from checkit.config import Settings
from checkit.kpi import evalue_alertes, kpis_lot
from checkit.load.warehouse import cree_schema, get_engine

LOT = "20991231T100000Z"


def kpis(**values) -> dict:
    """KPI d'un lot sans problème, modifiables par argument."""
    return {"sources_attendues": 3, "sources_extraites": 3,
            "sources": ["factcheck", "globalvoices", "newsdata"], "sources_manquantes": [],
            "taches_en_echec": [],
            "taux_valides": 0.95, "taux_doublons": 0.02, "taux_images_valides": 0.6,
            "part_classe_minoritaire": 0.3, "durees_taches_s": {"transform": 2.0},
            "credits_newsdata_jour": 20} | values


def gravites(alertes: list[dict]) -> dict[str, str]:
    return {a["kpi"]: a["gravite"] for a in alertes}


def test_no_alert_for_a_healthy_lot(settings):
    assert evalue_alertes(kpis(), {"transform": (1.5, 5)}, settings) == []


def test_missing_source_and_failed_task_are_critical(settings):
    alertes = evalue_alertes(kpis(sources_extraites=2, sources=["globalvoices", "newsdata"],
                                  sources_manquantes=["factcheck"],
                                  taches_en_echec=["extract_factcheck"]), {}, settings)

    assert gravites(alertes) == {"sources_extraites": "critique", "taches_en_echec": "critique"}
    assert alertes[0]["message"] == "Lot incomplet : 2 source(s) sur 3, il manque Google Fact Check"
    assert alertes[1]["message"] == "Étape(s) en échec : Extraction Google Fact Check"


def test_quality_thresholds(settings):
    alertes = evalue_alertes(kpis(taux_valides=0.5, taux_doublons=0.4, taux_images_valides=0.2,
                                  part_classe_minoritaire=0.05), {}, settings)

    assert gravites(alertes) == {
        "taux_valides": "critique", "taux_doublons": "avertissement",
        "taux_images_valides": "avertissement", "part_classe_minoritaire": "avertissement"}


def test_slow_task_needs_enough_history_and_a_real_gap(settings):
    slow = kpis(durees_taches_s={"transform": 300.0})

    assert evalue_alertes(slow, {"transform": (100.0, 2)}, settings) == []  # historique trop court
    assert gravites(evalue_alertes(slow, {"transform": (100.0, 3)}, settings)) == {
        "duree:transform": "avertissement"}
    # 0 s → 2 s : « plus de 2 fois » mais insignifiant (bug du 15/10)
    assert evalue_alertes(kpis(durees_taches_s={"transform": 2.0}), {"transform": (0.4, 5)},
                          settings) == []


def test_newsdata_quota(settings):
    alertes = evalue_alertes(kpis(credits_newsdata_jour=170), {}, settings)

    assert gravites(alertes) == {"credits_newsdata_jour": "avertissement"}
    assert "170 crédits sur 200" in alertes[0]["message"]


@pytest.fixture
def warehouse(tmp_path):
    settings = Settings(data_dir=tmp_path / "data")
    engine = get_engine("etl", settings)
    try:
        conn = engine.connect()
    except OperationalError:
        pytest.skip("entrepôt PostgreSQL injoignable (docker compose up -d warehouse-db)")
    transaction = conn.begin()
    cree_schema(conn)
    yield conn, settings
    transaction.rollback()
    conn.close()


def metrique(conn, task_id, debut, fin, statut="succes", details=None):
    conn.execute(text(
        "INSERT INTO metriques_taches (dag_id, dag_run_id, task_id, lot_id, debut, fin, statut, "
        "details) VALUES ('checkit_multimodal_etl', 'test', :task, :lot, :debut, :fin, :statut, "
        "CAST(:details AS jsonb))"),
        {"task": task_id, "lot": LOT, "debut": debut, "fin": fin, "statut": statut,
         "details": json.dumps(details or {})})


def test_kpis_lot_from_warehouse(warehouse):
    conn, settings = warehouse
    rapport = {"entrees": {"newsdata": 8, "globalvoices": 2},
               "rejets": {"doublon (URL)": 1, "date absente ou invalide": 1},
               "sorties": {"newsdata": 7, "globalvoices": 1},
               "labels": {"aucun": 6, "faux": 1, "vrai": 1}, "images_valides": 3,
               "images_rejetees": {"pas d'image": 2, "trop petite : 80×80": 3}}
    conn.execute(text(
        "INSERT INTO lots_extraction (lot_id, date_collecte, nb_entrees, nb_rejets, "
        "nb_publications, rapport) VALUES (:lot, :d, 10, 2, 8, CAST(:r AS jsonb))"),
        {"lot": LOT, "d": datetime(2099, 12, 31, 10, tzinfo=UTC), "r": json.dumps(rapport)})

    def t(minute, second=0):
        return datetime(2099, 12, 31, 10, minute, second, tzinfo=UTC)

    metrique(conn, "extract_newsdata", t(0), t(2), details={
        "requetes_http": 12, "requetes_par_domaine": {"newsdata.io": 10, "img.fr": 2}})
    metrique(conn, "merge_publications", t(3), t(3, 30), statut="echec")
    metrique(conn, "merge_publications", t(50), t(50, 1))  # relance réussie, bien plus tard
    metrique(conn, "controle_qualite", t(4), t(4, 1), statut="echec")  # ne se juge pas lui-même

    k = kpis_lot(conn, LOT, settings)

    assert (k["taux_valides"], k["taux_doublons"], k["rejets"], k["doublons"]) == (0.8, 0.1, 1, 1)
    assert (k["images_proposees"], k["taux_images_valides"]) == (6, 0.5)
    assert (k["couverture_labels"], k["part_classe_minoritaire"]) == (0.25, 0.5)
    assert k["taches_en_echec"] == []  # la relance a réparé l'échec
    assert k["duree_run_s"] == 210  # 1re exécution de chaque tâche : 10:00 → 10:03:30
    assert k["durees_taches_s"]["merge_publications"] == 30.0
    assert (k["requetes_http"], k["credits_newsdata_jour"]) == ({"newsdata": 12}, 10)


# --- tâche de contrôle du DAG ---

def insere_lot(conn, entrees: dict) -> None:
    sorties = sum(entrees.values())
    rapport = {"entrees": entrees, "rejets": {}, "sorties": entrees,
               "labels": {"aucun": sorties - 4, "faux": 2, "vrai": 2}, "images_valides": 1,
               "images_rejetees": {"pas d'image": sorties - 1}}
    conn.execute(text(
        "INSERT INTO lots_extraction (lot_id, date_collecte, nb_entrees, nb_rejets, "
        "nb_publications, rapport) VALUES (:lot, now(), :n, 0, :n, CAST(:r AS jsonb))"),
        {"lot": LOT, "n": sorties, "r": json.dumps(rapport)})


@pytest.fixture
def controle(warehouse, monkeypatch):
    """``controle_lot`` écrit dans la transaction du test (annulée à la fin)."""
    conn, settings = warehouse

    class Engine:
        def begin(self):
            return contextlib.nullcontext(conn)

    monkeypatch.setattr(orchestration, "get_engine", lambda role: Engine())
    return conn, settings


def alertes_du_lot(conn, lot=LOT) -> dict[str, str]:
    return dict(conn.execute(text("SELECT kpi, gravite FROM alertes WHERE lot_id = :lot"),
                             {"lot": lot}).all())


def test_controle_passes_a_complete_lot(controle):
    conn, settings = controle
    insere_lot(conn, {"factcheck": 10, "globalvoices": 10, "newsdata": 10})

    result = orchestration.controle_lot(LOT, "manual__test", settings)

    assert (result["alertes_critiques"], result["publications"]) == (0, 30)
    assert alertes_du_lot(conn) == {}
    assert conn.execute(text("SELECT nb_critiques FROM kpi_lots WHERE lot_id = :lot"),
                        {"lot": LOT}).scalar_one() == 0


def test_controle_fails_run_when_a_source_is_missing(controle):
    conn, settings = controle
    insere_lot(conn, {"globalvoices": 10, "newsdata": 10})

    with pytest.raises(RuntimeError, match="Lot incomplet : 2 source"):
        orchestration.controle_lot(LOT, "manual__test", settings)

    assert alertes_du_lot(conn) == {"sources_extraites": "critique"}  # enregistrée malgré l'échec


def test_controle_replaces_previous_alerts(controle):
    conn, settings = controle
    insere_lot(conn, {"globalvoices": 10, "newsdata": 10})
    for _ in range(2):
        with pytest.raises(RuntimeError):
            orchestration.controle_lot(LOT, "manual__test", settings)

    assert conn.execute(text("SELECT count(*) FROM alertes WHERE lot_id = :lot"),
                        {"lot": LOT}).scalar_one() == 1


def test_controle_fails_when_lot_was_not_loaded(controle):
    conn, settings = controle

    with pytest.raises(RuntimeError, match="absent de l'entrepôt"):
        orchestration.controle_lot(LOT, "manual__test", settings)

    assert alertes_du_lot(conn) == {"lot_charge": "critique"}
