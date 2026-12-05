"""Minimal X API v2 client: create a post, optionally as a reply.

Uses OAuth 2.0 user context. On creation it refreshes the access token,
stores the rotated refresh token, and refuses to continue unless the
authorized account is the one named in posts/config.json.
"""

from __future__ import annotations

from typing import Any, Protocol

import requests

from . import credentials, xoauth
from .config import Config

CREATE_POST_URL = "https://api.x.com/2/tweets"


class XError(RuntimeError):
    pass


class Poster(Protocol):
    def create_post(self, text: str, reply_to: str | None = None) -> str: ...


class XClient:
    def __init__(self, cfg: Config, session: Any | None = None):
        self._session = session or requests.Session()
        client_id, client_secret = credentials.x_client()
        try:
            tokens = xoauth.refresh(client_id, client_secret, credentials.x_refresh_token(), self._session)
        except xoauth.AuthError as e:
            raise XError(f"{e}\nIf the authorization has lapsed, run: uv run genesis-dispatch credentials authorize x") from e
        if tokens.refresh_token:  # X rotates refresh tokens: the old one is now spent
            credentials.store(credentials.X_REFRESH_TOKEN, tokens.refresh_token)
        self._access_token = tokens.access_token
        try:
            who = xoauth.username(self._access_token, self._session)
        except xoauth.AuthError as e:
            raise XError(str(e)) from e
        if not cfg.x_handle or who.lower() != cfg.x_handle.lower():
            raise XError(f"Authorized as @{who}, but posts/config.json says @{cfg.x_handle}. Refusing to post.")

    def create_post(self, text: str, reply_to: str | None = None) -> str:
        payload: dict[str, Any] = {"text": text}
        if reply_to:
            payload["reply"] = {"in_reply_to_tweet_id": reply_to}
        resp = self._session.post(
            CREATE_POST_URL, json=payload, timeout=30,
            headers={"Authorization": f"Bearer {self._access_token}"},
        )
        if resp.status_code not in (200, 201):
            raise XError(f"X API returned {resp.status_code}: {resp.text[:500]}")
        try:
            return str(resp.json()["data"]["id"])
        except (ValueError, KeyError, TypeError) as e:
            raise XError(f"Unexpected X API response: {resp.text[:500]}") from e
