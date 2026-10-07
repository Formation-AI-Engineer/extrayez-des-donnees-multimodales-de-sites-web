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

## 3. Questions ouvertes
- [ ] **Déséquilibre modalité / label** : les exemples « faux » (Google Fact Check) n'ont pas d'image stockée, les « vrai par proxy » (Global Voices) en ont → risque que le modèle apprenne « image présente = vrai ». Quelle stratégie attendue ?
- [ ] **Droits d'usage** : les éditeurs s'opposent à la fouille de données (L122-5-3). Pour un projet de formation, faut-il s'en tenir aux sources sous licence ouverte pour **stocker les images**, ou conserver seulement les URL des autres sources suffit-il ?
- [ ] Nombre de sources à **automatiser** dans le pipeline : 3 suffisent-elles si le rapport en qualifie davantage ?
- [ ] Labels : une source « fiable » non fact-checkée (NewsData.io, médias) peut-elle servir de classe « vrai » par proxy ?
- [ ] Livrables multi-fichiers (paquet `checkit`) : dépôt en dossier zippé accepté pour L2 / L3 ?
- [ ] Le TaskFlow API (`@task`) est-il accepté à la place de `PythonOperator` ? (choix actuel : `PythonOperator`, comme demandé)
- [ ] Niveau attendu pour le chiffrement des données sensibles (pgcrypto, TLS) ?
- [x] Datasets historiques (FakeNewsNet / Fakeddit) : à intégrer au pipeline ou seulement au rapport ?
  → **écartés** (07/10/2026) : aucune licence ; FakeNewsNet impose de scraper les sites des
  éditeurs (exclus pour leurs CGU) et l'API Twitter (payante) ; Fakeddit = contenus Reddit, dont
  les CGU interdisent l'entraînement d'IA sans l'accord des auteurs, et labels déduits du
  subreddit (supervision distante). Cités seulement dans le rapport L1.
