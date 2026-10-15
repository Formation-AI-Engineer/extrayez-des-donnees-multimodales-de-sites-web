# Rapport d'exploration des sources de données multimodales

**Projet** : CheckIt.AI — pipeline ETL de données texte + image pour entraîner un détecteur de fake news
**Livrable** : L1 — rapport d'exploration de sources
**Auteur** : Lamine Camara — **Date** : 06/10/2026, mis à jour le 15/10/2026 (§ 8 : bilan de la
mise en œuvre)
**Annexe technique** : `notebooks/01_exploration_sources.ipynb` (tous les chiffres de ce rapport en
sont issus ; mesures du 06/10/2026 sur échantillon)

---

## 1. Objectif et besoin

CheckIt.AI veut entraîner un modèle capable de repérer les **fausses informations multimodales**,
c'est-à-dire celles qui associent un **texte** et une **image**. Ce rapport identifie et qualifie les
sources capables d'alimenter ce modèle **de façon automatisée et durable** :

- contenu **texte + image dans la même entrée** ;
- **labels de véracité** fiables (vrai / faux et nuances) ;
- **accès automatisable** (API, flux, dataset) et **droits d'usage** compatibles avec la constitution
  d'un jeu d'entraînement ;
- **fraîcheur** : un modèle de détection doit être réentraîné sur des données récentes.

### Ce qu'on cherche à détecter : typologie des fake news multimodales

| Type | Exemple | Ce que le modèle doit apprendre |
|------|---------|---------------------------------|
| **Image hors contexte** | Vraie photo d'une inondation de 2019 présentée comme datant de la semaine dernière | Incohérence entre l'image et la date / le lieu du texte |
| **Image manipulée ou générée** | Photo retouchée, image générée par IA présentée comme réelle (verdict « *Made With AI* », « *Altered Image* » observés dans les données) | Indices visuels de manipulation |
| **Incohérence texte-image** | Texte sur une manifestation à Paris illustré par une foule d'un autre pays | Désaccord entre entités du texte et contenu de l'image |
| **Titre trompeur / clickbait** | Titre alarmiste + image choc sans rapport avec le contenu | Écart entre titre, image et corps |
| **Satire prise au premier degré** | Article du Gorafi partagé comme une vraie information | À **distinguer** de la désinformation intentionnelle |

> **Opinion controversée ≠ désinformation** : une prise de position qui divise n'est pas une fausse
> information. Seuls les contenus **vérifiés par un fact-checker** sont labellisés « faux » ; une
> source d'opinion n'est jamais utilisée comme exemple de désinformation.

---

## 2. Méthode

1. **Recensement** des sources candidates : recommandations de l'énoncé (NewsData.io, FakeNewsNet,
   flux RSS, sites d'actualité), API de fact-checking, datasets de recherche (Hugging Face, GitHub).
2. **Tests réels** (notebook) : un appel par source, analyse de la structure de la réponse et des
   champs ; sur un échantillon (15 images max par source) : l'URL d'image répond-elle (HTTP 200) ?
   est-ce une vraie image (`Content-Type`) ? Pillow sait-il l'ouvrir ? quelles dimensions ?
3. **Droits d'usage** : lecture des CGU / licences et du `robots.txt` de chaque source (parseur
   **Protego**, conforme à la norme RFC 9309), recherche d'une **opposition à la fouille de textes et
   de données** (art. L122-5-3 du Code de la propriété intellectuelle, art. 4 de la directive
   (UE) 2019/790).
4. **Qualification** de chaque source selon une grille commune (§ 3), puis **choix du périmètre** (§ 5).

Le robot de collecte s'identifie (`CheckItAI-DataBot/0.1 (projet de formation; contact: …)`),
respecte un délai d'une seconde entre deux requêtes vers un même site (ou le `Crawl-delay` du
`robots.txt` s'il est plus long : 10 s chez Global Voices) et transmet les clés d'API
dans un **en-tête HTTP** (jamais dans l'URL, qui apparaît dans les messages d'erreur).

---

## 3. Sources étudiées

### 3.1 Vue d'ensemble

