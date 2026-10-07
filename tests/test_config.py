import pytest

from checkit.config import PROJECT_ROOT, Settings, split_csv, split_quota


def make_settings(**overrides) -> Settings:
    # _env_file=None : les tests ne dépendent pas du .env local
    return Settings(_env_file=None, **overrides)


def test_split_csv_ignores_blanks():
    assert split_csv(" vaccin , ,climat,") == ["vaccin", "climat"]
    assert split_csv("") == []


def test_relative_data_dir_is_resolved_from_project_root():
    settings = make_settings(data_dir="data")
    assert settings.raw_dir == PROJECT_ROOT / "data" / "raw"
    assert settings.images_dir == PROJECT_ROOT / "data" / "images"


def test_warehouse_url_uses_role_credentials():
    settings = make_settings(
        warehouse_etl_user="etl",
        warehouse_etl_password="secret",
        warehouse_reader_user="reader",
        warehouse_reader_password="ro",
    )
    assert settings.warehouse_url("etl").startswith("postgresql+psycopg://etl:secret@")
    assert "reader:ro@" in settings.warehouse_url("reader")
    with pytest.raises(ValueError):
        settings.warehouse_url("admin")


def test_warehouse_url_encodes_special_characters():
    from sqlalchemy.engine import make_url

    password = "p@ss:w/rd#%?"
    settings = make_settings(warehouse_etl_user="etl", warehouse_etl_password=password)
    url = make_url(settings.warehouse_url("etl"))
    assert url.password == password
    assert url.host == settings.warehouse_host


def test_split_quota_never_starves_the_last_parts():
    quotas = split_quota(100, 12)

    assert sum(quotas) == 100
    assert quotas == [9] * 4 + [8] * 8
    assert split_quota(3, 4) == [1, 1, 1, 0]
