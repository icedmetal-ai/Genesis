"""Checks on rendered posts.

Errors block approval and publishing. Flags are shown to the human reviewer,
who decides; they cover words that are sometimes legitimate (a methodology
post may say we *don't* claim consciousness).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

MAX_WEIGHTED = 280
URL_WEIGHT = 23
URL = re.compile(r"https?://\S+")

# Never acceptable in a post.
ERROR_PATTERNS = {
    "hashtag": re.compile(r"(?<!\w)#\w"),
    "mention": re.compile(r"(?<![\w/])@\w"),
    "inhabitant name": re.compile(r"\bchase\b", re.IGNORECASE),
    "hype": re.compile(r"\b(breakthrough|groundbreaking|revolutionary|mind-?blowing|AGI)\b", re.IGNORECASE),
}

# Flagged for the reviewer.
FLAG_PATTERNS = {
    "mind language": re.compile(
        r"\b(conscious\w*|sentien\w*|alive|feel\w*|emotion\w*|aware\w*|mind|soul|"
        r"wants?|wanted|believes?|thinks?|understands?|desires?)\b",
        re.IGNORECASE,
    ),
    "result language": re.compile(r"\b(proves?|proof|demonstrates?|discovered|shows that)\b", re.IGNORECASE),
}


def _char_weight(ch: str) -> int:
    """X's v3 weighting: most Latin, punctuation and symbols count 1, others 2."""
    cp = ord(ch)
    if cp <= 0x10FF or 0x2000 <= cp <= 0x200D or 0x2010 <= cp <= 0x201F or 0x2032 <= cp <= 0x2037:
        return 1
    return 2


def weighted_length(text: str) -> int:
    """Approximate X's character count: URLs count as 23, wide characters as 2."""
    text = unicodedata.normalize("NFC", text)
    total = 0
    pos = 0
    for m in URL.finditer(text):
        total += sum(_char_weight(c) for c in text[pos:m.start()]) + URL_WEIGHT
        pos = m.end()
    total += sum(_char_weight(c) for c in text[pos:])
    return total


def _has_emoji(text: str) -> bool:
    return any(ord(c) >= 0x1F000 or unicodedata.category(c) == "So" for c in text)


@dataclass
class LintResult:
    errors: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def lint_bodies(bodies: list[str], max_posts: int) -> LintResult:
    """Checks on what the drafting model wrote, before label and link are added."""
    r = LintResult()
    if not bodies:
        r.errors.append("no posts")
    if len(bodies) > max_posts:
        r.errors.append(f"thread has {len(bodies)} posts; max is {max_posts}")
    for i, body in enumerate(bodies, 1):
        if not body.strip():
            r.errors.append(f"post {i}: empty")
        if URL.search(body):
            r.errors.append(f"post {i}: contains a URL (links are added by the system)")
    return r


def lint_rendered(texts: list[str], has_link: bool) -> LintResult:
    """Checks on the final texts that would be posted."""
    r = LintResult()
    if not has_link:
        r.errors.append("no link: set repo_url in posts/config.json")
    for i, text in enumerate(texts, 1):
        n = weighted_length(text)
        if n > MAX_WEIGHTED:
            r.errors.append(f"post {i}: {n} characters as X counts them; max is {MAX_WEIGHTED}")
        if _has_emoji(text):
            r.errors.append(f"post {i}: contains emoji or pictographs")
        for name, pat in ERROR_PATTERNS.items():
            if pat.search(URL.sub("", text)):
                r.errors.append(f"post {i}: {name}")
        for name, pat in FLAG_PATTERNS.items():
            hits = sorted({m.group(0).lower() for m in pat.finditer(text)})
            if hits:
                r.flags.append(f"post {i}: {name} ({', '.join(hits)})")
    return r