| # | Source | Type d'accès | Format | Modalités | Langues | Labels | Méthode d'extraction proposée |
|---|--------|--------------|--------|-----------|---------|--------|-------------------------------|
| 1 | **Google Fact Check Tools API** | API REST (clé gratuite) | JSON (ClaimReview) | Texte (allégation, verdict) ; image via la page de vérification | Multilingue (FR, EN testés) | ✔ verdicts de fact-checkers | Requests + JSON |
| 2 | **NewsData.io** | API REST (clé, quota gratuit) | JSON | Titre, description, `image_url`, vidéo | Multilingue | ✘ | Requests + JSON, pagination `nextPage` |
| 3 | **Global Voices** | API REST WordPress | JSON (contenu HTML) | Texte complet + images légendées | FR, EN (+ ~30 langues) | ✘ | Requests + BeautifulSoup (légendes) |
| 4 | RSS fact-checkers (PolitiFact, Snopes, franceinfo) | RSS | XML | Titre, résumé, image | EN, FR | ✔ dans la page (Snopes) | Feedparser + BeautifulSoup |
| 5 | RSS médias (Le Monde *Les Décodeurs*, France 24) | RSS | XML | Titre, résumé, image | FR | ✘ | Feedparser |
| 6 | AFP Factuel | Site web | HTML | Texte + image | FR | ✔ | (scraping) |
| 7 | EUvsDisinfo (SEAE) | RSS / base en ligne | XML / HTML | Cas de désinformation | EN (+ autres) | ✔ « désinformation » | Accès sur candidature |
| 8 | FakeNewsNet | Dataset (GitHub) | CSV + crawl | Titre, URL, image après crawl | EN | ✔ (PolitiFact, GossipCop) | Téléchargement + Requests |
| 9 | Fakeddit | Dataset (GitHub) | TSV | Titre Reddit + `image_url` | EN | ✔ supervision distante (2/3/6 classes) | Téléchargement + Requests |
| 10 | Wikinews | API MediaWiki | JSON | Texte + images Commons | FR, EN | ✘ | — (**fermé en mai 2026**) |

### 3.2 Mesures sur échantillon (06/10/2026)

| Source | Entrées testées | Volume disponible | Entrées avec URL d'image | Images valides* | Labels |
|--------|-----------------|-------------------|--------------------------|-----------------|--------|
| Google Fact Check API | ~305 vérifications (6 requêtes, FR ≈ EN) | Tous les ClaimReview indexés par Google | 67–73 % (via `og:image` de la page) | 90–100 % | ✔ ~90 verdicts textuels différents |
| NewsData.io | 20 (2 appels) | ≈ 15 800 articles FR / 125 000 EN récents | 60–95 % selon l'appel | 80–100 % | ✘ |
| Global Voices | 80 | ≈ 21 700 articles FR / 104 000 EN | ~100 % ; **image libre : 22 % FR / 32 % EN** | 100 % (images libres) | ✘ |
| RSS PolitiFact / Snopes | 20 / 20 | Flux des derniers articles | 100 % | 100 % | ✔ JSON-LD dans 60–67 % des pages Snopes, 0 % PolitiFact |
| RSS franceinfo *Vrai ou faux* | 5 | 5 entrées par flux | 100 % (page seulement) | 100 % | ✘ dans la page |
| RSS Le Monde / France 24 | 20 / 24 | Flux des derniers articles | 100 % / 92 % | 100 % | ✘ |

\* *Images valides* : HTTP 200 + type image + lisible par Pillow, parmi les URL présentes.
Plusieurs exécutions ont été faites : les fourchettes reflètent leur variation.

### 3.3 Fiches des sources retenues

#### Google Fact Check Tools API — source des labels

- **Accès** : API REST officielle, endpoint `claims:search`, clé gratuite (console Google Cloud),
  restreinte à cette API. Quotas fixés par Google pour le projet. Indisponibilité observée
  (HTTP 503) pendant ~15 min le 06/10 → nouvelles tentatives avec attente croissante indispensables.
