"""Prépare les livrables nommés dans ``livrables/`` et le zip de dépôt OpenClassrooms.

Les fichiers de code viennent de ``git ls-files`` (versions commitées : ni cache, ni ``.env``).
Les PDF (L1, L4, L7) doivent avoir été produits avant par ``scripts/export_pdf.py``.

Usage : uv run python scripts/package_livrables.py
"""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "livrables"
PREFIX = "Camara_Lamine"
DATE = "102026"
ZIP_FINAL = "Extrayez_des_donnees_multimodales_de_sites_web_Camara_Lamine.zip"
# modules communs dont dépendent les extracteurs et la transformation
COMMUNS = ["checkit/__init__.py", "checkit/config.py", "checkit/logging_utils.py"]
# runs Airflow dont les journaux servent de preuves d'exécution (L5)
RUNS_PREUVES = [
    "scheduled__2026-10-14T00:00:00+00:00",   # 1er run planifié complet
    "manual__2026-10-14T16:27:56.151684+00:00",  # échec contrôlé (clé Google invalide)
    "scheduled__2026-10-15T00:00:00+00:00",   # incident AVIF, relance, contrôle qualité
]


def nom(numero: int, livrable: str, ext: str) -> str:
    return f"{PREFIX}_{numero}_{livrable}_{DATE}{ext}"


def versionnes(*chemins: str) -> list[str]:
    result = subprocess.run(["git", "ls-files", *chemins], cwd=ROOT, capture_output=True,
                            text=True, check=True)
    return result.stdout.split()


def zippe(destination: Path, fichiers: list[tuple[Path, str]]) -> None:
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as zf:
        for source, arcname in fichiers:
            zf.write(source, arcname)


def paquet(numero: int, livrable: str, dossier: str) -> Path:
    """Livrable multi-fichiers : le sous-paquet ``checkit`` et ses modules communs."""
    destination = OUT / nom(numero, livrable, ".zip")
    fichiers = COMMUNS + versionnes(dossier)
    zippe(destination, [(ROOT / f, f) for f in fichiers])
    return destination


def preuves_l5() -> Path:
    destination = OUT / nom(5, "flux_etl_airflow_preuves", ".zip")
    fichiers = [(ROOT / f, f) for f in versionnes("docs/captures")]
    logs = ROOT / "logs/airflow/dag_id=checkit_multimodal_etl"
    for run in RUNS_PREUVES:
        for log in sorted((logs / f"run_id={run}").rglob("*.log")):
            fichiers.append((log, str(log.relative_to(ROOT))))
    zippe(destination, fichiers)
    return destination


def main() -> int:
    pdfs = [OUT / nom(1, "rapport_exploration", ".pdf"), OUT / nom(4, "schema_donnees", ".pdf"),
            OUT / nom(7, "plan_monitoring", ".pdf")]
    manquants = [p.name for p in pdfs if not p.exists()]
    if manquants:
        print(f"PDF manquants (scripts/export_pdf.py) : {', '.join(manquants)}", file=sys.stderr)
        return 1

    l5 = OUT / nom(5, "flux_etl_airflow", ".py")
    l6 = OUT / nom(6, "dashboard_kpi", ".py")
    shutil.copy(ROOT / "dags/checkit_multimodal_etl.py", l5)
    shutil.copy(ROOT / "dashboard/app.py", l6)
    livrables = [pdfs[0], paquet(2, "scripts_extraction", "checkit/extract"),
                 paquet(3, "pipeline_transformation", "checkit/transform"), pdfs[1],
                 l5, preuves_l5(), l6, pdfs[2]]

    zippe(OUT / ZIP_FINAL, [(p, p.name) for p in livrables])
    for p in [*livrables, OUT / ZIP_FINAL]:
        print(f"{p.relative_to(ROOT)}  ({p.stat().st_size / 1024:.0f} Ko)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
