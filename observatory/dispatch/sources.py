"""Find post-worthy events in the repository.

An event is something that happened in the project's public record: a new
decision, new bias-register entries, a milestone tag, or an operator note.
Events are derived from committed files only, so every post can link to the
exact commit it describes.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

DECISION_HEADING = re.compile(r"^## (D\d+) — (.+)$", re.MULTILINE)
BIAS_ROW = re.compile(r"^\| (B\d+) \|", re.MULTILINE)
MILESTONE_TAG = re.compile(r"^m\d+", re.IGNORECASE)


@dataclass
class Event:
    id: str
    kind: str  # decision | bias | milestone | note
    title: str
    body: str
    covers: list[str] = field(default_factory=list)
    source_path: str | None = None  # repo-relative path the link points at
    source_sha: str | None = None  # commit the link points at


def _git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def committed_text(root: Path, rel_path: str) -> str | None:
    """File contents at HEAD, so uncommitted edits never become posts."""
    try:
        return _git(root, "show", f"HEAD:{rel_path}")
    except subprocess.CalledProcessError:
        return None


def last_commit_for(root: Path, rel_path: str) -> str | None:
    sha = _git(root, "log", "-1", "--format=%H", "--", rel_path)
    return sha or None


def parse_decisions(text: str) -> list[tuple[str, str, str]]:
    """Return (id, title, section text) for each decision entry."""
    matches = list(DECISION_HEADING.finditer(text))
    sections = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.start():end]
        # Stop at the open-decisions list or a horizontal rule.
        body = re.split(r"\n---\n|\n## Open decisions", body)[0].strip()
        sections.append((m.group(1), m.group(2).strip(), body))
    return sections


def parse_bias_rows(text: str) -> list[tuple[str, str]]:
    """Return (id, full table row) for each bias-register entry."""
    rows = []
    for line in text.splitlines():
        m = BIAS_ROW.match(line)
        if m:
            rows.append((m.group(1), line.strip()))
    return rows


def scan_events(root: Path, seen: set[str]) -> list[Event]:
    """Events whose ids or covered items haven't been drafted yet."""
    events: list[Event] = []

    decisions_path = "research/decisions.md"
    text = committed_text(root, decisions_path)
    if text:
        sha = last_commit_for(root, decisions_path)
        for did, title, body in parse_decisions(text):
            if did in seen:
                continue
            events.append(Event(
                id=f"decision:{did}", kind="decision", title=f"{did} — {title}",
                body=body, covers=[did], source_path=decisions_path, source_sha=sha,
            ))

    bias_path = "research/bias-register.md"
    text = committed_text(root, bias_path)
    if text:
        new = [(bid, row) for bid, row in parse_bias_rows(text) if bid not in seen]
        if new:
            ids = [bid for bid, _ in new]
            span = ids[0] if len(ids) == 1 else f"{ids[0]}..{ids[-1]}"
            events.append(Event(
                id=f"bias:{span}", kind="bias", title=f"Bias register entries {', '.join(ids)}",
                body="\n".join(row for _, row in new), covers=ids,
                source_path=bias_path, source_sha=last_commit_for(root, bias_path),
            ))

    tags = _git(root, "tag", "--list").splitlines()
    for tag in tags:
        if not MILESTONE_TAG.match(tag) or f"tag:{tag}" in seen:
            continue
        message = _git(root, "tag", "-l", "--format=%(contents)", tag)
        sha = _git(root, "rev-list", "-n", "1", tag)
        events.append(Event(
            id=f"milestone:{tag}", kind="milestone", title=f"Milestone {tag}",
            body=message or f"Tagged {tag}.", covers=[f"tag:{tag}"], source_sha=sha,
        ))

    return events


class SourceError(ValueError):
    pass


def note_event(root: Path, note_id: str, text: str, path: str | None = None) -> Event:
    """An operator-written note, linked at the current HEAD commit.

    With `path`, the link points at that committed file or directory (a build
    post links to the code it describes). Without it, a note has no source
    document of its own, so it links to the README, the project's front page.
    """
    sha = _git(root, "rev-parse", "HEAD")
    source_path = "README.md"
    if path:
        rel = path.strip("/")
        try:
            kind = _git(root, "cat-file", "-t", f"{sha}:{rel}")
        except subprocess.CalledProcessError:
            raise SourceError(f"{rel!r} is not committed at HEAD; commit it before drafting.") from None
        source_path = f"{rel}/" if kind == "tree" else rel
    return Event(
        id=f"note:{note_id}", kind="note", title="Operator note", body=text,
        covers=[f"note:{note_id}"], source_path=source_path, source_sha=sha,
    )
