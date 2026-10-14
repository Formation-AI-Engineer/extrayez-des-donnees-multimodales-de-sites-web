# Problèmes, contraintes & questions pour le mentor

Journal des difficultés, contraintes et décisions rencontrées pendant le projet, à présenter en
session de mentorat. Les **questions ouvertes** sont regroupées en fin de document.

---

## 1. Contraintes techniques (environnement local)

### 1.1 Port 8080 déjà occupé
- **Constat** : un autre conteneur de la machine publie déjà le port 8080.
- **Solution** : port de l'UI Airflow configurable (`AIRFLOW_WEB_PORT`, défaut **8081**).

### 1.2 WSL2 : disque lent, 8 Go de RAM
- Démarrage d'Airflow de plusieurs minutes (checkpoint PostgreSQL de ~170 s au premier lancement) ;
  healthcheck du `dag-processor` allongé à 30 s.
- **LocalExecutor** au lieu de Celery (pas de Redis / worker / flower) pour économiser la mémoire.

## 2. Décisions et écarts par rapport à l'énoncé (à justifier)

### 2.1 Airflow 3.3 (et non 2.x)
- Version stable actuelle ; imports différents des tutoriels anciens :
  `airflow.sdk.DAG`, `airflow.providers.standard.operators.python.PythonOperator`.
- Nouveaux composants : `api-server` (remplace `webserver`) et `dag-processor` séparé.

### 2.2 Code métier hors des DAGs
- Les fonctions vivent dans le paquet `checkit` (testable sans Airflow) ; le DAG ne fait que les
  appeler. L'énoncé recommande d'« inclure les fonctions de l'étape 3 directement dans le DAG » →
  on les **importe** plutôt que de les copier (une seule source de vérité). À valider.

