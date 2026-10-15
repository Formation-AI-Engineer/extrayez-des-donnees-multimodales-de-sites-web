"""Configuration centralisée, lue depuis les variables d'environnement (ou le fichier ``.env``)."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def split_csv(value: str) -> list[str]:
    """``"a, b,,c"`` → ``["a", "b", "c"]`` (une variable d'environnement = du texte)."""
    return [item.strip() for item in value.split(",") if item.strip()]


def split_quota(total: int, parts: int) -> list[int]:
    """Répartit ``total`` en ``parts`` quotas qui diffèrent d'au plus 1 : ``(100, 12)`` →
    4 × 9 + 8 × 8. (Avec un arrondi supérieur pour tous, les dernières parts seraient vides.)"""
    base, extra = divmod(total, parts)
    return [base + (i < extra) for i in range(parts)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Clés d'API des sources ---
    newsdata_api_key: str = ""
    google_factcheck_api_key: str = ""

    # --- Extraction : paramètres communs ---
    http_user_agent: str = "CheckItAI-DataBot/0.1"
    http_timeout_seconds: float = 15.0
    request_delay_seconds: float = 1.0
    max_crawl_delay_seconds: float = 30.0
    http_max_retries: int = 5
    http_backoff_seconds: float = 1.0
    max_items_per_source: int = 100
    image_max_bytes: int = 10 * 1024 * 1024

    # --- Extraction : paramètres par source (listes séparées par des virgules) ---
    factcheck_queries: str = "vaccin,immigration,climat,élection,guerre,santé"
    factcheck_languages: str = "fr,en"
    newsdata_languages: str = "fr,en"
    newsdata_categories: str = "politics,health,world,science"
    globalvoices_languages: str = "fr,en"

    # --- Transformation ---
    # Sources dont les contenus reçoivent le label « vrai » par proxy (vide : aucun proxy)
    label_proxy_vrai_sources: str = ""
    image_min_side: int = 150  # pixels : en dessous, vignette inexploitable
    text_min_chars: int = 20  # titre + contenu : en dessous, texte inexploitable

    # --- Orchestration ---
    # Nombre minimal de sources extraites pour transformer un lot (les autres peuvent échouer)
    min_sources_extraites: int = 2

    # --- KPI et seuils d'alerte (étape 5) ---
    kpi_taux_valides_min: float = 0.70  # critique : publications gardées / entrées
    kpi_taux_doublons_max: float = 0.30  # doublons / entrées
    kpi_taux_images_valides_min: float = 0.50  # images valides / images proposées
    kpi_part_classe_min: float = 0.10  # classe minoritaire de la cible binaire
    kpi_duree_facteur_max: float = 2.0  # durée d'une tâche / sa médiane historique
    kpi_duree_ecart_min_s: float = 60  # … et au moins 60 s de plus (tâches courtes)
    kpi_quota_newsdata_max: float = 0.80  # crédits NewsData consommés dans la journée / quota
    newsdata_credits_jour: int = 200  # quota de l'offre gratuite NewsData.io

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
    # Clé de chiffrement des données personnelles (pgp_sym_encrypt) : jamais stockée en base
    warehouse_encryption_key: str = ""

    log_level: str = "INFO"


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
