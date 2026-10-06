# Mission — Étape 1 : Explorez et qualifiez les sources de données

## Énoncé
Identifier **au moins 3** (plus étant mieux) **sources multimodales** (bases de données, APIs, réseaux
sociaux, images, vidéos, PDF) pertinentes pour entraîner un détecteur de fake news. Pour chaque source :
**type de données** (texte, image), **format** (CSV, JSON, API), **langue**, **qualité des labels**
(vrai/faux) et **méthode d'extraction** proposée (API REST, Scrapy, Selenium).

- **Prérequis** : bases en appel d'API et scraping Python (texte + image) ; cas typiques de fake news multimodales.
- **Livrable L1** : **rapport d'exploration de sources** (Markdown ou PDF) — sources, caractéristiques
  (format, langue, labels, modalités), méthodes d'extraction proposées.
- **Recommandations** : identifier les **éléments indispensables** de chaque publication (texte, image,
  date) ; explorer News API, Reddit, Kaggle, sites de news habituels, **flux RSS** ; vérifier **droits
  d'usage** et **fiabilité des labels** (canaux officiels d'abord) ; **définir le format de sortie**.
- **Vigilance** : opinion controversée ≠ désinformation ; ne pas ignorer les champs secondaires (URL,
  fiabilité déclarée, domaine) ; vérifier que **image et texte sont dans la même entrée**.
- **Outils** : Google Dataset Search, Hugging Face Datasets, Kaggle, public-apis.io.
- **Ressources** : *Multimodal Fake News Detection: A Survey*, dataset **FakeNewsNet**, API **NewsData.io**.

