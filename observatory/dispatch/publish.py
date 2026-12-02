"""Approval and publishing. Nothing here runs without an explicit operator command."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .config import Config
from .lint import LintResult, lint_bodies, lint_rendered
from .queue import Draft, PublishedPost, content_hash, link_for, now_iso, render, save
from .xclient import Poster


class PublishError(RuntimeError):
    pass


def check(draft: Draft, cfg: Config) -> LintResult:
    result = lint_bodies(draft.posts, cfg.max_thread_posts)
    rendered = lint_rendered(render(draft, cfg), has_link=link_for(draft, cfg) is not None)
    result.errors += rendered.errors
    result.flags += rendered.flags
    return result


def approve(draft: Draft, cfg: Config) -> Draft:
    if draft.status not in ("draft", "approved"):
        raise PublishError(f"{draft.id} is {draft.status}; only drafts can be approved.")
    result = check(draft, cfg)
    if not result.ok:
        raise PublishError("Cannot approve:\n  " + "\n  ".join(result.errors))
    draft.status = "approved"
    draft.approved_at = now_iso()
    draft.approved_hash = content_hash(render(draft, cfg))
    save(draft, cfg)
    return draft


def reject(draft: Draft, cfg: Config) -> Draft:
    if draft.status in ("partial", "published"):
        raise PublishError(f"{draft.id} is already {draft.status}.")
    draft.status = "rejected"
    draft.approved_at = draft.approved_hash = None
    save(draft, cfg)
    return draft


def commit_is_pushed(root: Path, sha: str) -> bool:
    out = subprocess.run(
        ["git", "branch", "-r", "--contains", sha], cwd=root, capture_output=True, text=True
    )
    return out.returncode == 0 and bool(out.stdout.strip())


def preflight(draft: Draft, cfg: Config) -> list[str]:
    """Everything that must hold before a post goes out."""
    if draft.status not in ("approved", "partial"):
        raise PublishError(f"{draft.id} is {draft.status}; approve it first.")
    texts = render(draft, cfg)
    if content_hash(texts) != draft.approved_hash:
        raise PublishError(f"{draft.id} changed after approval; review and approve it again.")
    result = check(draft, cfg)
    if not result.ok:
        raise PublishError("Lint errors:\n  " + "\n  ".join(result.errors))
    if not cfg.x_handle:
        raise PublishError("Set x_handle in posts/config.json.")
    if draft.source_sha and not commit_is_pushed(cfg.root, draft.source_sha):
        raise PublishError(f"Commit {draft.source_sha[:10]} isn't on the remote yet; push before posting.")
    return texts


def publish(draft: Draft, cfg: Config, poster: Poster) -> Draft:
    """Post every remaining item in the thread. Progress is saved after each post,
    so a failure mid-thread can be resumed without double-posting."""
    texts = preflight(draft, cfg)
    done = {p.index for p in draft.published}
    reply_to = draft.published[-1].tweet_id if draft.published else None
    for i, text in enumerate(texts):
        if i in done:
            continue
        tweet_id = poster.create_post(text, reply_to=reply_to)
        draft.published.append(PublishedPost(
            index=i, tweet_id=tweet_id,
            url=f"https://x.com/{cfg.x_handle}/status/{tweet_id}",
            posted_at=now_iso(),
        ))
        draft.status = "partial"
        save(draft, cfg)
        reply_to = tweet_id
    draft.status = "published"
    save(draft, cfg)
    archive(draft, texts, cfg)
    return draft


def archive(draft: Draft, texts: list[str], cfg: Config) -> Path:
    """A plain-text copy of what was posted, kept in the repo independent of X."""
    cfg.published_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# {draft.id}",
        "",
        f"- Event: `{draft.event_id}`",
        f"- Label: `{draft.label}`",
        f"- Source commit: `{draft.source_sha}`",
        f"- Approved: {draft.approved_at}",
        f"- Drafted by: {draft.model}",
        "",
    ]
    for p, text in zip(draft.published, texts):
        lines += [f"## Post {p.index + 1}", "", f"Posted {p.posted_at}: {p.url}", "", "```text", text, "```", ""]
    path = cfg.published_dir / f"{draft.id}.md"
    path.write_text("\n".join(lines))
    return path
