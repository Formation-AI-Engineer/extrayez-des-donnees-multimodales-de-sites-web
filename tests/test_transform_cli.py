import pytest

from checkit.transform import __main__ as cli


@pytest.fixture
def fake_transforme(monkeypatch):
    calls = []

    def transforme(run_id=None):
        calls.append(run_id)
        return {"run_id": run_id or "20261007T155606Z", "entrees": {"newsdata": 2},
                "rejets": {}, "sorties": {"newsdata": 2}, "labels": {"aucun": 2},
                "images_valides": 1, "fichiers": {"rapport": "processed/rapports/x.json"}}

    monkeypatch.setattr(cli, "transforme", transforme)
    return calls


def test_latest_run_by_default(fake_transforme, capsys):
    assert cli.main([]) == 0
    assert fake_transforme == [None]
    assert "lot 20261007T155606Z" in capsys.readouterr().out


def test_explicit_run_id(fake_transforme):
    assert cli.main(["--run-id", "20261001T000000Z"]) == 0
    assert fake_transforme == ["20261001T000000Z"]


def test_failure_gives_exit_code_1(monkeypatch):
    def broken(run_id=None):
        raise FileNotFoundError("Aucun fichier brut pour le lot 2099")

    monkeypatch.setattr(cli, "transforme", broken)

    assert cli.main(["--run-id", "2099"]) == 1