## Typologie des fake news multimodales (à illustrer dans le rapport)
- **Image hors contexte** : vraie photo, légende/texte mensonger (photo d'un autre événement, autre date/lieu).
- **Image manipulée / générée** : retouche, deepfake, image générée par IA présentée comme réelle.
- **Incohérence texte-image** : l'image ne correspond pas aux entités/lieux cités dans le texte.
- **Satire / parodie** prise au premier degré (ex. Le Gorafi) — distinguer de la désinformation intentionnelle.
- **Titre trompeur / clickbait** avec image accrocheuse.

## Sources candidates (pistes — à qualifier par des tests réels)

Constats déjà vérifiés le 02/10/2026 (requête HTTP réelle) signalés par ✅ / ❌.

| # | Source | Type | Modalités | Langue | Labels | Méthode d'extraction | Remarques |
|---|--------|------|-----------|--------|--------|----------------------|-----------|
| 1 | **Google Fact Check Tools API** (`claims:search`) | API REST (JSON, clé gratuite) | texte (allégation, verdict) ; image via `og:image` de la page de vérification | multilingue (dont FR) | ✔ verdict textuel des fact-checkers (ClaimReview) → à normaliser | Requests + parsing JSON ; image : Requests + BeautifulSoup (balise `og:image`) | Labels de qualité (fact-checkers IFCN) ; source « officielle » |
| 2 | **Flux RSS de fact-checkers** : PolitiFact ✅, Snopes ✅, franceinfo *Vrai ou Fake* ✅ | RSS (XML) | titre + résumé + image (`media:content`, `<img>`) | EN / FR | ✔ verdict dans la page (JSON-LD `ClaimReview` → `reviewRating`) | Feedparser ; verdict : BeautifulSoup sur le JSON-LD de l'article | AFP Factuel ❌ (RSS 403 pour un bot) ; droits à vérifier par site |
| 3 | **API NewsData.io** | API REST (JSON, clé, quota gratuit) | titre, description, `image_url`, source, langue, pays, date | multilingue | ✘ pas de label → actualités de **sources fiables** (classe « vrai » par proxy) ou non labellisées | Requests (pagination `nextPage`), gestion du quota | Recommandée par l'énoncé ; contenu intégral réservé aux offres payantes (à vérifier) |
| 4 | **FakeNewsNet** (PolitiFact + GossipCop) | Dataset (CSV + scripts de crawl), miroir HF `Ahren09/FakeNewsNet` | titre, URL, `top_img` après crawl ; contexte social Twitter | EN | ✔ fake/real issus de fact-checkers | Téléchargement CSV + crawl des URL (Requests/BeautifulSoup) | Recommandé par l'énoncé ; beaucoup d'URL mortes ; API Twitter devenue payante |
| 5 | **Fakeddit** (Reddit, ~1 M posts) | Dataset TSV (miroirs HF) | titre + `image_url` + métadonnées Reddit | EN | ✔ 2/3/6 classes, **supervision distante** (par subreddit) → labels bruités | Téléchargement + Requests pour les images | Grand volume pour l'entraînement ; images Reddit parfois supprimées |
| 6 | **Flux RSS médias de référence** : France 24 ✅, Le Monde *Les Décodeurs* ✅ | RSS | titre, résumé, image | FR | ✘ (contenu journalistique → « vrai » par proxy) | Feedparser | ⚠ RSS Le Monde : « usage strictement personnel, non professionnel » → **exclu ou justifié** |
| 7 | Reddit API (subreddits d'actualité / fact-check) | API REST OAuth | post + image | EN | ✘ / bruités | Requests (OAuth) | ⚠ CGU restrictives depuis 2023 ; risque opinion ≠ désinformation |
| 8 | NewsCLIPpings, MMFakeBench, MuMiN (HF) | Datasets de recherche | paires image-légende (hors contexte, manipulées) | EN / multilingue | ✔ (synthétiques ou fact-checkés) | `datasets` HF / téléchargement | Utiles pour des **cas multimodaux** typés ; licences recherche |

### Constats mesurés le 06/10/2026 (`notebooks/01_exploration_sources.ipynb`, sur échantillon)

| Source | Entrées | Avec image | Images valides | Labels |
|--------|---------|------------|----------------|--------|
| Google Fact Check API | 307 vérifications / 6 requêtes (FR 157, EN 150) | 73 % (`og:image` de la page de vérification) | 100 % | ✔ ~95 verdicts textuels différents |
| RSS PolitiFact (`/rss/factchecks/`, l'ancienne URL `/rss/all/` renvoie 404) | 20 | 100 % (flux) | 100 % | ✘ pas de JSON-LD dans la page |
| RSS Snopes | 20 | 100 % (flux) | 100 % | ✔ ClaimReview JSON-LD dans ~60 % des pages |
| RSS franceinfo *Vrai ou faux* | 5 | 100 % (`og:image` seulement, `media:content` vide) | 100 % | ✘ |
| NewsData.io | 20 (≈ 15 800 FR / 125 000 EN disponibles) | 95 % | 100 % | ✘ ; `content`, `ai_summary`, `sentiment` masqués en offre gratuite |
| RSS France 24 / Le Monde *Les Décodeurs* | 24 / 20 | 92 % / 100 % | 100 % | ✘ |

- Les **pages AFP** (Factuel AFP, AFP Fact Check : fact-checker le plus présent dans l'API) répondent
  **HTTP 403** à notre robot → label disponible mais **pas d'image** pour ces entrées.
- Les labels des RSS PolitiFact / franceinfo sont récupérables **via la Google Fact Check API**, qui indexe ces fact-checkers.
- NewsData.io renvoie beaucoup de bruit (promotions, sport) → filtrer par catégorie à l'extraction.
- Clés d'API transmises en **en-tête HTTP** (`X-Goog-Api-Key`, `X-ACCESS-KEY`), jamais dans l'URL
  (sinon elles apparaissent dans les messages d'erreur).

**Proposition de périmètre** (à valider avec le mentor) : **extraction automatisée** de 3 sources
vivantes complémentaires — **(1) Google Fact Check API** + **(2) RSS fact-checkers** (labels fiables,
contenus faux) + **(3) NewsData.io** (contenus d'actualité, volume, multilingue) — et, en option, un
**dataset historique** (FakeNewsNet ou Fakeddit) pour le volume d'entraînement.

## Grille de qualification d'une source (à remplir pour chacune dans L1)
- Accès : officiel (API / RSS / dataset) ou scraping ; authentification ; quotas ; coût.
- Droits d'usage : CGU / licence / `robots.txt` ; usage commercial autorisé ? attribution ?
- Modalités : texte (titre, corps, résumé), **image (URL directe accessible ?)**, vidéo ; **association texte-image dans la même entrée**.
- Format : JSON / XML / CSV / HTML ; stabilité de la structure.
- Langue(s), couverture temporelle, fraîcheur (temps réel ou figé).
- **Labels** : présence, granularité, provenance (fact-checker, supervision distante, aucun), fiabilité.
- Champs secondaires : URL, domaine, auteur, date, fiabilité déclarée de la source.
- Volume estimé par jour / au total ; taux d'images valides mesuré sur un échantillon.

## Champs indispensables d'une publication (proposition)
- **Obligatoires** : `url` (identifiant naturel), `title` et/ou `text`, `image_url`, `published_at`, `source`, `language`.
- **Labellisation** : `label` normalisé + `raw_rating` + `rated_by` + `review_url`.
- **Secondaires** : `domain`, `author`, `source_reliability` déclarée, `collected_at`, `extraction_run_id`.
- Une publication **sans image valide** est conservée en brut mais **exclue** du dataset multimodal final.

## Format de sortie (proposition)
- **Brut** : JSON Lines (`data/raw/<source>/<horodatage>.jsonl`) — une ligne = la réponse de la source, sans perte.
- **Images** : fichiers `data/images/<sha256>.<ext>` (déduplication par contenu).
- **Transformé** : **Parquet** (typé, compressé, lisible pandas/Spark) dans `data/processed/`.
- **Chargé** : tables PostgreSQL (schéma `checkit`).

## Tâches
- [x] Créer les comptes / clés : NewsData.io (usage « Academic Research & Non-Commercial »), Google Fact Check Tools API (clé restreinte à cette API)
- [x] Notebook `notebooks/01_exploration_sources.ipynb` : un appel réel par source, structure de la réponse, champs disponibles, échantillon d'images testées (HTTP 200, `Content-Type`, ouverture Pillow)
- [x] Vérifier le `robots.txt` des pages visitées (toutes autorisées pour notre User-Agent)
- [ ] Lire les CGU / licences de chaque source et consigner la conclusion
- [x] Mesurer sur échantillon : % d'entrées avec image, % d'images accessibles, langues, présence de labels
- [ ] Lire le survey *Multimodal Fake News Detection* (typologie, datasets de référence)
- [ ] Rédiger **L1** (`docs/rapport_exploration_sources.md` → PDF)