- **Contenu** : une **allégation** (`text`), son auteur (`claimant`, rempli à 86 %), sa date (83 %),
  et une ou plusieurs **vérifications** (`claimReview`) : fact-checker, URL, titre, date, langue et
  **verdict textuel** (`textualRating`, 100 %).
- **Labels** : de très bonne qualité (fact-checkers reconnus : AFP, TF1 Info, Lead Stories, dpa,
  Snopes, PolitiFact, franceinfo, 20 Minutes…), mais en **texte libre** : ~90
  formulations différentes en 6 requêtes (« Faux », « False », « FAUX », « Trompeur »,
  « Misleading », « Plutôt faux », « Made With AI », « Manque de contexte »…). Une **table de
  correspondance** vers quelques classes normalisées est nécessaire (étape 3). La distribution est
  très déséquilibrée : les fact-checkers vérifient surtout des contenus douteux (« vrai » rare).
- **Image** : absente de l'API. L'image d'aperçu (`og:image`) de la page de vérification appartient
  à l'éditeur (§ 4) et les pages **AFP** (le fact-checker le plus représenté, ~35 % des
  vérifications) répondent **HTTP 403** à notre robot.
- **Champs secondaires** : URL de la vérification, domaine du fact-checker, auteur de l'allégation.

#### NewsData.io — volume d'actualités

- **Accès** : API REST, clé gratuite (usage déclaré « *Academic Research & Non-Commercial Use* »),
  quota en crédits par jour (≈ 200 d'après la page tarifaire, non confirmé dans un document
  contractuel), 10 articles par appel en offre gratuite.
- **Contenu** : titre, description (85–95 %), lien, date, langue, pays, catégorie, mots-clés,
  source (`source_id`, `source_priority`), `image_url`, `video_url`. Le **texte intégral et les
  enrichissements sont masqués** en offre gratuite (`content`, `ai_summary` : « *ONLY AVAILABLE IN
  PAID PLANS* » ; `sentiment`, `ai_tag` : réservés aux offres Professional / Corporate).
- **Labels** : aucun. Utilisable comme classe « **vrai par proxy** » (médias établis), hypothèse
  discutée au § 7.2. Beaucoup de **bruit** (promotions « Prime Day », sport) → filtrer par
  catégorie (politique, santé, monde, science).
- **Image** : URL fournie directement ; images hébergées par les éditeurs.

#### Global Voices — texte et images réutilisables

- **Accès** : API REST WordPress (`/wp-json/wp/v2/posts`), sans clé, autorisée par le `robots.txt` ;
  historique important (≈ 21 700 articles FR, 104 000 EN) et publication continue.
- **Contenu** : **texte complet** (≈ 8 900 caractères médians), titre, date, lien, auteur, images
  avec **légende et crédit** (`wp-caption-text`).
- **Licence** : contenus publiés sous **Creative Commons Attribution** → réutilisables en citant
  l'auteur et la licence. **Mais** la licence ne couvre que ce que Global Voices a créé : chaque
  photo garde la licence indiquée dans sa légende. Répartition mesurée sur la 1re image de 80 articles :

  | Licence de l'image (d'après la légende) | FR | EN |
  |-----------------------------------------|----|----|
  | **Libre (CC, domaine public)** → conservable | 22 % | 32 % |
  | « Utilisée avec permission » (accordée à Global Voices, pas à nous) | 18 % | 28 % |
  | Fair use / capture d'écran | 8 % | 20 % |
  | Banque d'images / Canva | 10 % | 18 % |
  | Non précisée | 42 % | 2 % |

  Certaines licences libres sont **non commerciales** (CC BY-NC) : compatibles avec un projet de
  formation, mais la licence exacte doit être enregistrée.
- **Labels** : aucun (média citoyen) → « vrai par proxy », avec la même réserve que NewsData.

---

## 4. Droits d'usage

