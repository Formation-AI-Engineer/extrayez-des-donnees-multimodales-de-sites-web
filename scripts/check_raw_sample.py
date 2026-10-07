"""Contrôle d'une extraction : bilan par source et échantillon texte + image.

Lit le JSONL le plus récent de chaque source dans ``data/raw/`` (ou celui du ``--run-id`` donné)
et affiche :

- le nombre d'éléments, la part avec texte, avec image valide, avec image stockée ;
- les motifs d'échec des images ;
- quelques entrées tirées au hasard : texte et image **de la même entrée**, pour vérifier
  qu'ils sont bien associés (et que le fichier stocké existe et correspond à son empreinte).

Usage : ``uv run python scripts/check_raw_sample.py [--run-id ...] [--sample 3]``
"""

import argparse
import hashlib
import random
from collections import Counter

from checkit.config import get_settings
from checkit.extract.storage import read_jsonl


def text_of(item: dict) -> str:
    """Titre ou texte principal d'un élément brut, selon la source."""
    record = item["record"]
    if item["source"] == "factcheck":
        return record.get("text", "")
    if item["source"] == "globalvoices":
        return record.get("title", {}).get("rendered", "")
    return record.get("title") or ""


def describe_image(image: dict | None, settings) -> str:
    if image is None:
        return "pas d'image pour cette source"
    if image.get("stored_path"):
        path = settings.data_path / image["stored_path"]
        ok = path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == image["sha256"]
        return (f"STOCKÉE {image['stored_path']} ({image['width']}×{image['height']}, "
                f"{image['format']}) — fichier {'conforme' if ok else 'ABSENT OU ALTÉRÉ'}")
    if image.get("valid"):
        return f"contrôlée, non stockée ({image['width']}×{image['height']}) {image['url']}"
    return f"{image.get('error')} — {image.get('url')}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-id")
    parser.add_argument("--sample", type=int, default=3)
    args = parser.parse_args()
    settings = get_settings()

    for source_dir in sorted(p for p in settings.raw_dir.iterdir() if p.is_dir()):
        files = sorted(source_dir.glob(f"{args.run_id or '*'}.jsonl"))
        if not files:
            continue
        items = read_jsonl(files[-1])
        images = [i["image"] for i in items if "image" in i]
        print(f"\n=== {source_dir.name} — {files[-1].name} : {len(items)} éléments ===")
        print(f"  avec texte          : {sum(bool(text_of(i).strip()) for i in items)}")
        if images:
            print(f"  image valide        : {sum(bool(im['valid']) for im in images)}")
            print(f"  image stockée       : {sum(bool(im['stored_path']) for im in images)}")
            errors = Counter((im["error"] or "").split(" :")[0] for im in images if im["error"])
            print(f"  motifs d'échec      : {dict(errors.most_common(5))}")
        for item in random.sample(items, min(args.sample, len(items))):
            print(f"  • {text_of(item)[:90]}")
            print(f"      image : {describe_image(item.get('image'), settings)}")


if __name__ == "__main__":
    main()
