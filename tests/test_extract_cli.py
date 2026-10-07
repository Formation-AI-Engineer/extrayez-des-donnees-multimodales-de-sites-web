from pathlib import Path

import pytest

from checkit.extract import __main__ as cli


@pytest.fixture
def fake_extractors(monkeypatch):
    calls = []

    def ok(name):
        def extract(max_items=None, run_id=None):
            calls.append((name, max_items, run_id))
            return Path(f"data/raw/{name}/{run_id}.jsonl")
        return extract

    def broken(max_items=None, run_id=None):
        calls.append(("newsdata", max_items, run_id))
        raise RuntimeError("NEWSDATA_API_KEY manquante dans .env")

    monkeypatch.setattr(cli, "EXTRACTORS", {"factcheck": ok("factcheck"), "newsdata": broken,
                                            "globalvoices": ok("globalvoices")})
    return calls


def test_all_sources_share_one_run_id(fake_extractors):
    cli.run(["factcheck", "globalvoices"], max_items=5, run_id="20261007T100000Z")

    assert fake_extractors == [("factcheck", 5, "20261007T100000Z"),
                               ("globalvoices", 5, "20261007T100000Z")]


def test_failing_source_does_not_stop_others_but_exit_code_is_1(fake_extractors, capsys):
    code = cli.main(["--max-items", "3"])

    assert [c[0] for c in fake_extractors] == ["factcheck", "newsdata", "globalvoices"]
    assert len({c[2] for c in fake_extractors}) == 1  # même run_id pour toutes
    assert code == 1
    out = capsys.readouterr().out
    assert "newsdata      ÉCHEC" in out and "globalvoices  ok" in out


def test_selected_sources_only(fake_extractors):
    assert cli.main(["--source", "factcheck"]) == 0
    assert [c[0] for c in fake_extractors] == ["factcheck"]


def test_unknown_source_is_rejected(fake_extractors):
    with pytest.raises(SystemExit):
        cli.main(["--source", "lemonde"])
