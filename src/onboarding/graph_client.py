"""Microsoft Graph API authentication + resilient HTTP client (Day 4, tasks 1-2, 6).

Requires AZURE_TENANT_ID / AZURE_CLIENT_ID / AZURE_CLIENT_SECRET in .env
(see .env.example). Not runnable until those are supplied against a live tenant.
"""

from __future__ import annotations

from typing import Any

import requests
from azure.identity import ClientSecretCredential
from tenacity import retry, retry_if_result, stop_after_attempt, wait_exponential

from .config import get_settings

GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
GRAPH_SCOPE = "https://graph.microsoft.com/.default"


class GraphClient:
    """Thin wrapper around the Graph REST API with credential caching and
    exponential-backoff retry on HTTP 429/5xx (Day 4 task 6).

    Callers (provisioning.py, iam/*.py, governance/licensing.py, etc.) work
    entirely in terms of `get`/`post`/`patch`/`put` against a relative Graph
    path (e.g. "/users") — this class owns the base URL, auth header, and
    retry behaviour so calling code never has to think about tokens.
    """

    def __init__(self) -> None:
        settings = get_settings()
        if not (settings.tenant_id and settings.client_id and settings.client_secret):
            raise RuntimeError(
                "AZURE_TENANT_ID / AZURE_CLIENT_ID / AZURE_CLIENT_SECRET must be set in .env"
            )
        # ClientSecretCredential implements the OAuth2 client-credentials flow
        # (app-only auth, no signed-in user) and caches the token internally
        # until it's close to expiry, so _token() below is cheap to call per request.
        self._credential = ClientSecretCredential(
            tenant_id=settings.tenant_id,
            client_id=settings.client_id,
            client_secret=settings.client_secret,
        )

    def _token(self) -> str:
        return self._credential.get_token(GRAPH_SCOPE).token

    @retry(
        # Only retry transient failures — throttling (429) and server-side
        # errors (5xx). Anything else (400/403/404) is a real problem with
        # the request itself and retrying it would just waste calls.
        retry=retry_if_result(lambda r: r.status_code == 429 or r.status_code >= 500),
        wait=wait_exponential(multiplier=1, min=1, max=30),
        stop=stop_after_attempt(5),
    )
    def _request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        """Every public method funnels through here so auth + retry apply
        uniformly. Fetches a fresh bearer token on every call (cheap, since
        the credential caches it) rather than caching one locally."""
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self._token()}"
        headers.setdefault("Content-Type", "application/json")
        return requests.request(method, f"{GRAPH_BASE_URL}{path}", headers=headers, **kwargs)

    def get(self, path: str, **kwargs: Any) -> requests.Response:
        return self._request("GET", path, **kwargs)

    def post(self, path: str, json: dict | None = None, **kwargs: Any) -> requests.Response:
        return self._request("POST", path, json=json, **kwargs)

    def patch(self, path: str, json: dict | None = None, **kwargs: Any) -> requests.Response:
        return self._request("PATCH", path, json=json, **kwargs)

    def put(self, path: str, json: dict | None = None, **kwargs: Any) -> requests.Response:
        # Some Graph $ref endpoints (e.g. /users/{id}/manager/$ref) only
        # accept PUT, not PATCH — see provisioning.assign_manager.
        return self._request("PUT", path, json=json, **kwargs)
