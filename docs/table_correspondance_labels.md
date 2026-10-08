# Table de correspondance des labels de véracité

Les fact-checkers indexés par la **Google Fact Check Tools API** publient leur verdict dans le
champ `textualRating` du format **ClaimReview**, en **texte libre** : chacun a sa propre échelle,
dans sa langue, avec sa casse, parfois sous forme d'une phrase entière. Sur l'échantillon exploré à
l'étape 1, on comptait **90 notations différentes** pour 305 vérifications.

Le pipeline les ramène à **quatre catégories communes**, puis à une **cible binaire**.
Implémentation : `checkit/transform/labels.py` (`normalise_label()`, `projection_binaire()`,
`etiquette()`) ; tests : `tests/test_transform_labels.py`.

## 1. Catégories cibles

| Label | Définition | Cible binaire (`label_binaire`) |
|-------|-----------|:---:|
| `faux` | Affirmation fausse ; image ou vidéo truquée, détournée ou générée par IA | **1** (désinformation) |
| `trompeur` | En partie vrai, sorti de son contexte, exagéré, déformé | **1** (désinformation) |
| `vrai` | Affirmation exacte | **0** |
| `non_verifiable` | Preuves insuffisantes pour trancher | vide |
| *(aucun)* | Hors du vrai / faux (satire, parodie), ou notation non reconnue | vide |

`label_origine` précise la provenance : `fact_check` (notation d'un fact-checker) ou `proxy`
(contenu d'une source réputée fiable, étiqueté `vrai` par hypothèse ; désactivé par défaut,
paramètre `LABEL_PROXY_VRAI_SOURCES`).

## 2. Règles de classement

La notation est d'abord **simplifiée** (minuscules, sans accents, espaces et apostrophes
normalisés : « Plutôt Vrai » → `plutot vrai`), puis classée en trois temps :

1. **Correspondance exacte** dans la table ci-dessous (toute la notation) ;
2. sinon, correspondance exacte de la **première proposition** (texte avant le premier `.`, `:`
   ou `;`) : « False. The video shows a tent on fire beside the church. » → `false` → `faux` ;
3. sinon, **mots-clés** cherchés dans la première proposition, dans l'ordre suivant (le premier
   trouvé l'emporte) :

| Ordre | Mots-clés (extraits) | Label |
|:---:|---|---|
| 1 | satire, parodie / parody | *(aucun)* |
| 2 | unproven, unsupported, unverified, no evidence, non prouvé, invérifiable | `non_verifiable` |
| 3 | misleading, trompeur, missing context, manque de contexte, out of context, distort, exaggerat-, partly, en partie, half, mixture, « plus compliqué » | `trompeur` |
| 4 | false, faux / fausse, fake, incorrect, erroné, inexact, wrong, altered, manipulé, doctored, retouché, montage, made with AI, AI-generated, deepfake, scam, hoax, canular, misattributed | `faux` |
| 5 | true, vrai, accurate, correct, exact | `vrai` |

L'**ordre** lève les ambiguïtés : « En partie vrai » contient « vrai » mais relève de `trompeur`
(règle 3 avant la règle 5) ; « Incorrect » contient « correct » mais relève de `faux` (règle 4,
mots entiers pour la règle 5).

### Correspondances exactes

| Notation (simplifiée) | Label | Échelle d'origine |
|---|---|---|
| true, vrai, accurate, correct, exact | `vrai` | générique |
| mostly true, plutôt vrai | `vrai` | PolitiFact *Mostly True* ; équivalent français |
| half true, en partie vrai, partly true, partly false, en partie faux, mixture | `trompeur` | PolitiFact *Half True* ; Snopes *Mixture* |
| mostly false, plutôt faux | `faux` | PolitiFact *Mostly False* ; équivalent français |
| false, faux, fake, pants on fire | `faux` | PolitiFact *False*, *Pants on Fire* ; Snopes *Fake* |
| correct attribution | `vrai` | Snopes (citation correctement attribuée) |
| incorrect attribution, misattributed | `faux` | Snopes (citation mal attribuée) |
| satire, labeled satire, originated as satire, parody post, parodie, legend, outdated | *(aucun)* | Snopes (hors vrai / faux) |

