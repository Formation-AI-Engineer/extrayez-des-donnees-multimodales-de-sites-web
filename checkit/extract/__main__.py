"""Ligne de commande de l'extraction : ``python -m checkit.extract``.

Exemples ::

    uv run python -m checkit.extract                          # les trois sources
    uv run python -m checkit.extract --source newsdata --max-items 50
    uv run python -m checkit.extract --source factcheck --source globalvoices

Toutes les sources d'une même exécution partagent le même ``run_id`` (nom des fichiers JSONL).
Une source en échec n'empêche pas les suivantes ; le code de sortie vaut alors 1, pour qu'un
ordonnanceur (cron, Airflow) signale l'échec.
"""

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from checkit.extract import factcheck, globalvoices, newsdata
from checkit.extract.storage import new_run_id
from checkit.logging_utils import get_logger

logger = get_logger("checkit.extract")

EXTRACTORS: dict[str, Callable[..., Path]] = {
    factcheck.SOURCE: factcheck.extract,
    newsdata.SOURCE: newsdata.extract,
    globalvoices.SOURCE: globalvoices.extract,
}


def run(sources: list[str], max_items: int | None = None,
        run_id: str | None = None) -> dict[str, Path | Exception]:
    """Lance les extracteurs demandés ; renvoie, par source, le fichier produit ou l'erreur."""
    run_id = run_id or new_run_id()
    results: dict[str, Path | Exception] = {}
    for source in sources:
        logger.info("=== %s (run %s) ===", source, run_id)
        try:
            results[source] = EXTRACTORS[source](max_items=max_items, run_id=run_id)
        except Exception as exc:  # noqa: BLE001 — on consigne et on passe à la source suivante
            logger.exception("%s : échec de l'extraction", source)
            results[source] = exc
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m checkit.extract",
                                     description="Extraction des données brutes CheckIt.AI")
    parser.add_argument("--source", action="append", choices=list(EXTRACTORS),
                        help="source à extraire (répétable ; par défaut : toutes)")
    parser.add_argument("--max-items", type=int,
                        help="nombre maximal d'éléments par source (défaut : MAX_ITEMS_PER_SOURCE)")
    parser.add_argument("--run-id", help="identifiant d'exécution (défaut : horodatage UTC)")
    args = parser.parse_args(argv)

    results = run(args.source or list(EXTRACTORS), args.max_items, args.run_id)

    print("\nRésumé de l'extraction :")
    for source, result in results.items():
        status = "ÉCHEC" if isinstance(result, Exception) else "ok"
        print(f"  {source:<13} {status:<6} {result}")
    return 1 if any(isinstance(r, Exception) for r in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
