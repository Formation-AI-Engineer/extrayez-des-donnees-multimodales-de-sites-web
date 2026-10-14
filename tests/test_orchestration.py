"""Fonctions des tâches du DAG et suivi des tâches (sans Airflow ni base)."""

from datetime import UTC, datetime

import pytest

from checkit import orchestration
from checkit.extract.storage import write_jsonl
from checkit.load.metrics import metrique

RUN = "20261007T100000Z"


def test_extrait_counts_items(monkeypatch, settings):
    def fake_extract(run_id, client):
        client.request_count = 3
        client.requests_by_domain.update({"newsdata.io": 2, "img.site.fr": 1})
        return write_jsonl("newsdata", run_id, [{"a": 1}, {"a": 2}], settings)

    monkeypatch.setitem(orchestration.EXTRACTORS, "newsdata", fake_extract)

    assert orchestration.extrait("newsdata", RUN) == {
        "source": "newsdata", "run_id": RUN, "elements": 2, "fichier": f"{RUN}.jsonl",
        "requetes_http": 3, "requetes_par_domaine": {"newsdata.io": 2, "img.site.fr": 1}}


def test_transform_requires_minimum_sources(monkeypatch, settings):
    write_jsonl("newsdata", RUN, [{"a": 1}], settings)
    monkeypatch.setattr(orchestration, "transforme", lambda *a: pytest.fail("ne doit pas tourner"))

    with pytest.raises(RuntimeError, match="1 source"):
        orchestration.transforme_lot(RUN, settings)


def test_transform_runs_without_a_failed_source(monkeypatch, settings, caplog):
    for source in ("factcheck", "newsdata"):
        write_jsonl(source, RUN, [{"a": 1}], settings)
    rapport = {"entrees": {"factcheck": 1, "newsdata": 1}, "sorties": {"newsdata": 1},
               "rejets": {"date absente ou invalide": 1}, "images_valides": 0}
    monkeypatch.setattr(orchestration, "transforme", lambda run_id, s: rapport)

    result = orchestration.transforme_lot(RUN, settings)

    assert result == {"run_id": RUN, "sources": ["factcheck", "newsdata"], "entrees": 2,
                      "publications": 1, "rejets": 1, "images_valides": 0}
    assert "sans : globalvoices" in caplog.text


class FakeTI:
    dag_id, run_id, task_id = "checkit_multimodal_etl", "manual__2026-10-14", "merge_publications"
    start_date = datetime(2026, 10, 14, 8, 0, tzinfo=UTC)

    def __init__(self, xcoms):
        self.xcoms = xcoms

    def xcom_pull(self, task_ids):
        return self.xcoms.get(task_ids)


def test_metrique_on_success_reads_task_result():
    ti = FakeTI({"merge_publications": {"run_id": RUN, "publications_inserees": 5, "rejets": 1}})

    ligne = metrique({"ti": ti}, "succes")

    assert (ligne["task_id"], ligne["lot_id"], ligne["statut"]) == ("merge_publications", RUN,
                                                                     "succes")
    assert (ligne["nb_entrees"], ligne["nb_sorties"]) == (None, 5)
    assert ligne["debut"] == FakeTI.start_date


def test_metrique_on_failure_keeps_error_and_lot():
    ti = FakeTI({"prepare_lot": RUN})

    ligne = metrique({"ti": ti, "exception": RuntimeError("clé invalide")}, "echec")

    assert (ligne["lot_id"], ligne["statut"], ligne["nb_sorties"]) == (RUN, "echec", None)
    assert "clé invalide" in ligne["details"]
