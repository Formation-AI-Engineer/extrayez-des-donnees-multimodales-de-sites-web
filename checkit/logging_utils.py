"""Journalisation commune : console + fichier ``logs/checkit.log``.

Sous Airflow, les messages émis via ``logging`` sont aussi capturés dans les logs de chaque tâche.
"""

import logging
from pathlib import Path

from checkit.config import PROJECT_ROOT, get_settings

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def setup_logging(log_file: Path | None = PROJECT_ROOT / "logs" / "checkit.log") -> None:
    """Configure le logger racine du paquet ``checkit`` (idempotent)."""
    logger = logging.getLogger("checkit")
    if logger.handlers:
        return
    logger.setLevel(get_settings().log_level.upper())
    formatter = logging.Formatter(LOG_FORMAT)

    # Sous Airflow (ou tout programme qui a déjà configuré `logging`), les messages remontent au
    # logger racine : une console en plus les doublerait, et Airflow classe la sortie d'erreur
    # en ERROR. La console ne sert donc qu'en ligne de commande.
    if not logging.getLogger().handlers:
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        logger.addHandler(console)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """Logger enfant de ``checkit`` (ex. ``get_logger(__name__)``)."""
    setup_logging()
    return logging.getLogger(name if name.startswith("checkit") else f"checkit.{name}")
