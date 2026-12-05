"""OAuth 2.0 (authorization code with PKCE) for the project's X account.

One-time: `genesis-dispatch credentials authorize x` opens the consent flow,
receives the code on a loopback address (or from a pasted URL), exchanges it
for tokens, confirms which account was authorized, and stores only the
refresh token in Keychain. Before posting, the refresh token is exchanged for
a short-lived access token; X rotates refresh tokens, so the new one is
stored immediately.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import requests

AUTHORIZE_URL = "https://x.com/i/oauth2/authorize"
TOKEN_URL = "https://api.x.com/2/oauth2/token"
REVOKE_URL = "https://api.x.com/2/oauth2/revoke"
ME_URL = "https://api.x.com/2/users/me"
SCOPES = ("tweet.read", "tweet.write", "users.read", "offline.access")
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


class AuthError(RuntimeError):
    pass


@dataclass(frozen=True)
class Tokens:
    access_token: str
    refresh_token: str | None


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)  # 86 characters, within the 43-128 allowed
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def authorize_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    return AUTHORIZE_URL + "?" + urlencode({
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": " ".join(SCOPES),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })


def parse_callback(url_or_path: str, expected_state: str) -> str:
    query = parse_qs(urlsplit(url_or_path.strip()).query)
    if "error" in query:
        raise AuthError(f"X returned an error: {query['error'][0]}")
    if query.get("state", [None])[0] != expected_state:
        raise AuthError("State mismatch: this response isn't from the request we started. Nothing stored.")
    code = query.get("code", [None])[0]
    if not code:
        raise AuthError("No authorization code in the callback URL.")
    return code


def is_loopback(redirect_uri: str) -> bool:
    return urlsplit(redirect_uri).hostname in LOOPBACK_HOSTS


class CallbackServer:
    """Waits for one browser redirect on a loopback address. Never listens beyond this machine."""

    def __init__(self, redirect_uri: str):
        parts = urlsplit(redirect_uri)
        if parts.hostname not in LOOPBACK_HOSTS:
            raise AuthError(f"Not a loopback address: {redirect_uri}")
        result: dict[str, str] = {}
        self._result = result
        expected_path = parts.path or "/"

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 (http.server naming)
                if urlsplit(self.path).path != expected_path:
                    self.send_response(404)
                    self.end_headers()
                    return
                result["path"] = self.path
                body = b"Genesis dispatch received the authorization. You can close this tab."
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: Any) -> None:
                pass

        host = "127.0.0.1" if parts.hostname == "localhost" else parts.hostname
        port = parts.port if parts.port is not None else 80
        self._server = HTTPServer((host, port), Handler)
        self._server.timeout = 0.5

    @property
    def port(self) -> int:
        return self._server.server_address[1]

    def wait(self, timeout: float = 300.0) -> str:
        deadline = time.monotonic() + timeout
        while "path" not in self._result:
            if time.monotonic() > deadline:
                raise AuthError("Timed out waiting for the browser redirect. Nothing stored.")
            self._server.handle_request()
        return self._result["path"]

    def close(self) -> None:
        self._server.server_close()

    def __enter__(self) -> CallbackServer:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def _client_auth(data: dict[str, str], client_id: str, client_secret: str | None):
    """Confidential clients use HTTP Basic auth; public clients send client_id in the body."""
    if client_secret:
        return data, (client_id, client_secret)
    return {**data, "client_id": client_id}, None


def _token_request(data: dict[str, str], client_id: str, client_secret: str | None, session: Any) -> Tokens:
    body, auth = _client_auth(data, client_id, client_secret)
    resp = session.post(TOKEN_URL, data=body, auth=auth, timeout=30)
    if resp.status_code != 200:
        raise AuthError(f"Token request failed ({resp.status_code}): {resp.text[:300]}")
    payload = resp.json()
    if "access_token" not in payload:
        raise AuthError("Token response had no access token.")
    return Tokens(payload["access_token"], payload.get("refresh_token"))


def exchange_code(client_id: str, client_secret: str | None, code: str, verifier: str,
                  redirect_uri: str, session: Any = requests) -> Tokens:
    return _token_request({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": verifier,
    }, client_id, client_secret, session)


def refresh(client_id: str, client_secret: str | None, refresh_token: str, session: Any = requests) -> Tokens:
    return _token_request({"grant_type": "refresh_token", "refresh_token": refresh_token},
                          client_id, client_secret, session)


def revoke(token: str, client_id: str, client_secret: str | None, session: Any = requests) -> None:
    """Best effort: used to discard tokens for the wrong account."""
    body, auth = _client_auth({"token": token}, client_id, client_secret)
    try:
        session.post(REVOKE_URL, data=body, auth=auth, timeout=30)
    except requests.RequestException:
        pass


def username(access_token: str, session: Any = requests) -> str:
    resp = session.get(ME_URL, headers={"Authorization": f"Bearer {access_token}"}, timeout=30)
    if resp.status_code != 200:
        raise AuthError(f"Couldn't confirm the authorized account ({resp.status_code}): {resp.text[:300]}")
    try:
        return resp.json()["data"]["username"]
    except (ValueError, KeyError, TypeError) as e:
        raise AuthError("Unexpected response confirming the authorized account.") from e
