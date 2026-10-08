# Modèle conceptuel des données — CheckIt.AI (L4)

Modèle **conceptuel** des données produites par le pipeline : entités, attributs, relations et
contraintes, exprimés en **langage métier** et indépendants de la technologie. Le schéma
**physique** (tables, types PostgreSQL, clés, index) est l'objet de l'étape 4.

Le modèle sert un cas d'usage précis : entraîner un **détecteur de désinformation multimodal**
(texte + image). Chaque attribut a donc un **rôle** :

| Rôle | Signification |
|------|---------------|
| **classification** | Cible du modèle (label) ou variable explicative structurée (source, domaine, date) |
| **NLP** | Texte à analyser |
| **vision** | Image à analyser |
| **traçabilité** | Provenance, rejouabilité, audit (n'entre pas dans le modèle) |
| **droits** | Licence et attribution : ce qu'on a le droit de stocker et de réutiliser |
| **qualité** | Contrôles et indicateurs (KPI de l'étape 5) |

## 1. Diagramme entité-association

```mermaid
erDiagram
    SOURCE ||--o{ PUBLICATION : publie
    LOT_EXTRACTION ||--o{ PUBLICATION : collecte
    LOT_EXTRACTION ||--o{ REJET : "écarte"
    PUBLICATION ||--o| IMAGE : "est illustrée par"
    PUBLICATION ||--o| VERIFICATION : "est évaluée par"
    VERIFICATEUR ||--o{ VERIFICATION : "rédige"
    PUBLICATION ||--o| LABEL : porte
    VERIFICATION ||--o| LABEL : "détermine"

    SOURCE {
        string nom "factcheck, newsdata, globalvoices"
        string type "fact_check, presse, media_citoyen"
        string mode_acces "API REST"
        string conditions_usage "licence, CGU"
    }
    LOT_EXTRACTION {
        string identifiant "horodatage UTC"
        datetime date_collecte
        int nb_entrees "qualité"
        int nb_rejets "qualité"
        int nb_publications "qualité"
    }
    PUBLICATION {
        string identifiant "empreinte (source, URL)"
        string url "traçabilité"
        string domaine "classification"
        string titre "NLP"
        string contenu "NLP"
        string langue "NLP, ISO 639-1"
        datetime date_publication "classification"
        string auteur "droits"
        string editeur "classification"
        string licence_texte "droits"
        int longueur_texte "qualité"
        string empreinte_contenu "qualité"
    }
    IMAGE {
        string url "traçabilité"
        string fichier "vision, si licence libre"
        string empreinte "SHA-256, qualité"
        string format "vision"
        int largeur "vision"
        int hauteur "vision"
        string licence "droits"
        string statut "qualité"
        bool valide "vision"
        string motif_rejet "qualité"
    }
    VERIFICATION {
        string notation_originale "traçabilité"
        string titre_article "à exclure de l'entraînement"
        string url "traçabilité"
        datetime date_verification "traçabilité"
    }
    VERIFICATEUR {
        string nom "ex. Factuel AFP"
    }
    LABEL {
        string categorie "classification : faux, trompeur, vrai, non_verifiable"
        int cible_binaire "classification : 1 désinformation, 0 vrai"
        string origine "fact_check ou proxy"
    }
    REJET {
        string publication "identifiant"
        string motif "qualité"
    }
```

## 2. Entités

| Entité | Définition métier |
|--------|-------------------|
| **SOURCE** | Fournisseur de contenus interrogé par le pipeline. Ses **conditions d'usage** décident de ce qu'on peut stocker (texte, image) |
| **LOT_EXTRACTION** | Une exécution de l'extraction : toutes les sources d'un même lot partagent son identifiant. Unité de rejouabilité et de suivi |
| **PUBLICATION** | Un contenu à classer : article de presse, article de média citoyen, ou **allégation** vérifiée par un fact-checker |
| **IMAGE** | Visuel rattaché à la publication **dans la même entrée** de la source (champ de l'article, première image du corps) |
| **VERIFICATION** | Article d'un fact-checker qui évalue une allégation |
| **VERIFICATEUR** | Organisation de fact-checking (AFP, TF1 Info, Snopes, PolitiFact…) |
| **LABEL** | Verdict **normalisé**, cible du modèle (cf. [`table_correspondance_labels.md`](table_correspondance_labels.md)) |
| **REJET** | Élément brut écarté par le pipeline, avec son motif |

## 3. Relations et cardinalités

| Relation | Cardinalité | Règle métier |
|----------|:---:|---|
| SOURCE *publie* PUBLICATION | 1 — 0..n | Une publication vient d'une seule source |
| LOT_EXTRACTION *collecte* PUBLICATION | 1 — 0..n | Une publication appartient au lot qui l'a collectée |
| LOT_EXTRACTION *écarte* REJET | 1 — 0..n | Chaque rejet est daté par son lot et motivé |
| PUBLICATION *est illustrée par* IMAGE | 1 — 0..1 | Une seule image retenue par publication (la principale) ; aucune si la source n'en fournit pas |
| PUBLICATION *est évaluée par* VERIFICATION | 1 — 0..1 | Seules les allégations (source `fact_check`) ont une vérification ; on retient le premier avis (97 % n'en ont qu'un) |
| VERIFICATEUR *rédige* VERIFICATION | 1 — 0..n | |
| PUBLICATION *porte* LABEL | 1 — 0..1 | Une publication sans label reste utile (pré-entraînement, analyse) mais pas comme exemple supervisé |
| VERIFICATION *détermine* LABEL | 1 — 0..1 | Label d'origine `fact_check` ; sinon label `proxy` déduit de la SOURCE, si ce choix est activé |

## 4. Contraintes

- **Identité** : une publication est identifiée par sa source et son URL ; son identifiant est
  **stable** (même source, même URL → même identifiant, à chaque exécution).
- **Unicité** : pas deux publications de même URL canonique ni de même contenu (titre, contenu et
  image) dans un lot.
- **Complétude** : toute publication a une URL, un texte d'au moins 20 caractères, une langue
  (`fr`, `en`) et une date de publication valide (ni future par rapport à la collecte, ni
  antérieure à 1990). Sinon : REJET motivé.
- **Image** : *valide* seulement si elle est lisible, intacte (empreinte), au format JPEG, PNG ou
  WEBP, d'au moins 150 px de côté, et propre à la publication (pas un logo ni un visuel répété
  sur plusieurs articles). Le **fichier** n'est conservé que si sa licence est libre.
- **Label** : catégorie dans {faux, trompeur, vrai, non_verifiable} ; cible binaire 1 pour faux et
  trompeur, 0 pour vrai, vide sinon. Satire et parodie ne reçoivent pas de label (*opinion ≠
  désinformation*).
- **Droits** : l'auteur et la licence du texte sont conservés pour toute publication sous licence
  ouverte (attribution CC BY obligatoire).

## 5. Attributs : type, rôle et usage par le modèle

Correspondance avec les colonnes de l'export Parquet (`data/processed/publications/`), définies
dans `checkit/transform/schema.py`. Colonne **Modèle** : ✔ variable d'entrée, 🎯 cible,
✘ exclue de l'entraînement.

### PUBLICATION

| Attribut (colonne) | Type | Rôle | Modèle | Description |
|---|---|---|:---:|---|
| `publication_id` | texte | traçabilité | ✘ | Empreinte de (source, URL) |
| `url` | texte | traçabilité | ✘ | Adresse de la publication |
| `domaine` | texte | classification | ✔ | Domaine de l'URL (ex. `ladepeche.fr`) |
| `titre` | texte | NLP | ✔ | Titre de l'article, ou texte de l'allégation |
| `contenu` | texte | NLP | ✔ | Texte nettoyé (description ou article complet) |
| `langue` | texte | NLP | ✔ | Code ISO 639-1 |
| `date_publication` | date-heure | classification | ✔ | Date de publication ou de l'allégation (UTC) |
| `auteur` | texte | droits | ✘ | Auteur (attribution) ou personne à l'origine de l'allégation |
| `editeur` | texte | classification | ✔ | Média ou site |
| `licence_texte`, `licence_texte_url` | texte | droits | ✘ | Licence du texte |
| `longueur_texte` | entier | qualité | ✔ | Caractères du titre et du contenu |
| `empreinte_contenu` | texte | qualité | ✘ | SHA-256 du titre, du contenu et de l'image |
| `a_label`, `a_image` | booléen | classification / vision | ✘ | Filtres de constitution des jeux d'entraînement |

### SOURCE et LOT_EXTRACTION

| Attribut (colonne) | Type | Rôle | Modèle | Description |
|---|---|---|:---:|---|
| `source` | texte | traçabilité | ✘ | Extracteur : `factcheck`, `newsdata`, `globalvoices` |
| `source_type` | texte | classification | ✘ | `fact_check`, `presse`, `media_citoyen` — **fuite** : prédit le label (toutes les allégations viennent des fact-checkers) |
| `extraction_run_id` | texte | traçabilité | ✘ | Identifiant du lot |
| `collected_at` | date-heure | traçabilité | ✘ | Date de collecte (UTC) |

### IMAGE

| Attribut (colonne) | Type | Rôle | Modèle | Description |
|---|---|---|:---:|---|
| `image_url` | texte | traçabilité | ✘ | URL d'origine |
| `image_path` | texte | vision | ✔ | Fichier stocké (licence libre uniquement) |
| `image_sha256` | texte | qualité | ✘ | Empreinte du fichier (intégrité, doublons) |
| `image_format` | texte | vision | ✘ | JPEG, PNG, WEBP |
| `image_largeur`, `image_hauteur` | entier | vision | ✘ | Dimensions en pixels (prétraitement) |
| `image_licence` | texte | droits | ✘ | Licence d'après la légende |
| `image_statut` | texte | qualité | ✘ | `stockee`, `controlee`, `non_telechargee`, `absente`, `invalide` |
| `image_valide` | booléen | vision | ✘ | Image exploitable (filtre) |
| `image_rejet` | texte | qualité | ✘ | Motif du rejet de l'image |

### VERIFICATION, VERIFICATEUR et LABEL

| Attribut (colonne) | Type | Rôle | Modèle | Description |
|---|---|---|:---:|---|
| `verdict_original` | texte | traçabilité | ✘ | Notation du fact-checker, telle quelle — **c'est le label en clair** |
| `verdict_titre` | texte | traçabilité | ✘ | Titre de l'article de vérification — **révèle souvent le verdict** (« … relancent de fausses allégations ») |
| `verificateur` | texte | traçabilité | ✘ | Fact-checker |
| `url_verification` | texte | traçabilité | ✘ | Article de vérification |
| `date_verification` | date-heure | traçabilité | ✘ | Date de la vérification |
| `label` | texte | classification | 🎯 | `faux`, `trompeur`, `vrai`, `non_verifiable` |
| `label_binaire` | entier | classification | 🎯 | 1 = désinformation, 0 = vrai |
| `label_origine` | texte | classification | ✘ | `fact_check` ou `proxy` (pondération, analyse des biais) |

### REJET

Export séparé (`data/processed/rejets/`) : `publication_id`, `source`, `extraction_run_id`, `url`,
`titre`, `motif` (« date absente ou invalide », « doublon (URL) »…).

## 6. Points de vigilance pour l'usage IA

- **Fuites de la cible** : `verdict_original`, `verdict_titre`, `verificateur`, `url_verification`
  et `source_type` révèlent le label ; ils sont gardés pour la traçabilité, **jamais** comme
  variables d'entrée.
- **Déséquilibre modalité / label** : les allégations (labels `faux` / `trompeur`) n'ont pas
  d'image stockée, alors que les articles Global Voices en ont. Un modèle pourrait apprendre
  « image présente = vrai » : les jeux d'entraînement multimodaux doivent être constitués avec
  `a_label` et `a_image`, et cette corrélation contrôlée.
- **Association texte-image** : l'image est celle de l'article, pas toujours le visuel viral
  vérifié ; elle illustre le sujet plus qu'elle ne prouve l'allégation.
