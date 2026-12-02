"""Secrets live in the macOS Keychain (via keyring), never in the repo.

The operator enters them with `genesis-dispatch credentials set ...`, which
prompts without echoing. Nothing in this module prints secret values.
"""

from __future__ import annotations

import getpass
import os

import keyring

SERVICE = "genesis-dispatch"

X_KEYS = ("x_api_key", "x_api_secret", "x_access_token", "x_access_token_secret")
ANTHROPIC_KEY = "anthropic_api_key"


def get(name: str) -> str | None:
    return keyring.get_password(SERVICE, name)


def prompt_and_store(names: tuple[str, ...]) -> None:
    for name in names:
        value = getpass.getpass(f"{name}: ").strip()
        if not value:
            raise SystemExit(f"{name} is empty; nothing stored.")
        keyring.set_password(SERVICE, name, value)


def status() -> dict[str, bool]:
    names = (*X_KEYS, ANTHROPIC_KEY)
    return {n: get(n) is not None for n in names}


def anthropic_api_key() -> str | None:
    """Environment first (so `ant auth` / ANTHROPIC_API_KEY setups work), then Keychain."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return None  # let the SDK read it from the environment
    return get(ANTHROPIC_KEY)


def x_credentials() -> dict[str, str]:
    values = {n: get(n) for n in X_KEYS}
    missing = [n for n, v in values.items() if not v]
    if missing:
        raise SystemExit(
            "Missing X credentials in Keychain: " + ", ".join(missing)
            + "\nRun: uv run genesis-dispatch credentials set x"
        )
    return values  # type: ignore[return-value]