### 2.3 Entrepôt PostgreSQL séparé de la base d'Airflow
- Contrairement au tutoriel (qui écrit dans la base de métadonnées d'Airflow) : séparation des
  responsabilités et des droits.

### 2.4 Sources : canaux officiels d'abord
- RSS d'AFP Factuel refusé (403) ; RSS du Monde réservé à un usage personnel → exclus ou justifiés.

### 2.5 Droits d'usage : la plupart des éditeurs s'opposent à la fouille de données
- Vérification des CGU (06/10/2026) : AFP, franceinfo, France 24, Le Monde, Snopes, PolitiFact
  **interdisent** la collecte automatisée ou la constitution d'une base, souvent explicitement pour
  l'entraînement d'IA (opposition **L122-5-3 CPI** / art. 4 directive 2019/790, `tdm-reservation`,
  `ai-train=no`).
- **Décision** : pipeline limité à **Google Fact Check API** (métadonnées + labels),
  **NewsData.io** (métadonnées + URL d'image, image vérifiée mais non conservée) et **Global Voices**
  (licence **CC BY** : texte + image conservés si la légende indique une licence libre).
- Détail et citations : `mission_etape1_exploration_sources.md`, section « Droits d'usage ».

## 3. Étape 3 : pipeline de transformation (L3, L4)

### 3.1 Résultat sur le lot du 07/10/2026
- 300 entrées → **298 publications** (2 vérifications sans date rejetées) ; 152 fr, 146 en.
- **93 publications labellisées** (65 faux, 17 trompeur, 9 vrai, 2 non vérifiable), toutes issues
  de Google Fact Check ; 118 notations sur 124 classées (6 ambiguës ou satiriques).
- **121 images valides** (29 Global Voices, 92 NewsData) ; 2 visuels génériques et 1 vignette 80×80
  écartés. Rapport de qualité : `data/processed/rapports/20261007T155606Z.json`.
- **Reproductibilité** : deux exécutions sur le même lot → Parquet et JSON identiques à l'octet près
  (test automatisé).

### 3.2 Décisions et écarts par rapport à l'énoncé
- **Paquet `checkit/transform/`** (8 modules + CLI `python -m checkit.transform`) plutôt qu'un seul
  `.py` / `.ipynb` : fonctions testables séparément, réutilisées telles quelles par le DAG (étape 4).
- **Fuite de la cible** : le titre de l'article de vérification (« False. The video shows… ») est
  isolé dans `verdict_titre`, hors des entrées du modèle.
- **Langue déclarée par la source** (→ ISO 639-1) au lieu d'une détection automatique
  (`detecte_langue()` prévu au départ) : les trois sources la fournissent.
- **Date « future » jugée par rapport à la date de collecte**, et non à l'heure d'exécution :
  condition de la reproductibilité.
- **Proxy « vrai » paramétrable mais vide par défaut** (`LABEL_PROXY_VRAI_SOURCES`) : aucune source
  non fact-checkée n'est labellisée sans décision explicite ; satire / parodie → pas de label
  (opinion ≠ désinformation).
- **L4 en Mermaid** (`modele_conceptuel_donnees.md`, 8 entités) ; export PDF prévu au packaging.

## 4. Étape 4 : orchestration Airflow et entrepôt (L5)

### 4.1 Résultats (14/10/2026)
- **Run planifié réussi** : 7 tâches en succès au 1er essai, 19 min 44 s ; lot de 300 publications,
  dont **148 nouvelles** (152 déjà en base depuis le 07/10, reconnues par l'upsert).
- **Idempotence** : `load_staging` + `merge_publications` rejouées → 0 insertion, 0 modification.
- **Échec contrôlé** (clé Google invalide) : `extract_factcheck` → HTTP 400, 2 nouvelles tentatives
  puis échec ; les 2 autres sources, la transformation et le chargement réussissent (200
  publications). Échec consigné dans `metriques_taches`.
- Entrepôt au 14/10 : 3 lots, 546 publications. Preuves : `docs/captures/etape4/` (10 captures).

### 4.2 Décisions
- **Schéma physique = une table par entité du L4** (noms français, traçabilité conceptuel →
  physique) ; cardinalités 0..1 par clé primaire = clé étrangère ; règles métier en `CHECK`
  (label ↔ cible binaire, image valide ↔ sans motif de rejet) ; images hors base (chemin + SHA-256) ;
  rapport de qualité du lot en `jsonb`.
- **Chiffrement réversible des auteurs** (`pgp_sym_encrypt`, clé dans `.env`, jamais en base) plutôt
  qu'une empreinte salée : l'auteur est une donnée personnelle (personne à l'origine d'une
  allégation, journaliste), mais l'attribution CC BY de Global Voices impose de pouvoir le citer.
  Le rôle lecture seule ne voit que le chiffré.
- **Staging puis fusion** (comme le tutoriel Airflow) : tables de transit non journalisées,
  **fermées au rôle lecture seule** (auteur en clair) et vidées après chaque fusion ; la fusion
  refuse un staging vide ou incomplet (fusion relancée seule).
- **Un `PythonOperator` = un appel** à `checkit/orchestration.py` ; seul l'identifiant du lot passe
  par XCom, les données par fichiers et par l'entrepôt.
- **Une source en panne ne bloque pas le pipeline** (`trigger_rule="all_done"`, au moins 2 sources
  sur 3, réglable par `MIN_SOURCES_EXTRAITES`).
- **Échec contrôlé sans toucher au `.env`** : surcharge docker (`docker/echec_controle.yml`) qui
  change la clé dans le seul scheduler ; test rejouable et documenté.

### 4.3 Constats techniques
- **Global Voices ≈ 20 min par lot** (Crawl-delay respecté pour chaque article et chaque image) :
  limite des extractions portée de 20 à 45 min après un 1er run à 19 min 28 s.
- **Image Airflow à reconstruire** : elle datait d'avant l'ajout de `protego` (étape 1) → DAG non
  importé. À faire après chaque nouvelle dépendance (le code, lui, est monté).
- **Logs** : la console du paquet `checkit` écrivait sur la sortie d'erreur, qu'Airflow classe en
  `ERROR`, et doublait chaque message → console désactivée quand `logging` est déjà configuré.
- `airflow tasks clear` (CLI) n'a rien effacé, sans message ; relance de tâches faite par l'**API
  REST** d'Airflow.

## 5. Questions ouvertes
- [ ] **Run vert malgré une tâche en échec** (étape 4) : Airflow juge un run sur ses dernières tâches ; quand une source échoue, le run reste « réussi » et l'échec n'est visible que sur la tâche. Acceptable (choix « une source en panne ne bloque pas le pipeline »), ou faut-il une tâche finale de contrôle qui met le run en échec si une source manque ?
- [ ] **Durée d'extraction de Global Voices** (~20 min pour 100 articles, imposée par son Crawl-delay) : réduire le nombre d'articles par lot, ou accepter cette durée pour un lot quotidien ?
- [ ] **Aucun exemple à la fois labellisé et illustré** (étape 3) : les 93 labels viennent tous de Google Fact Check (pas d'image stockée), les 121 images valides de Global Voices / NewsData (sans label). Le jeu n'est donc pas encore multimodal pour l'entraînement, et la classe « vrai » ne compte que 9 exemples. Acceptable pour un projet centré ETL, ou faut-il une stratégie (proxy « vrai », URL d'image des fact-checks, autre source labellisée) ?
- [ ] **Format des livrables L3 / L4** : paquet multi-fichiers accepté pour L3 ? Mermaid dans un `.md` suffit-il pour L4, ou PDF obligatoire ?
- [ ] **Déséquilibre modalité / label** : les exemples « faux » (Google Fact Check) n'ont pas d'image stockée, les « vrai par proxy » (Global Voices) en ont → risque que le modèle apprenne « image présente = vrai ». Quelle stratégie attendue ?
- [ ] **Droits d'usage** : les éditeurs s'opposent à la fouille de données (L122-5-3). Pour un projet de formation, faut-il s'en tenir aux sources sous licence ouverte pour **stocker les images**, ou conserver seulement les URL des autres sources suffit-il ?
- [ ] Nombre de sources à **automatiser** dans le pipeline : 3 suffisent-elles si le rapport en qualifie davantage ?
- [ ] Labels : une source « fiable » non fact-checkée (NewsData.io, médias) peut-elle servir de classe « vrai » par proxy ?
- [ ] Livrables multi-fichiers (paquet `checkit`) : dépôt en dossier zippé accepté pour L2 / L3 ?
- [ ] Le TaskFlow API (`@task`) est-il accepté à la place de `PythonOperator` ? (choix actuel : `PythonOperator`, comme demandé)
- [ ] Niveau attendu pour le chiffrement des données sensibles ? En place (étape 4) : auteurs chiffrés (`pgcrypto`), authentification SCRAM, port de l'entrepôt limité à `127.0.0.1`, rôles séparés ; **pas de TLS** entre conteneurs (réseau docker interne). Suffisant ?
- [x] Datasets historiques (FakeNewsNet / Fakeddit) : à intégrer au pipeline ou seulement au rapport ?
  → **écartés** (07/10/2026) : aucune licence ; FakeNewsNet impose de scraper les sites des
  éditeurs (exclus pour leurs CGU) et l'API Twitter (payante) ; Fakeddit = contenus Reddit, dont
  les CGU interdisent l'entraînement d'IA sans l'accord des auteurs, et labels déduits du
  subreddit (supervision distante). Cités seulement dans le rapport L1.
