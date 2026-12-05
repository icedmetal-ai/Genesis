"""Secrets live in the macOS Keychain (via keyring), never in the repo.

The operator enters them with `genesis-dispatch credentials set ...`, which
prompts without echoing. Nothing in this module prints secret values.
"""

from __future__ import annotations

import getpass
import os

import keyring
from keyring.errors import PasswordDeleteError

SERVICE = "genesis-dispatch"

X_CLIENT_ID = "x_client_id"
X_CLIENT_SECRET = "x_client_secret"
X_REFRESH_TOKEN = "x_refresh_token"
ANTHROPIC_KEY = "anthropic_api_key"

# OAuth 1.0a names from before the switch to OAuth 2.0; removed when X credentials are set.
LEGACY_X_KEYS = ("x_api_key", "x_api_secret", "x_access_token", "x_access_token_secret")


def get(name: str) -> str | None:
    return keyring.get_password(SERVICE, name)


def store(name: str, value: str) -> None:
    keyring.set_password(SERVICE, name, value)


def delete(name: str) -> None:
    try:
        keyring.delete_password(SERVICE, name)
    except PasswordDeleteError:
        pass


def _ask(name: str, required: bool = True) -> str:
    value = getpass.getpass(f"{name}: ").strip()
    if required and not value:
        raise SystemExit(f"{name} is empty; nothing stored.")
    return value


def prompt_x_client() -> None:
    """Client ID, plus client secret for confidential apps (blank for public apps)."""
    client_id = _ask(X_CLIENT_ID)
    secret = _ask(f"{X_CLIENT_SECRET} (leave blank if the app has none)", required=False)
    store(X_CLIENT_ID, client_id)
    if secret:
        store(X_CLIENT_SECRET, secret)
    else:
        delete(X_CLIENT_SECRET)
    delete(X_REFRESH_TOKEN)  # a new app needs a new authorization
    for name in LEGACY_X_KEYS:
        delete(name)


def prompt_anthropic() -> None:
    store(ANTHROPIC_KEY, _ask(ANTHROPIC_KEY))


def status() -> dict[str, bool]:
    names = (X_CLIENT_ID, X_CLIENT_SECRET, X_REFRESH_TOKEN, ANTHROPIC_KEY)
    return {n: get(n) is not None for n in names}


def anthropic_api_key() -> str | None:
    """Environment first (so `ant auth` / ANTHROPIC_API_KEY setups work), then Keychain."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return None  # let the SDK read it from the environment
    return get(ANTHROPIC_KEY)


def x_client() -> tuple[str, str | None]:
    client_id = get(X_CLIENT_ID)
    if not client_id:
        raise SystemExit("Missing X client ID in Keychain.\nRun: uv run genesis-dispatch credentials set x")
    return client_id, get(X_CLIENT_SECRET)


def x_refresh_token() -> str:
    token = get(X_REFRESH_TOKEN)
    if not token:
        raise SystemExit("The X account isn't authorized yet.\nRun: uv run genesis-dispatch credentials authorize x")
    return token
