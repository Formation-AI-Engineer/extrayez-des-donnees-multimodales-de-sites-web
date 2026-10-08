"""Ligne de commande de la transformation : ``python -m checkit.transform``.

Exemples ::

    uv run python -m checkit.transform                            # lot le plus récent
    uv run python -m checkit.transform --run-id 20261007T155606Z

Le lot est lu dans ``data/raw/*/<run_id>.jsonl`` et exporté dans ``data/processed/``. Rejouer un
lot remplace ses fichiers et donne la même sortie (reproductibilité). Le code de sortie vaut 1 en
cas d'échec, pour qu'un ordonnanceur (cron, Airflow) le signale.
"""

import argparse
import sys

from checkit.logging_utils import get_logger
from checkit.transform.pipeline import transforme

logger = get_logger("checkit.transform")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m checkit.transform",
                                     description="Transformation d'un lot brut CheckIt.AI")
    parser.add_argument("--run-id", help="lot à transformer (défaut : le plus récent)")
    args = parser.parse_args(argv)

    try:
        rapport = transforme(args.run_id)
    except Exception:  # noqa: BLE001 — consigné dans les logs, signalé par le code de sortie
        logger.exception("échec de la transformation")
        return 1

    print(f"\nRésumé de la transformation du lot {rapport['run_id']} :")
    for key in ("entrees", "rejets", "sorties", "labels"):
        print(f"  {key:<9} {rapport[key]}")
    print(f"  images    {rapport['images_valides']} valides")
    for name, path in rapport["fichiers"].items():
        print(f"  {name:<13} data/{path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
