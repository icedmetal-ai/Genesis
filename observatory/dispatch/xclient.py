"""Minimal X API v2 client: create a post, optionally as a reply.

Uses OAuth 1.0a user context with the project account's keys from Keychain.
"""

from __future__ import annotations

from typing import Any, Protocol

from requests_oauthlib import OAuth1Session

from . import credentials

CREATE_POST_URL = "https://api.x.com/2/tweets"


class XError(RuntimeError):
    pass


class Poster(Protocol):
    def create_post(self, text: str, reply_to: str | None = None) -> str: ...


class XClient:
    def __init__(self, session: Any | None = None):
        if session is None:
            c = credentials.x_credentials()
            session = OAuth1Session(
                client_key=c["x_api_key"],
                client_secret=c["x_api_secret"],
                resource_owner_key=c["x_access_token"],
                resource_owner_secret=c["x_access_token_secret"],
            )
        self._session = session

    def create_post(self, text: str, reply_to: str | None = None) -> str:
        payload: dict[str, Any] = {"text": text}
        if reply_to:
            payload["reply"] = {"in_reply_to_tweet_id": reply_to}
        resp = self._session.post(CREATE_POST_URL, json=payload, timeout=30)
        if resp.status_code not in (200, 201):
            raise XError(f"X API returned {resp.status_code}: {resp.text[:500]}")
        try:
            return str(resp.json()["data"]["id"])
        except (ValueError, KeyError, TypeError) as e:
            raise XError(f"Unexpected X API response: {resp.text[:500]}") from e
