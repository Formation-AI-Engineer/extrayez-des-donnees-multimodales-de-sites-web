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
├── http.py          # client HTTP partagé : User-Agent, timeout, délai de politesse par domaine,
│                    #   robots.txt (Protego, RFC 9309), retries + backoff (tenacity, Retry-After)
├── storage.py       # identifiant d'exécution + écriture JSONL brute (enveloppe source/run/record)
├── images.py        # contrôle d'image (taille max, Pillow, sha256, dimensions) ; stockage si licence libre
├── factcheck.py     # Google Fact Check Tools API (métadonnées + verdicts, sans ouvrir les pages)
├── newsdata.py      # API NewsData.io (pagination, quota, filtre par catégorie ; image vérifiée non stockée)
├── globalvoices.py  # API WordPress Global Voices (CC BY ; image stockée si sa légende indique une licence libre)
└── __main__.py      # CLI : python -m checkit.extract
```
Le RSS initialement prévu est abandonné : les CGU des fact-checkers et médias l'interdisent (étape 1,
« Droits d'usage »). L'extracteur Google Fact Check **n'ouvre pas** les pages des fact-checkers
(pas d'`og:image`) pour la même raison.
Chaque module expose `extract(...) -> Path` (chemin du JSONL produit) en enchaînant :
**connexion** (requête) → **parsing** (réponse → dicts) → **nettoyage minimal** (champs vides, URL
absolues) → **sauvegarde** (JSONL + images). Paramètres lus dans `checkit.config.Settings` (`.env`) et
surchargeables en argument (requête, langue, nombre max d'éléments).

Point d'entrée CLI : `uv run python -m checkit.extract --source newsdata --max-items 50`.

## Règles de robustesse
- Une **erreur sur un élément** est loguée et **n'arrête pas** le lot ; une erreur sur **la source**
  (authentification, quota) fait **échouer** la tâche (pour qu'Airflow la retente / alerte).
- HTTP 429 / 5xx → retries avec **backoff exponentiel** ; respect de `Retry-After`.
- Quotas suivis et logués (crédits consommés / restants si l'API les expose).
- **Aucune clé dans le code** ni dans les logs (clés passées en en-tête HTTP, jamais dans l'URL).
- `robots.txt` respecté pour toute page ou image ; **pas** pour les endpoints d'API officielles
  appelées avec une clé (`respect_robots=False`) : `robots.txt` s'adresse aux robots d'indexation,
  l'usage d'une API relève de ses CGU. Constaté le 07/10/2026 : newsdata.io déclare
  `Disallow: /api/` pour tous les robots, tout en vendant l'accès à cette même API.
- `Crawl-delay` du `robots.txt` respecté s'il dépasse `REQUEST_DELAY_SECONDS` (Global Voices :
  10 s → une extraction de 100 articles dure ~15-20 min).
- Global Voices (CC BY 3.0) : l'attribution exige **le nom de l'auteur**, absent de l'API (et, sur
  le site FR, l'auteur WordPress est le traducteur) → lu dans `<meta name="author">` de la page de
  l'article, rangé dans `context.author` avec la licence du texte.
- Images : `HEAD`/`GET` avec timeout, contrôle `Content-Type: image/*`, taille max, ouverture Pillow
  (contrôle complet à l'étape 3).

## Tâches
- [x] `http.py` + `storage.py` + `images.py` + tests (sans réseau : réponses simulées avec `responses`)
- [x] Extracteur Google Fact Check
- [x] Extracteur NewsData.io
- [x] Extracteur Global Voices (licence des images d'après la légende)
- [ ] (option) chargement d'un dataset historique (FakeNewsNet / Fakeddit)
- [ ] CLI `python -m checkit.extract` + exécution complète sans intervention
- [ ] Vérifier un échantillon : texte et image bien associés dans la même entrée
