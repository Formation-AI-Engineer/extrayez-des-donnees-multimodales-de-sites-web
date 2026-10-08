"""Dédoublonnage des publications : par URL canonique, puis par empreinte du contenu.

- **URL canonique** : une même page peut revenir sous plusieurs formes (``http`` / ``https``,
  ``www.``, paramètres de suivi ``utm_*``, ancre ``#…``, ``/`` final) ;
- **empreinte du contenu** (``empreinte_contenu``, cf. ``genere_colonnes``) : même texte et même
  image sous deux URL différentes (republication, agrégateur).

On garde la **première collecte** (``collected_at``, puis ``publication_id`` pour départager) :
le résultat ne dépend pas de l'ordre de lecture des fichiers.
"""

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import pandas as pd

from checkit.logging_utils import get_logger

logger = get_logger(__name__)

TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "xtor", "at_")


def url_canonique(url: str | None) -> str | None:
    """``http://www.Site.fr/a/?utm_source=x#top`` → ``https://site.fr/a``."""
    if not url:
        return None
    parts = urlparse(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith(TRACKING_PREFIXES)]
    path = parts.path.rstrip("/") or "/"
    return urlunparse(("https", host, path, "", urlencode(sorted(query)), ""))


def deduplique(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``(publications uniques, doublons écartés avec leur motif)``."""
    ordered = df.sort_values(["collected_at", "publication_id"], kind="stable")
    canon = ordered["url"].map(url_canonique)

    dup_url = canon.notna() & canon.duplicated()
    dup_contenu = ~dup_url & ordered["empreinte_contenu"].notna() \
        & ordered.loc[~dup_url, "empreinte_contenu"].duplicated().reindex(ordered.index,
                                                                          fill_value=False)

    rejets = pd.concat([ordered[dup_url].assign(motif="doublon (URL)"),
                        ordered[dup_contenu].assign(motif="doublon (contenu)")])
    uniques = ordered[~(dup_url | dup_contenu)].sort_index()
    logger.info("dédoublonnage : %d doublons d'URL, %d doublons de contenu",
                int(dup_url.sum()), int(dup_contenu.sum()))
    return uniques, rejets
