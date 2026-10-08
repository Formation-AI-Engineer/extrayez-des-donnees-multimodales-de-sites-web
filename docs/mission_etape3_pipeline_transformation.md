# Mission — Étape 3 : Implémentez un pipeline de transformation

## Énoncé
Développer un **pipeline Python modulaire** qui transforme les données extraites en format exploitable
(**nettoyage, normalisation, mapping, génération de colonnes**). Pipeline **reproductible** et
**journalisé**. Documenter les données avec un **schéma conceptuel** précisant les champs (titre,
contenu, URL image, métadonnées), leurs **types** et leur **rôle dans le cas d'usage** (classification, NLP).

- **Prérequis** : données brutes extraites (étape 2).
- **Livrable L3** : **pipeline de transformation reproductible** (.py/.ipynb) — nettoyage, renommage, vérifications, export.
- **Livrable L4** : **schéma de données finalisé** (PDF ou Mermaid) — modèle **conceptuel** : champs, types, relations, aligné sur l'usage IA.
- **Recommandations** : étapes **lecture → traitement → export** ; fonctions modulaires (ex.
  `nettoie_texte()`, `valide_image()`) ; `logging` pour **chaque transformation** ; Mermaid / draw.io.
- **Vigilance** : **schéma technique (SQL) ≠ modèle conceptuel** ; **exploration ≠ transformation** ;
  **vérifier l'association texte-image**.
- **Ressource** : cours *Nettoyez et analysez votre jeu de données*.

> **Modèle conceptuel** : entités, attributs, relations, contraintes en langage **métier**, indépendant
> de la technologie. **Schéma physique** : tables, colonnes, types SGBD, index, clés — spécifique à PostgreSQL (étape 4).

