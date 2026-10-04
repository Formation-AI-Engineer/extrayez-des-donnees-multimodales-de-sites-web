# Mission — Étape 2 : Développez des scripts d'extraction automatisée

## Énoncé
Créer des **scripts Python** pour extraire des données **multimodales (texte + image)** à partir d'une
ou plusieurs sources sélectionnées. Scripts **modulaires**, **exécutables sans intervention manuelle**.
Sauvegarder les données dans une **structure cohérente** (JSON, CSV).

- **Prérequis** : données ciblées définies (étape 1).
- **Livrable L2** : **scripts d'extraction automatisée** (.py ou .ipynb) pour des données structurées / semi-structurées.
- **Recommandations** : vérifier la présence de **liens d'images exploitables** (format, accessibilité) ;
  **tester** les réponses JSON/HTML ; structurer en fonctions **connexion, parsing, nettoyage,
  sauvegarde** ; **logs**, **try/except**, **paramètres configurables**.
- **Vigilance** : **limites d'appel des APIs** (quotas, clé) ; **légalité du scraping**.
- **IA** : reconstruire et comprendre le code, savoir expliquer chaque décision technique au mentor.
- **Outils** : Beautiful Soup, Selenium, Scrapy, Requests, Feedparser.
- **Ressource** : cours *Learn Python Basics — Extract and Transform Data With Web Scraping*.

## Conception proposée
```
checkit/extract/
├── http.py          # session Requests partagée : User-Agent, timeout, retries + backoff (tenacity),
│                    #   délai de politesse par domaine, vérification robots.txt
├── storage.py       # écriture JSONL brute horodatée + téléchargement d'image (hash sha256, dédoublonnage)
├── factcheck.py     # Google Fact Check Tools API
├── rss.py           # flux RSS (Feedparser) + extraction de l'image / du ClaimReview de l'article
└── newsdata.py      # API NewsData.io (pagination, quota)
```
Chaque module expose `extract(...) -> Path` (chemin du JSONL produit) en enchaînant :
**connexion** (requête) → **parsing** (réponse → dicts) → **nettoyage minimal** (champs vides, URL
absolues) → **sauvegarde** (JSONL + images). Paramètres lus dans `checkit.config.Settings` (`.env`) et
surchargeables en argument (requête, langue, nombre max d'éléments).

Point d'entrée CLI : `uv run python -m checkit.extract --source rss --max-items 50`.

## Règles de robustesse
- Une **erreur sur un élément** est loguée et **n'arrête pas** le lot ; une erreur sur **la source**
  (authentification, quota) fait **échouer** la tâche (pour qu'Airflow la retente / alerte).
- HTTP 429 / 5xx → retries avec **backoff exponentiel** ; respect de `Retry-After`.
- Quotas suivis et logués (crédits consommés / restants si l'API les expose).
- **Aucune clé dans le code** ni dans les logs.
- Images : `HEAD`/`GET` avec timeout, contrôle `Content-Type: image/*`, taille max, ouverture Pillow
  (contrôle complet à l'étape 3).

## Tâches
- [ ] `http.py` + `storage.py` + tests (sans réseau : réponses simulées)
- [ ] Extracteur Google Fact Check
- [ ] Extracteur RSS fact-checkers (+ JSON-LD ClaimReview de l'article)
- [ ] Extracteur NewsData.io
- [ ] (option) chargement d'un dataset historique (FakeNewsNet / Fakeddit)
- [ ] CLI `python -m checkit.extract` + exécution complète sans intervention
- [ ] Vérifier un échantillon : texte et image bien associés dans la même entrée
