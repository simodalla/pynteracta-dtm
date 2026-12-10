# SPDX-License-Identifier: Apache-2.0
"""Valori e simulazioni di Google per i test dell'autenticazione (spec 03).

I segreti hanno valori riconoscibili (``…-SECRET-…``): i test di RNF-001 li cercano nelle uscite.
Tutti i valori sono finti (RNF-003).
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import httpx

CLIENT_ID = "000000000000-example.apps.googleusercontent.com"
OTHER_CLIENT_ID = "111111111111-other.apps.googleusercontent.com"
CLIENT_SECRET = "CS-SECRET-0001"
REFRESH_TOKEN = "RT-SECRET-0001"
ACCESS_TOKEN = "AT-SECRET-0001"
AUTH_CODE = "CODE-SECRET-0001"
EMAIL = "user@example.com"
PROJECT = "example-project"
READ_DATASET = "example_read"
BIGQUERY_SCOPE = "https://www.googleapis.com/auth/bigquery"
GRANTED_SCOPE = f"openid https://www.googleapis.com/auth/userinfo.email {BIGQUERY_SCOPE}"
EXPIRES_IN = 3599

TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"


def token_response(
    *,
    access_token: str = ACCESS_TOKEN,
    refresh_token: str | None = REFRESH_TOKEN,
    scope: str | None = GRANTED_SCOPE,
    expires_in: int | None = EXPIRES_IN,
) -> httpx.Response:
    """Risposta ``200`` del token endpoint; ``None`` toglie il campo."""
    body: dict[str, object] = {"access_token": access_token, "token_type": "Bearer"}
    for key, value in (
        ("refresh_token", refresh_token),
        ("scope", scope),
        ("expires_in", expires_in),
    ):
        if value is not None:
            body[key] = value
    return httpx.Response(200, json=body)


def error_response(error: str, *, status: int = 400) -> httpx.Response:
    """Risposta d'errore OAuth (``invalid_grant``, ``invalid_client``…)."""
    return httpx.Response(status, json={"error": error, "error_description": "example"})


def userinfo_response(email: str | None = EMAIL) -> httpx.Response:
    body: dict[str, object] = {"sub": "123456789"}
    if email is not None:
        body["email"] = email
    return httpx.Response(200, json=body)


def write_client_file(path: Path, *, client_id: str = CLIENT_ID) -> Path:
    """Il JSON di un client "Desktop" come lo fa scaricare la console di Google."""
    data = {
        "installed": {
            "client_id": client_id,
            "client_secret": CLIENT_SECRET,
            "project_id": PROJECT,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": TOKEN_URL,
            "redirect_uris": ["http://localhost"],
        }
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def consent_params(url: str) -> dict[str, str]:
    """I parametri dell'indirizzo di consenso."""
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def pasted_redirect(
    redirect_uri: str, *, state: str | None, code: str | None = AUTH_CODE, error: str | None = None
) -> str:
    """L'indirizzo a cui Google rimanda il browser; ``None`` toglie il parametro."""
    query = {"state": state, "code": code, "error": error, "scope": "email"}
    present = {key: value for key, value in query.items() if value is not None}
    return f"{redirect_uri}/?{urllib.parse.urlencode(present)}"


class FakeBrowser:
    """Al posto di ``webbrowser.open``: segue il ritorno verso il loopback, come dopo il consenso.

    ``query`` sostituisce i parametri del ritorno (per esempio ``error=access_denied``);
    ``follow=False`` non fa nulla (tempo scaduto); ``opens`` è il valore restituito.
    """

    def __init__(
        self, *, opens: bool = True, follow: bool = True, query: dict[str, str] | None = None
    ) -> None:
        self.opens = opens
        self.follow = follow
        self.query = query
        self.urls: list[str] = []

    def __call__(self, url: str, *_: object, **__: object) -> bool:
        self.urls.append(url)
        if self.follow:
            self.start(url)
        return self.opens

    def start(self, url: str) -> None:
        params = consent_params(url)
        query = self.query or {"code": AUTH_CODE, "state": params["state"]}
        if "state" not in query:
            query = {**query, "state": params["state"]}
        target = f"{params['redirect_uri']}/?{urllib.parse.urlencode(query)}"
        threading.Thread(target=self._get, args=(target,), daemon=True).start()

    @staticmethod
    def _get(url: str) -> None:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(url, timeout=5) as response:
                response.read()
        except (urllib.error.URLError, OSError):
            pass