Notre usage — collecte **automatisée** de texte et d'images pour constituer un **jeu d'entraînement
d'IA** — est exactement celui que la plupart des éditeurs encadrent ou interdisent. Depuis la
directive (UE) 2019/790, un éditeur peut **s'opposer à la fouille de textes et de données** (TDM),
en le déclarant dans ses CGU, son `robots.txt` ou un fichier `tdmrep.json`. L'exception de fouille
« à des fins de recherche » (art. L122-5-3 II du CPI) est réservée aux organismes de recherche et
institutions patrimoniales : elle ne couvre a priori pas un projet de formation individuel.

| Source | Verdict | Clause déterminante | Conséquence |
|--------|---------|---------------------|-------------|
| Google Fact Check API | ✅ sous conditions | [Google APIs ToS](https://developers.google.com/terms) §5e : pas de « *Scrape, build databases, or otherwise create permanent copies* » du contenu tiers sans permission | Métadonnées + attribution au fact-checker ; pas de copie des articles ni de leurs images |
| NewsData.io | ✅ sous conditions | [CGU](https://newsdata.io/terms) : « *content […] remains the sole property of those who make it available* » | Métadonnées + URL d'image ; image vérifiée mais non conservée |
| Global Voices | ✅ licence ouverte | [Politique d'attribution](https://globalvoices.org/about/global-voices-attribution-policy/) : « *published under a Creative Commons Attribution-Only license* » | Texte + images libres conservés avec attribution |
| PolitiFact | ❌ | [Copyright](https://www.politifact.com/copyright/) : « *creating a database using the content is prohibited* » | Exclu ; verdicts disponibles via Google |
| Snopes | ❌ | [CGU](https://www.snopes.com/terms-and-conditions/) : robots interdits sans permission écrite ; `robots.txt` : `Content-Signal: ai-train=no` | Exclu ; verdicts via Google |
| franceinfo | ❌ | [CGU](https://www.franceinfo.fr/cgu.html) §13.1 : opposition au TDM (L122-5-3) ; `tdm-reservation: 1` | Exclu ; verdicts via Google |
| France 24 | ❌ | [Mentions légales FMM](https://www.francemm.com/fr/legal-notice) : collecte interdite « *notamment aux fins d'entraînement […] d'intelligence artificielle* » | Exclu |
| Le Monde | ❌ | Flux RSS : « *usage strictement personnel, non professionnel et non collectif* » ; `robots.txt` hostile aux robots | Exclu |
| AFP Factuel | ❌ | [CGU AFP](https://www.afp.com/fr/liens-pratiques/conditions-generales-dutilisation-cgu) : « *opposition expresse […] au sens des articles L. 122-5-3.III. et R. 122-28* » ; HTTP 403 | Exclu ; verdicts AFP gardés en métadonnées via Google |
| EUvsDisinfo | ❌ (automatisation) | `robots.txt` : `Disallow: */feed/` ; base en 403 ; accès programmatique sur candidature | Piste : demande d'accès |
| FakeNewsNet / Fakeddit | ⚠️ | Aucune licence déclarée ; FakeNewsNet : « *cannot be distributed because of […] news publisher copy rights* » | Usage académique cité, sans redistribution — non retenus (labels anciens, URL mortes, supervision distante bruitée) |
| Wikinews | — | Licence CC BY 4.0, mais **projet fermé en mai 2026** | Plus de mise à jour : écarté |

Point technique notable : le module standard `urllib.robotparser` **ignore les jokers** des
`robots.txt` et autorisait à tort le flux d'EUvsDisinfo ; le pipeline utilise **Protego**.

---

## 5. Périmètre retenu

Trois sources complémentaires, toutes accessibles par **API officielle** et compatibles avec leurs
conditions d'utilisation :

| Rôle dans le dataset | Source | Ce qui est collecté | Ce qui est stocké |
|----------------------|--------|---------------------|-------------------|
| Exemples **labellisés** (faux, trompeur, vrai…) | Google Fact Check API | Allégations + verdicts de fact-checkers (FR, EN) | Allégation, verdict brut, fact-checker, URL, dates — **pas d'image** : les pages des fact-checkers ne sont pas ouvertes (leurs CGU l'interdisent) |
| **Volume** d'actualités récentes | NewsData.io | Articles de médias filtrés par catégorie (FR, EN) | Métadonnées + `image_url` ; image **vérifiée** (accessible, format, dimensions, empreinte) mais non conservée |
| Texte + image **réutilisables** | Global Voices | Articles complets (FR, EN) | Texte, image **si licence libre**, auteur, licence, lien (attribution) |

**Pourquoi ce choix** :

- **Labels fiables** : Google agrège les verdicts de dizaines de fact-checkers reconnus, y compris
  ceux dont les sites sont fermés à la collecte (AFP, PolitiFact, Snopes, franceinfo) — on récupère
  leurs **verdicts** sans copier leurs **contenus**.
- **Complémentarité** : labels (Google) + volume et fraîcheur (NewsData) + vraies paires texte-image
  réutilisables (Global Voices).
- **Respect des droits** : uniquement des API officielles ; images conservées seulement sous licence libre.
- **Automatisation** : trois API JSON stables, sans navigateur ni scraping fragile → planifiables
  dans Airflow.

---

## 6. Données à extraire et format de sortie

### Champs d'une publication

| Groupe | Champs | Rôle pour le détecteur |
|--------|--------|------------------------|
| **Identification** | `url` (identifiant naturel), `source`, `domain`, `extraction_run_id`, `collected_at` | Dédoublonnage, traçabilité, rejouabilité |
| **Texte** | `title`, `text` (corps ou allégation), `language` | Entrée NLP du modèle |
| **Image** | `image_url`, `image_sha256`, `image_width`, `image_height`, `image_format`, `image_stored` (booléen) | Entrée vision ; association texte-image |
| **Temps** | `published_at` | Détection d'images hors contexte (date), fraîcheur |
| **Label** | `label` (normalisé à l'étape 3), `raw_rating`, `rated_by`, `review_url`, `review_date` | Cible de l'apprentissage + traçabilité du verdict |
| **Droits** | `licence`, `author`, `attribution` | Respect des licences, attribution obligatoire (CC BY) |
| **Contexte** | `claimant`, `category`, `source_reliability` déclarée | Champs secondaires demandés par l'énoncé |

Une publication **sans image exploitable** est conservée dans les données brutes mais signalée ; le
dataset final distingue les entrées **multimodales complètes** des entrées **texte seul**.

Noms proposés lors de l'exploration ; les noms définitifs (en français : `titre`, `contenu`,
`date_publication`, `image_statut`…) et les entités sont décrits dans le modèle conceptuel (L4,
`docs/modele_conceptuel_donnees.md`).

### Format de sortie

| Étape | Format | Emplacement |
|-------|--------|-------------|
| Brut (sans perte, rejouable) | **JSON Lines** : une ligne = la réponse de la source | `data/raw/<source>/<horodatage>.jsonl` |
| Images (licence libre uniquement) | Fichiers nommés par empreinte SHA-256 (déduplication par contenu) | `data/images/<sha256>.<ext>` |
| Transformé | **Parquet** (typé, compressé) | `data/processed/` |
| Chargé | Tables PostgreSQL (schéma `checkit`, rôles séparés) | Entrepôt (étape 4) |

---

## 7. Limites et risques

1. **Déséquilibre modalité / label (risque majeur)** : avec ce périmètre, les exemples « faux »
   (Google) n'ont **pas d'image stockée**, alors que les exemples « vrai par proxy » (Global Voices)
   en ont. Un modèle pourrait apprendre un raccourci (« image présente = vrai ») au lieu de la
   véracité. Pistes : entraîner la partie image uniquement sur des paires de même provenance,
   récupérer les images au moment de l'entraînement à partir des URL, ou ajouter une source
   d'exemples faux sous licence ouverte. **Choix retenu à l'étape 3** : aucun label par proxy par
   défaut (`LABEL_PROXY_VRAI_SOURCES` vide) et deux indicateurs, `a_label` et `a_image`, pour
   constituer des jeux d'entraînement sans ce biais (voir § 8).
2. **« Vrai par proxy »** : un article de média n'a pas été vérifié ; il est *probablement* exact,
   pas *certifié*. Ce label est plus faible que ceux des fact-checkers et doit être distingué dans
   les données : `label_origine = proxy` (contre `fact_check`), proxy désactivé par défaut.
3. **Labels en texte libre** (~90 formulations) : la normalisation (étape 3) introduit des choix
   (« Trompeur » = faux ? « Manque de contexte » = ?) à documenter.
4. **Association texte-image** : l'image d'une page de vérification illustre l'**article du
   fact-checker** (parfois avec un bandeau « FAUX » — fuite du label dans l'image), pas le visuel
   viral vérifié : c'est une raison de plus pour ne pas l'utiliser. Pour NewsData et Global Voices,
   l'image est celle de l'article lui-même, donc associée au même texte.
5. **Dépendance aux services externes** : panne de l'API Google observée, quotas NewsData, structure
   des légendes Global Voices susceptible de changer → nouvelles tentatives, journalisation et
   alertes (étape 5).
6. **Couverture** : thèmes limités aux requêtes choisies pour Google ; volume NewsData plafonné par
   le quota gratuit ; peu d'images libres chez Global Voices (~1 sur 4).

---

## 8. Bilan de la mise en œuvre (07–15/10/2026)

Le périmètre retenu a été automatisé tel quel (DAG Airflow quotidien, étapes 2 à 5). Sur 4 lots
chargés, l'entrepôt compte **659 publications** :

| Source | Publications | Labellisées | Images |
|--------|--------------|-------------|--------|
| Google Fact Check | 142 | 136 | aucune (pages des fact-checkers non ouvertes) |
| Global Voices | 117 | 0 | **32 stockées** (licence libre) ; 85 seulement décrites (licence non libre : pas téléchargées) |
| NewsData.io | 400 | 0 | 351 contrôlées (accessibilité, format, dimensions), dont 305 valides ; non conservées |

Ce que l'exploitation a confirmé :

- **Droits** : aucune page d'éditeur ouverte ; seules les images Global Voices sous licence libre
  sont stockées, avec auteur et licence.
- **Labels** : 136 publications labellisées, toutes par des fact-checkers — faux 92, trompeur 28,
  vrai 13, non vérifiable 3. Le déséquilibre prévu (§ 3.3) se vérifie : « vrai » ≈ 10 %.
- **Risque n° 1 (§ 7)** confirmé : aucune publication n'est à la fois labellisée et illustrée.
  Le jeu de données est complet pour l'ETL, mais l'apprentissage multimodal demandera une source
  d'exemples labellisés avec image (ou la récupération des images au moment de l'entraînement).
- **Dépendance aux services externes** : Global Voices impose ≈ 20 min par lot (`Crawl-delay` de
  10 s), soit l'essentiel de la durée d'un run (19 à 24 min) ; NewsData a consommé 10 crédits sur
  200 lors du run mesuré du 15/10 ; une source en panne n'arrête pas le lot (échec contrôlé du
  14/10 : les deux autres sources ont été chargées).
- **Qualité des images** : 49 à 62 % des images proposées sont exploitables par lot (rejets :
  format, taille, visuels génériques).

## Références

- Ressource de l'énoncé : *Multimodal Fake News Detection: A Survey*.
- Shu K., Mahudeswaran D., Wang S., Lee D., Liu H. — *FakeNewsNet: A Data Repository with News
  Content, Social Context, and Spatiotemporal Information for Studying Fake News on Social Media*,
  Big Data, 2020.
- Nakamura K., Levy S., Wang W. Y. — *r/Fakeddit: A New Multimodal Benchmark Dataset for
  Fine-grained Fake News Detection*, LREC 2020.
- Schema.org — type [`ClaimReview`](https://schema.org/ClaimReview) (format des vérifications).
- Directive (UE) 2019/790, art. 4 ; Code de la propriété intellectuelle, art. L122-5-3.
- Google Fact Check Tools API : <https://developers.google.com/fact-check/tools/api>.
- NewsData.io : <https://newsdata.io/documentation>.
- Global Voices, politique d'attribution :
  <https://globalvoices.org/about/global-voices-attribution-policy/>.
