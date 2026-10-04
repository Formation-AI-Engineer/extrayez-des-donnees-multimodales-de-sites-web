"""Vérifie l'environnement : imports, configuration, dossiers de données, entrepôt PostgreSQL.

Usage : uv run python scripts/check_env.py
"""

import importlib
import sys

from checkit.config import get_settings

REQUIRED_MODULES = [
    "requests",
    "feedparser",
    "bs4",
    "lxml",
    "tenacity",
    "pandas",
    "pyarrow",
    "PIL",
    "pydantic",
    "sqlalchemy",
    "psycopg",
    "pydantic_settings",
]


def check_imports() -> bool:
    ok = True
    for name in REQUIRED_MODULES:
        try:
            module = importlib.import_module(name)
            print(f"  [ok] {name} {getattr(module, '__version__', '')}")
        except ImportError as exc:
            print(f"  [KO] {name} : {exc}")
            ok = False
    return ok


def check_config() -> None:
    settings = get_settings()
    for key in ("newsdata_api_key", "google_factcheck_api_key"):
        state = "renseignée" if getattr(settings, key) else "ABSENTE (source désactivée)"
        print(f"  {key} : {state}")
    print(f"  flux RSS : {len(settings.rss_feed_list)}")
    for path in (settings.raw_dir, settings.images_dir, settings.processed_dir):
        path.mkdir(parents=True, exist_ok=True)
        print(f"  [ok] {path}")


def check_warehouse() -> None:
    from sqlalchemy import create_engine, text

    settings = get_settings()
    for role in ("etl", "reader"):
        try:
            engine = create_engine(
                settings.warehouse_url(role), connect_args={"connect_timeout": 3}
            )
            with engine.connect() as conn:
                user = conn.execute(text("select current_user")).scalar_one()
            print(f"  [ok] connexion rôle {role} ({user})")
        except Exception as exc:  # noqa: BLE001 — diagnostic uniquement
            print(
                f"  [--] rôle {role} : entrepôt injoignable ({type(exc).__name__}) — "
                "lancer `docker compose up -d warehouse-db`"
            )


if __name__ == "__main__":
    print("Python", sys.version.split()[0])
    print("Imports :")
    imports_ok = check_imports()
    print("Configuration :")
    check_config()
    print("Entrepôt PostgreSQL :")
    check_warehouse()
    sys.exit(0 if imports_ok else 1)
