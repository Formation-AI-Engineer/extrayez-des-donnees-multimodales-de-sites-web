"""CheckIt.AI — pipeline ETL de données multimodales (texte + image) pour la détection de fake news.

Sous-paquets :
- ``extract``   : récupération des publications brutes (API, RSS, datasets, scraping)
- ``transform`` : nettoyage, normalisation, validation texte/image, export Parquet
- ``load``      : chargement dans la base PostgreSQL (entrepôt des publications)

Le code est indépendant d'Airflow : les DAGs (``dags/``) se contentent d'appeler ces fonctions.
"""

__version__ = "0.1.0"
