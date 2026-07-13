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
    exponential-backoff retry on HTTP 429/5xx (Day 4 task 6)."""

    def __init__(self) -> None:
        settings = get_settings()
        if not (settings.tenant_id and settings.client_id and settings.client_secret):
            raise RuntimeError(
                "AZURE_TENANT_ID / AZURE_CLIENT_ID / AZURE_CLIENT_SECRET must be set in .env"
            )
        self._credential = ClientSecretCredential(
            tenant_id=settings.tenant_id,
            client_id=settings.client_id,
            client_secret=settings.client_secret,
        )

    def _token(self) -> str:
        return self._credential.get_token(GRAPH_SCOPE).token

    @retry(
        retry=retry_if_result(lambda r: r.status_code == 429 or r.status_code >= 500),
        wait=wait_exponential(multiplier=1, min=1, max=30),
        stop=stop_after_attempt(5),
    )
    def _request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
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
