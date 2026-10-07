"""Extraction des publications brutes (étape 2).

Modules communs : ``http`` (requêtes polies), ``storage`` (JSONL brut), ``images`` (contrôle et
stockage des images). Un module par source (``factcheck``, ``newsdata``, ``globalvoices``), chacun
exposant ``extract(...) -> Path`` qui suit le découpage connexion → parsing → sauvegarde et renvoie
le chemin du fichier ``data/raw/<source>/<run_id>.jsonl`` produit.
"""
