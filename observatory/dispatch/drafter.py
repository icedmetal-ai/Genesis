"""Draft posts for an event with the Claude API.

The model gets the public style guide, the event's source text and recent
posts, and returns structured JSON. It writes post bodies only; the label and
the link are added by the system, so the model can't invent links.
"""

from __future__ import annotations

import json
from typing import Any

import anthropic
from pydantic import BaseModel, ValidationError

from . import credentials
from .config import Config
from .queue import Draft, Label, all_drafts, new_draft_id, now_iso, render
from .sources import Event

LABELS = list(Label.__args__)  # type: ignore[attr-defined]

DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "skip": {
            "type": "boolean",
            "description": "True if this event isn't worth a post or the source doesn't support one.",
        },
        "skip_reason": {"type": "string", "description": "Why it was skipped; empty string otherwise."},
        "label": {"type": "string", "enum": LABELS},
        "posts": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Post bodies in thread order. Empty if skip is true.",
        },
    },
    "required": ["skip", "skip_reason", "label", "posts"],
    "additionalProperties": False,
}


class DraftContent(BaseModel):
    skip: bool
    skip_reason: str
    label: Label
    posts: list[str]


class DraftError(RuntimeError):
    pass


INSTRUCTIONS = """\
You draft posts for the public X account of Project Genesis, following the style guide below exactly.

Write post bodies only. The system adds "[label] " in front of the first post and a link on its own line \
after the last post. So keep every body under 230 characters, and never include URLs, hashtags, mentions \
or emoji. Use a single post unless the reasoning genuinely needs a thread (at most {max_posts} posts).

Work only from the source material you are given. If it doesn't support a useful post, set skip to true \
and say why.

<style_guide>
{style}
</style_guide>
"""


def _recent_posts(cfg: Config, limit: int = 5) -> list[str]:
    done = [d for d in all_drafts(cfg) if d.status in ("approved", "published", "partial")]
    done.sort(key=lambda d: d.created_at)
    return ["\n".join(render(d, cfg)) for d in done[-limit:]]


def _project_summary(cfg: Config) -> str:
    readme = cfg.root / "README.md"
    return readme.read_text() if readme.exists() else ""


def build_request(event: Event, cfg: Config) -> dict[str, Any]:
    system = INSTRUCTIONS.format(style=cfg.style_path.read_text(), max_posts=cfg.max_thread_posts)
    recent = _recent_posts(cfg)
    recent_block = "\n\n---\n\n".join(recent) if recent else "(none yet: this may be among the first posts)"
    user = (
        f"<project_summary>\n{_project_summary(cfg)}\n</project_summary>\n\n"
        f"<recent_posts>\n{recent_block}\n</recent_posts>\n\n"
        f"<event kind=\"{event.kind}\" id=\"{event.id}\">\n"
        f"<title>{event.title}</title>\n<source>\n{event.body}\n</source>\n</event>\n\n"
        "Draft the post for this event."
    )
    return {
        "model": cfg.model,
        "max_tokens": 16000,
        "system": system,
        "messages": [{"role": "user", "content": user}],
        "output_config": {"effort": cfg.effort, "format": {"type": "json_schema", "schema": DRAFT_SCHEMA}},
        # If the drafting model declines, the API retries on a fallback model inside the same call.
        "betas": ["server-side-fallback-2026-07-01"],
        "fallbacks": "default",
    }


def make_client() -> anthropic.Anthropic:
    key = credentials.anthropic_api_key()
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def draft_event(event: Event, cfg: Config, client: Any | None = None) -> Draft:
    client = client or make_client()
    try:
        response = client.beta.messages.create(**build_request(event, cfg))
    except anthropic.AuthenticationError as e:
        raise DraftError(
            "Anthropic authentication failed. Set a key with "
            "`uv run genesis-dispatch credentials set anthropic` or ANTHROPIC_API_KEY."
        ) from e
    except anthropic.RateLimitError as e:
        raise DraftError("Rate limited by the Anthropic API; try again later.") from e
    except anthropic.APIStatusError as e:
        raise DraftError(f"Anthropic API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise DraftError("Could not reach the Anthropic API.") from e

    if response.stop_reason == "refusal":
        category = getattr(response.stop_details, "category", None) if response.stop_details else None
        raise DraftError(f"Drafting declined for {event.id} (category: {category}).")
    if response.stop_reason == "max_tokens":
        raise DraftError(f"Draft for {event.id} hit max_tokens.")

    text = next((b.text for b in response.content if b.type == "text"), None)
    if text is None:
        raise DraftError(f"No text in drafting response for {event.id}.")
    try:
        content = DraftContent.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError) as e:
        raise DraftError(f"Unparseable draft for {event.id}: {e}") from e

    return Draft(
        id=new_draft_id(cfg, event.id),
        event_id=event.id,
        kind=event.kind,
        covers=event.covers,
        label=content.label,
        posts=[] if content.skip else [p.strip() for p in content.posts],
        source_path=event.source_path,
        source_sha=event.source_sha,
        status="skipped" if content.skip else "draft",
        skip_reason=content.skip_reason or None,
        created_at=now_iso(),
        model=getattr(response, "model", cfg.model),
        request_id=getattr(response, "_request_id", None),
    )
