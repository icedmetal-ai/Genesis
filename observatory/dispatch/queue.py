"""Drafts on disk: one JSON file per draft in posts/drafts/.

Drafts are plain JSON so they can be edited by hand before approval. Any edit
after approval changes the content hash and voids the approval.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .config import Config

Label = Literal[
    "decision", "method", "bias", "build", "registration",
    "exploratory", "confirmatory", "null", "correction",
]
Status = Literal["draft", "approved", "rejected", "skipped", "partial", "published"]


class PublishedPost(BaseModel):
    index: int
    tweet_id: str
    url: str | None
    posted_at: str


class Draft(BaseModel):
    id: str
    event_id: str
    kind: str
    covers: list[str]
    label: Label | None = None
    posts: list[str] = Field(default_factory=list)
    source_path: str | None = None
    source_sha: str | None = None
    status: Status = "draft"
    skip_reason: str | None = None
    created_at: str
    model: str | None = None
    request_id: str | None = None
    approved_at: str | None = None
    approved_hash: str | None = None
    published: list[PublishedPost] = Field(default_factory=list)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def link_for(draft: Draft, cfg: Config) -> str | None:
    if not cfg.repo_url or not draft.source_sha:
        return None
    if draft.source_path and draft.source_path.endswith("/"):
        return f"{cfg.repo_url}/tree/{draft.source_sha}/{draft.source_path.rstrip('/')}"
    if draft.source_path:
        return f"{cfg.repo_url}/blob/{draft.source_sha}/{draft.source_path}"
    return f"{cfg.repo_url}/tree/{draft.source_sha}"  # the repo as of that commit, not a diff


def render(draft: Draft, cfg: Config) -> list[str]:
    """Final post texts: label on the first post, link on the last."""
    texts = list(draft.posts)
    if not texts:
        return texts
    texts[0] = f"[{draft.label}] {texts[0]}"
    link = link_for(draft, cfg)
    if link:
        texts[-1] = f"{texts[-1]}\n\n{link}"
    return texts


def operator_draft(event, cfg: Config, label: Label, text: str) -> Draft:
    """A post written word for word by the operator, with no drafting model.
    It goes through the same label, link, checks and approval as any draft."""
    return Draft(
        id=new_draft_id(cfg, event.id), event_id=event.id, kind=event.kind, covers=event.covers,
        label=label, posts=[text.strip()], source_path=event.source_path,
        source_sha=event.source_sha, created_at=now_iso(), model="operator",
    )


def content_hash(texts: list[str]) -> str:
    return hashlib.sha256(json.dumps(texts, ensure_ascii=False).encode()).hexdigest()


def _slug(event_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", event_id).strip("-")


def new_draft_id(cfg: Config, event_id: str) -> str:
    base = f"{datetime.now(timezone.utc):%Y%m%d}-{_slug(event_id)}"
    candidate, n = base, 2
    while (cfg.drafts_dir / f"{candidate}.json").exists():
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def save(draft: Draft, cfg: Config) -> Path:
    cfg.drafts_dir.mkdir(parents=True, exist_ok=True)
    path = cfg.drafts_dir / f"{draft.id}.json"
    path.write_text(draft.model_dump_json(indent=2) + "\n")
    return path


def load(draft_id: str, cfg: Config) -> Draft:
    path = cfg.drafts_dir / f"{draft_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"No draft {draft_id!r} in {cfg.drafts_dir}")
    return Draft.model_validate_json(path.read_text())


def all_drafts(cfg: Config) -> list[Draft]:
    if not cfg.drafts_dir.exists():
        return []
    return [Draft.model_validate_json(p.read_text()) for p in sorted(cfg.drafts_dir.glob("*.json"))]


def seen_items(cfg: Config) -> set[str]:
    """Everything already drafted (in any status, including rejected), so
    automated runs never redraft it. Redrafting is an explicit operator action."""
    seen: set[str] = set()
    for d in all_drafts(cfg):
        seen.update(d.covers)
    return seen