## Transformations prévues
| Fonction | Rôle |
|----------|------|
| `lire_brut()` | Charger les JSONL d'un run, ajouter `source`, `extraction_run_id` |
| `mapper_source()` | Renommer les champs propres à chaque source vers le schéma commun |
| `nettoie_texte()` | Supprimer HTML, espaces, caractères de contrôle ; normaliser Unicode (NFC) ; longueur min |
| `normalise_date()` | Dates → UTC ISO 8601 ; rejet des dates futures / invalides |
| `detecte_langue()` | Langue déclarée ou détectée ; code ISO 639-1 |
| `normalise_label()` | Notations des fact-checkers (« False », « Pants on Fire », « Faux », « Trompeur »…) → `faux` / `trompeur` / `vrai` / `non_verifiable` + projection binaire |
| `valide_image()` | Fichier présent, ouvrable par Pillow, format autorisé, dimensions min, hash ; `image_valid` |
| `verifie_association()` | Image rattachée à la même entrée (même URL d'article) ; pas d'image générique (logo, placeholder) |
| `deduplique()` | Par URL canonique puis par hash de contenu (texte + image) |
| `genere_colonnes()` | `domain`, `text_length`, `has_label`, `content_hash`… |
| `exporte()` | Parquet partitionné par date d'extraction + rapport de qualité du run (compteurs) |

Chaque fonction logue **entrées / sorties / rejets avec motif** → alimente les KPI de l'étape 5.

## Modèle conceptuel (ébauche initiale)

> Version finale : [`modele_conceptuel_donnees.md`](modele_conceptuel_donnees.md) (L4).
```mermaid
erDiagram
    SOURCE ||--o{ PUBLICATION : publie
    PUBLICATION ||--o{ IMAGE : illustre
    PUBLICATION ||--o| VERDICT : "est évaluée par"
    EXTRACTION_RUN ||--o{ PUBLICATION : collecte

    SOURCE {
        string nom
        string type "API, RSS, dataset"
        string domaine
        string fiabilite_declaree
    }
    PUBLICATION {
        string url "identifiant naturel"
        string titre "NLP"
        string contenu "NLP"
        string langue
        datetime date_publication
        string auteur "pseudonymisé"
    }
    IMAGE {
        string url
        string empreinte "sha256"
        int largeur
        int hauteur
        string format
        bool valide "vision"
    }
    VERDICT {
        string label "cible de classification"
        string notation_originale
        string verificateur
        string url_verification
    }
    EXTRACTION_RUN {
        string identifiant
        datetime debut
        int nb_extraits
        int nb_valides
    }
```

## Tâches
- [x] Module `checkit/transform/` (fonctions ci-dessus) + tests unitaires
  - [x] `schema.py` : schéma commun (28 colonnes : type, rôle, description) — base du L4
  - [x] `mapping.py` : `lire_brut()`, `latest_run_id()`, un mapping par source, `publication_id`
    stable ; titre de l'article de vérification isolé dans `verdict_titre` (fuite du verdict)
  - [x] `clean.py` : `nettoie_texte()` (HTML sans légendes/crédits photo, entités, NFC,
    contrôles, espaces), `normalise_date()` (UTC, rejet futur / < 1990), `normalise_langue()`
    (langue **déclarée** par la source → ISO 639-1 : pas de détection nécessaire)
  - [x] `labels.py` : `normalise_label()` (table exacte puis mots-clés sur la 1re proposition :
    « False. The video shows… » → `faux`), `projection_binaire()`, `etiquette()` →
    `label` / `label_binaire` / `label_origine` (fact_check / proxy) ; proxy « vrai »
    paramétrable (`LABEL_PROXY_VRAI_SOURCES`), vide par défaut ; satire / parodie → pas de label.
    Sur le lot du 07/10 : 118 notations sur 124 classées (6 ambiguës ou satiriques)
  - [x] `images.py` : `valide_image()` (fichier stocké présent, intact — même SHA-256 —,
    lisible, JPEG / PNG / WEBP, plus petit côté ≥ `IMAGE_MIN_SIDE` ; image non stockée jugée sur
    ses métadonnées) et `verifie_association()` (écarte les visuels génériques : nom de fichier
    type logo / lazy / placeholder, ou même image sur plus de 2 articles) → `image_valide`,
    `image_rejet`. Lot du 07/10 : 121 images valides (29 Global Voices, 92 NewsData),
    2 génériques, 1 vignette 80×80
  - [x] `dedup.py` : `url_canonique()` (https, sans `www.`, `utm_*`, ancre, `/` final) et
    `deduplique()` (par URL canonique puis par empreinte du contenu ; 1re collecte gardée)
  - [x] `pipeline.py` : `transforme()` enchaîne lecture → mapping → nettoyage → label → image →
    rejets motivés (sans URL, texte < `TEXT_MIN_CHARS`, langue non gérée, date invalide) →
    association → `genere_colonnes()` (`longueur_texte`, `a_label`, `a_image`,
    `empreinte_contenu`) → dédoublonnage → export. Date « future » jugée par rapport à la date de
    **collecte** (et non l'heure d'exécution) : même lot → même sortie
  - [x] `export.py` : `exporte()` → `data/processed/publications/date_extraction=…/<run>.parquet`,
    `rejets/…` (motif de chaque rejet) et `rapports/<run>.json` (rapport de qualité : entrées,
    rejets par motif, sorties, labels, images) ; types imposés par `schema.py`.
    Lot du 07/10 : 300 entrées → 298 publications (2 vérifications sans date), 93 labels,
    121 images valides
- [x] CLI `python -m checkit.transform [--run-id …]` (défaut : lot le plus récent ; code de
  sortie 1 en cas d'échec) ; même entrée → même sortie : deux exécutions sur le lot du 07/10
  produisent des fichiers Parquet et JSON **identiques à l'octet près** (test automatisé)
- [x] Table de mapping des labels documentée (sources des notations) :
  [`table_correspondance_labels.md`](table_correspondance_labels.md) — catégories, règles,
  justifications, couverture sur les lots du 07/10 (118 / 124 classées), échelles PolitiFact /
  Snopes / ClaimReview
- [x] L4 : [`modele_conceptuel_donnees.md`](modele_conceptuel_donnees.md) — diagramme Mermaid
  final (8 entités : SOURCE, LOT_EXTRACTION, PUBLICATION, IMAGE, VERIFICATION, VERIFICATEUR,
  LABEL, REJET), cardinalités, contraintes, type / rôle / usage par le modèle de chaque attribut,
  fuites de la cible signalées ; export PDF à faire au packaging (bilan)
