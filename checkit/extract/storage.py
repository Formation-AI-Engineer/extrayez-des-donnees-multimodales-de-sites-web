"""Sauvegarde des données brutes : un fichier JSON Lines par source et par exécution.

Arborescence : ``data/raw/<source>/<run_id>.jsonl``. Chaque ligne est une **enveloppe** :

```json
{"source": "...", "run_id": "...", "collected_at": "...", "context": {...}, "record": {...},
 "image": {...}}
```

- ``record`` : l'élément **tel que renvoyé par la source**, sans aucune transformation (on peut
  ainsi rejouer l'étape 3 sans réinterroger les API) ;
- ``context`` : contexte de collecte (requête, langue, attribution…), facultatif ;
- ``image`` : résultat du contrôle de l'image (cf. ``images.py``), absent si la source n'en a pas.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from checkit.config import Settings, get_settings
from checkit.logging_utils import get_logger

logger = get_logger(__name__)


def new_run_id() -> str:
    """Identifiant d'exécution horodaté en UTC, triable et utilisable dans un nom de fichier."""
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def envelope(source: str, run_id: str, record: dict, image: dict | None = None,
             context: dict | None = None) -> dict:
    """Enveloppe standard d'un élément brut (métadonnées de collecte + réponse de la source).

    ``context`` : contexte de collecte (requête, langue…) et informations obtenues à part
    (ex. auteur lu sur la page), gardés hors de ``record`` pour ne pas toucher à la réponse.
    """
    item = {"source": source, "run_id": run_id, "collected_at": now_iso(), "record": record}
    if context is not None:
        item["context"] = context
    if image is not None:
        item["image"] = image
    return item


def write_jsonl(source: str, run_id: str, items: list[dict],
                settings: Settings | None = None) -> Path:
    """Écrit les éléments dans ``data/raw/<source>/<run_id>.jsonl`` et renvoie le chemin.

    Écriture dans un fichier temporaire puis renommage : un fichier ``.jsonl`` présent est
    toujours complet, même si le processus est interrompu au milieu de l'écriture.
    """
    settings = settings or get_settings()
    path = settings.raw_dir / source / f"{run_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    tmp.replace(path)
    logger.info("%s : %d éléments écrits dans %s", source, len(items), path)
    return path


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
