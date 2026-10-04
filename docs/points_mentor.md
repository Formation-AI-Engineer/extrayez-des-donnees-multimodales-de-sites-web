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

## 3. Questions ouvertes
- [ ] Nombre de sources à **automatiser** dans le pipeline : 3 suffisent-elles si le rapport en qualifie davantage ?
- [ ] Labels : une source « fiable » non fact-checkée (NewsData.io, médias) peut-elle servir de classe « vrai » par proxy ?
- [ ] Livrables multi-fichiers (paquet `checkit`) : dépôt en dossier zippé accepté pour L2 / L3 ?
- [ ] Le TaskFlow API (`@task`) est-il accepté à la place de `PythonOperator` ? (choix actuel : `PythonOperator`, comme demandé)
- [ ] Niveau attendu pour le chiffrement des données sensibles (pgcrypto, TLS) ?
- [ ] Datasets historiques (FakeNewsNet / Fakeddit) : à intégrer au pipeline ou seulement au rapport ?
