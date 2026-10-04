"""Extraction des publications brutes (étape 2).

Un module par source (ex. ``rss.py``, ``newsdata.py``, ``factcheck.py``), chacun exposant une
fonction ``extract(...) -> list[dict]`` qui suit le découpage connexion → parsing → sauvegarde.
Les sorties brutes sont écrites telles quelles dans ``data/raw/<source>/<horodatage>.jsonl``.
"""
