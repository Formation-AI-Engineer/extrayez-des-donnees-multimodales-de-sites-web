"""Exporte les livrables Markdown (L1, L4, L7) en PDF dans ``livrables/``.

Markdown → HTML (``mistune``, diagrammes Mermaid dessinés par mermaid.js) → PDF par Chrome en mode
headless. Sous WSL, Chrome Windows est utilisé (chemins convertis par ``wslpath``). Connexion
internet nécessaire (mermaid.js depuis un CDN).

Usage : uv run --with mistune python scripts/export_pdf.py
"""

import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import mistune
from mistune.plugins.table import table, table_in_list

ROOT = Path(__file__).resolve().parent.parent
LIVRABLES = [
    ("docs/rapport_exploration_sources.md", "Camara_Lamine_1_rapport_exploration_102026",
     "Rapport d'exploration des sources — CheckIt.AI"),
    ("docs/modele_conceptuel_donnees.md", "Camara_Lamine_4_schema_donnees_102026",
     "Schéma de données — CheckIt.AI"),
    ("docs/plan_monitoring.md", "Camara_Lamine_7_plan_monitoring_102026",
     "Plan de monitoring — CheckIt.AI"),
]
CHROMES = [
    "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe",
    "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "google-chrome", "chromium", "chromium-browser",
]
CSS = """
@page { size: A4; margin: 16mm 14mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45;
       color: #1d1d1f; }
h1 { font-size: 19pt; border-bottom: 2px solid #2a78d6; padding-bottom: 4px; }
h2 { font-size: 14pt; color: #1f5fae; margin-top: 1.4em; break-after: avoid; }
h3, h4 { font-size: 11.5pt; break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: .6em 0; font-size: 9pt; }
th, td { border: 1px solid #c9ced6; padding: 3px 6px; vertical-align: top; text-align: left; }
th { background: #eef3fa; }
tr { break-inside: avoid; }
td code { overflow-wrap: anywhere; }
code { font-family: Consolas, monospace; font-size: 8.8pt; background: #f3f4f6; padding: 0 2px;
       border-radius: 3px; }
pre { background: #f6f8fa; padding: 8px; font-size: 8.5pt; white-space: pre-wrap;
      break-inside: avoid; }
pre code { background: none; }
pre.mermaid { background: none; text-align: center; }
blockquote { border-left: 3px solid #2a78d6; margin-left: 0; padding-left: 10px; color: #444; }
hr { border: 0; border-top: 1px solid #ddd; }
a { color: #1f5fae; text-decoration: none; }
"""


def to_html(markdown: str, title: str) -> str:
    md = mistune.create_markdown(escape=False,
                                 plugins=[table, table_in_list, "strikethrough", "url"])
    body = re.sub(r'<pre><code class="language-mermaid">(.*?)</code></pre>',
                  lambda m: f'<pre class="mermaid">{m.group(1)}</pre>', md(markdown), flags=re.S)
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<title>{html.escape(title)}</title><style>{CSS}</style>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"></script>
<script>mermaid.initialize({{startOnLoad: true, theme: "neutral"}});</script>
</head><body>{body}</body></html>"""


def find_chrome() -> str | None:
    for chrome in CHROMES:
        if Path(chrome).exists() or shutil.which(chrome):
            return chrome
    return None


def native_path(path: Path, chrome: str) -> str:
    """Chemin lisible par le navigateur (Windows sous WSL)."""
    if chrome.startswith("/mnt/"):
        return subprocess.run(["wslpath", "-w", str(path)], capture_output=True, text=True,
                              check=True).stdout.strip()
    return str(path)


def main() -> int:
    chrome = find_chrome()
    if chrome is None:
        print("Chrome / Chromium / Edge introuvable", file=sys.stderr)
        return 1
    out_dir = ROOT / "livrables"
    # dossier de travail dans le projet, lisible par Chrome Windows via \\wsl.localhost
    with tempfile.TemporaryDirectory(dir=ROOT / "livrables") as tmp:
        for source, name, title in LIVRABLES:
            page = Path(tmp) / f"{name}.html"
            pdf = Path(tmp) / f"{name}.pdf"
            page.write_text(to_html((ROOT / source).read_text(encoding="utf-8"), title),
                            encoding="utf-8")
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            "--virtual-time-budget=15000",
                            f"--print-to-pdf={native_path(pdf, chrome)}",
                            native_path(page, chrome)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
            if not pdf.exists():
                print(f"Échec de l'export : {source}", file=sys.stderr)
                return 1
            shutil.move(pdf, out_dir / pdf.name)
            print(f"{source} → livrables/{pdf.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