## 3. Choix et justifications

- **« Plutôt vrai » → `vrai`, « Plutôt faux » → `faux`** : le verdict penche nettement d'un côté ;
  seule la notation **médiane** (*Half True*, *Mixture*, « En partie vrai ») va en `trompeur`.
- **Médias truqués → `faux`** (« Altered video », « Vidéo manipulée », « Made With AI ») : la
  publication qui les diffuse présente comme authentique un contenu qui ne l'est pas. Ce sont
  aussi les exemples les plus utiles au volet **vision** du détecteur.
- **`trompeur` → 1 dans la cible binaire** : un contenu sorti de son contexte reste de la
  désinformation pour CheckIt.AI ; la catégorie à quatre valeurs est conservée pour un modèle
  plus fin.
- **Satire et parodie → pas de label** : elles ne relèvent pas du vrai / faux (*opinion ≠
  désinformation*, point de vigilance de l'énoncé) ; la publication est gardée, sans cible.
- **Notation non reconnue → pas de label** plutôt qu'une catégorie par défaut : une erreur
  d'étiquetage coûte plus cher à l'entraînement qu'un exemple en moins. Chaque lot affiche
  le nombre de publications sans label (rapport de qualité, `labels.aucun`).

## 4. Couverture sur les données collectées (lots du 07/10/2026)

124 vérifications (premier avis de chaque allégation), **118 classées (95 %)** :

| Label | Vérifications | Notations rencontrées |
|---|:---:|---|
| `faux` | 83 | Faux (37), False (24), Plutôt faux (6), Altered video (3), « False. … » (8 phrases), faux, Incorrect, Vidéo manipulée, Fake, « This is false. … » |
| `trompeur` | 21 | Trompeur (10), Misleading / misleading (4), En partie vrai (2), MISSING CONTEXT, Mixture, Distorts the facts, « Misleading. … », « … are misleading: … » |
| `vrai` | 11 | True (5), Vrai (3), Plutôt vrai (2), Accurate |
| `non_verifiable` | 3 | Unsupported (2), Unproven |
| *(aucun)* | 6 | Originated as Satire, Parody Post (satire) ; Church Unhurt, Confused IDs, Certainty Tier High Certainty, une phrase sans verdict explicite (ambigus) |

Les classes sont **très déséquilibrées** (≈ 70 % `faux`, 9 % `vrai`) : les fact-checkers
vérifient surtout des rumeurs. La classe `vrai` devra être complétée (proxy, autres sources) ou
traitée à l'entraînement (pondération, rééchantillonnage).

## 5. Sources des échelles de notation

- Format **ClaimReview** (champ `reviewRating` / `textualRating`) : <https://schema.org/ClaimReview>
- Google, données structurées *Fact Check* : <https://developers.google.com/search/docs/appearance/structured-data/factcheck>
- PolitiFact, échelle *Truth-O-Meter* (*True*, *Mostly True*, *Half True*, *Mostly False*,
  *False*, *Pants on Fire*) : <https://www.politifact.com/article/2018/feb/12/principles-truth-o-meter-politifacts-methodology-i/>
- Snopes, notations (*Mixture*, *Unproven*, *Correct Attribution*, *Misattributed*, *Labeled
  Satire*, *Originated as Satire*…) : <https://www.snopes.com/fact-check-ratings/>
- Fact-checkers francophones (AFP Factuel, TF1 Info, franceinfo, 20 Minutes) : notations relevées
  directement dans les réponses de l'API (« Faux », « Trompeur », « Plutôt faux », « En partie
  vrai », « Manque de contexte », « C'est plus compliqué », « Vidéo manipulée »).
