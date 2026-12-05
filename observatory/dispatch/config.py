"""Paths and settings for the dispatch system."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

DEFAULT_REDIRECT_URI = "http://127.0.0.1:48217/callback"


def find_repo_root(start: Path | None = None) -> Path:
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=start or Path.cwd(),
        capture_output=True,
        text=True,
        check=True,
    )
    return Path(out.stdout.strip())


@dataclass(frozen=True)
class Config:
    root: Path
    repo_url: str | None
    x_handle: str | None
    x_redirect_uri: str
    model: str
    effort: str
    max_thread_posts: int

    @property
    def posts_dir(self) -> Path:
        return self.root / "posts"

    @property
    def drafts_dir(self) -> Path:
        return self.posts_dir / "drafts"

    @property
    def published_dir(self) -> Path:
        return self.posts_dir / "published"

    @property
    def style_path(self) -> Path:
        return self.posts_dir / "STYLE.md"


def load_config(root: Path | None = None) -> Config:
    root = root or find_repo_root()
    raw = json.loads((root / "posts" / "config.json").read_text())
    repo_url = raw.get("repo_url")
    return Config(
        root=root,
        repo_url=repo_url.rstrip("/") if repo_url else None,
        x_handle=raw.get("x_handle"),
        x_redirect_uri=raw.get("x_redirect_uri", DEFAULT_REDIRECT_URI),
        model=raw.get("model", "claude-opus-5-5"),
        effort=raw.get("effort", "medium"),
        max_thread_posts=int(raw.get("max_thread_posts", 4)),
    )
