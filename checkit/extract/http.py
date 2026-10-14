"""Client HTTP partagé par les extracteurs : politesse, robots.txt et nouvelles tentatives.

Règles appliquées à **chaque** requête :

- User-Agent identifiable (contact du projet) et timeout ;
- délai minimal entre deux requêtes vers un même domaine : ``REQUEST_DELAY_SECONDS``, ou le
  ``Crawl-delay`` du ``robots.txt`` s'il est plus long ; au-delà de ``MAX_CRAWL_DELAY_SECONDS``
  (ex. 120 s), on **renonce** au site plutôt que de bloquer le lot ;
- respect du ``robots.txt`` du site, lu avec Protego (conforme RFC 9309, jokers compris), sauf
  pour les appels à une **API officielle avec clé** (``respect_robots=False``) : ``robots.txt``
  s'adresse aux robots d'indexation, l'usage d'une API relève de ses CGU (ex. newsdata.io
  interdit ``/api/`` aux robots tout en vendant l'accès à cette même API) ;
- nouvelles tentatives sur erreur réseau (sauf SSL : un défaut TLS ne se répare pas en quelques
  secondes), HTTP 429 et 5xx, avec une attente qui double à chaque
  essai, ou celle demandée par le serveur (en-tête ``Retry-After``).

Les clés d'API se passent dans ``headers`` et jamais dans l'URL : l'URL apparaît dans les logs et
les messages d'erreur.
"""

import time
from collections import Counter
from urllib.parse import urlparse

import requests
from protego import Protego
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    retry_if_not_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from checkit.config import Settings, get_settings
from checkit.logging_utils import get_logger

logger = get_logger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class RetryableHTTPError(Exception):
    """Réponse HTTP temporairement en échec (429 / 5xx) : la requête sera retentée."""

    def __init__(self, response: requests.Response):
        super().__init__(f"HTTP {response.status_code} sur {_safe_url(response.url)}")
        self.response = response


class RobotsDisallowedError(Exception):
    """Le robots.txt du site interdit cette URL à notre User-Agent."""


class CrawlDelayTooLongError(RobotsDisallowedError):
    """Le robots.txt impose un Crawl-delay supérieur à ``MAX_CRAWL_DELAY_SECONDS``."""


def _safe_url(url: str | None) -> str:
    """URL sans paramètres de requête, pour les logs (au cas où un paramètre serait sensible)."""
    return (url or "").split("?", 1)[0]


def _log_retry(state: RetryCallState) -> None:
    exc = state.outcome.exception() if state.outcome else None
    logger.warning("Tentative %d échouée (%s) — nouvel essai", state.attempt_number, exc)


class HttpClient:
    """Session HTTP polie, à instancier une fois par extraction."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.session = requests.Session()
        self.session.headers["User-Agent"] = self.settings.http_user_agent
        self._last_call: dict[str, float] = {}
        self._robots: dict[str, Protego | None] = {}
        self._crawl_delay: dict[str, float] = {}  # domaine → Crawl-delay du robots.txt
        self.request_count = 0
        self.requests_by_domain: Counter[str] = Counter()  # quotas d'API, coût (KPI étape 5)

    # --- robots.txt -------------------------------------------------------------------------
    def allowed_by_robots(self, url: str) -> bool:
        """True si le robots.txt autorise l'URL (ou s'il est absent / illisible)."""
        parts = urlparse(url)
        root = f"{parts.scheme}://{parts.netloc}"
        if root not in self._robots:
            try:
                response = self._send(f"{root}/robots.txt")
                self._robots[root] = Protego.parse(response.text) if response.ok else None
            except requests.RequestException:
                self._robots[root] = None
            parser = self._robots[root]
            delay = parser.crawl_delay(self.settings.http_user_agent) if parser else None
            if delay:
                self._crawl_delay[parts.netloc] = float(delay)
                logger.info("%s : Crawl-delay de %s s respecté", parts.netloc, delay)
        parser = self._robots[root]
        return parser is None or parser.can_fetch(url, self.settings.http_user_agent)

    # --- requêtes ---------------------------------------------------------------------------
    def get(self, url: str, respect_robots: bool = True, **kwargs) -> requests.Response:
        """GET avec politesse, robots.txt et nouvelles tentatives.

        Lève ``RobotsDisallowedError`` si le robots.txt interdit l'URL, ``RetryableHTTPError``
        si le serveur reste en échec après toutes les tentatives, ``requests.RequestException``
        en cas d'erreur réseau persistante. Les autres codes HTTP (400, 401, 404…) sont renvoyés
        tels quels : c'est à l'appelant de décider (``response.raise_for_status()``).

        ``respect_robots=False`` est réservé aux endpoints d'API authentifiés (cf. docstring du
        module) ; toute page ou image d'un site reste soumise au ``robots.txt``.
        """
        if respect_robots:
            if not self.allowed_by_robots(url):
                raise RobotsDisallowedError(f"robots.txt interdit {_safe_url(url)}")
            delay = self._crawl_delay.get(urlparse(url).netloc, 0.0)
            if delay > self.settings.max_crawl_delay_seconds:
                raise CrawlDelayTooLongError(f"Crawl-delay trop long ({delay:g} s)")

        @retry(
            retry=(retry_if_exception_type((RetryableHTTPError, requests.ConnectionError,
                                            requests.Timeout))
                   & retry_if_not_exception_type(requests.exceptions.SSLError)),
            stop=stop_after_attempt(self.settings.http_max_retries),
            wait=self._wait_time,
            before_sleep=_log_retry,
            reraise=True,
        )
        def _get_with_retries() -> requests.Response:
            response = self._send(url, **kwargs)
            if response.status_code in RETRYABLE_STATUS:
                raise RetryableHTTPError(response)
            return response

        return _get_with_retries()

    def _wait_time(self, state: RetryCallState) -> float:
        """Attente avant le prochain essai : ``Retry-After`` du serveur (max 60 s), sinon une
        attente qui double à chaque essai (``HTTP_BACKOFF_SECONDS`` × 1, 2, 4…, max 30 s)."""
        exc = state.outcome.exception() if state.outcome else None
        if isinstance(exc, RetryableHTTPError):
            retry_after = exc.response.headers.get("Retry-After", "")
            if retry_after.isdigit():
                return min(float(retry_after), 60.0)
        backoff = wait_exponential(multiplier=self.settings.http_backoff_seconds, max=30)
        return backoff(state)

    def delay_for(self, domain: str) -> float:
        """Délai minimal entre deux requêtes vers ``domain`` (secondes)."""
        return max(self.settings.request_delay_seconds, self._crawl_delay.get(domain, 0.0))

    def _send(self, url: str, **kwargs) -> requests.Response:
        """Une requête, après le délai de politesse propre au domaine."""
        domain = urlparse(url).netloc
        wait = self.delay_for(domain) - (time.monotonic() - self._last_call.get(domain, 0.0))
        if wait > 0:
            time.sleep(wait)
        try:
            self.request_count += 1
            self.requests_by_domain[domain] += 1
            return self.session.get(url, timeout=self.settings.http_timeout_seconds, **kwargs)
        finally:
            self._last_call[domain] = time.monotonic()
