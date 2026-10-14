"""Ligne de commande du chargement : ``python -m checkit.load``.

Exemples ::

    uv run python -m checkit.load                            # lot transformé le plus récent
    uv run python -m checkit.load --run-id 20261007T155606Z

Enchaîne création du schéma, staging et fusion, chacun dans sa transaction (comme les tâches du
DAG). Rejouer un lot laisse l'entrepôt inchangé. Le code de sortie vaut 1 en cas d'échec.
"""

import argparse
import sys

from checkit.load.merge import fusionne
from checkit.load.staging import charge_staging
from checkit.load.warehouse import cree_schema, dernier_lot_transforme, get_engine
from checkit.logging_utils import get_logger

logger = get_logger("checkit.load")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m checkit.load",
                                     description="Chargement d'un lot transformé dans l'entrepôt")
    parser.add_argument("--run-id", help="lot à charger (défaut : le plus récent)")
    args = parser.parse_args(argv)

    try:
        run_id = args.run_id or dernier_lot_transforme()
        engine = get_engine("etl")
        with engine.begin() as conn:
            cree_schema(conn)
        with engine.begin() as conn:
            staging = charge_staging(conn, run_id)
        with engine.begin() as conn:
            fusion = fusionne(conn, run_id)
    except Exception:  # noqa: BLE001 — consigné dans les logs, signalé par le code de sortie
        logger.exception("échec du chargement")
        return 1

    print(f"\nRésumé du chargement du lot {run_id} :")
    for name, count in (staging | fusion).items():
        print(f"  {name:<23} {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
