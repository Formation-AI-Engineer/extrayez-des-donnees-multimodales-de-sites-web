"""Configuration centralisée, lue depuis les variables d'environnement (ou le fichier ``.env``)."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Clés d'API des sources ---
    newsdata_api_key: str = ""
    google_factcheck_api_key: str = ""

    # --- Extraction ---
    rss_feeds: str = ""
    http_user_agent: str = "CheckItAI-DataBot/0.1"
    http_timeout_seconds: float = 15.0
    request_delay_seconds: float = 1.0
    max_items_per_source: int = 100

    # --- Stockage fichiers ---
    data_dir: Path = Path("data")

    # --- Base de données cible ---
    warehouse_host: str = "localhost"
    warehouse_port: int = 5433
    warehouse_db: str = "checkit"
    warehouse_etl_user: str = "checkit_etl"
    warehouse_etl_password: str = ""
    warehouse_reader_user: str = "checkit_reader"
    warehouse_reader_password: str = ""

    log_level: str = "INFO"

    @property
    def rss_feed_list(self) -> list[str]:
        return [url.strip() for url in self.rss_feeds.split(",") if url.strip()]

    @property
    def data_path(self) -> Path:
        """Répertoire de données absolu (relatif à la racine du projet si besoin)."""
        return self.data_dir if self.data_dir.is_absolute() else PROJECT_ROOT / self.data_dir

    @property
    def raw_dir(self) -> Path:
        return self.data_path / "raw"

    @property
    def images_dir(self) -> Path:
        return self.data_path / "images"

    @property
    def processed_dir(self) -> Path:
        return self.data_path / "processed"

    def warehouse_url(self, role: str = "etl") -> str:
        """URL SQLAlchemy de l'entrepôt pour le rôle ``etl`` (écriture) ou ``reader`` (lecture).

        Identifiant et mot de passe sont encodés (``@``, ``:``, ``/``… cassent sinon l'URL).
        """
        if role == "etl":
            user, password = self.warehouse_etl_user, self.warehouse_etl_password
        elif role == "reader":
            user, password = self.warehouse_reader_user, self.warehouse_reader_password
        else:
            raise ValueError(f"Rôle inconnu : {role!r} (attendu : 'etl' ou 'reader')")
        return (
            f"postgresql+psycopg://{quote_plus(user)}:{quote_plus(password)}"
            f"@{self.warehouse_host}:{self.warehouse_port}/{self.warehouse_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
