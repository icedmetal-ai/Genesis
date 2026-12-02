"""genesis-dispatch: draft, review, approve and publish Project Genesis posts.

Drafting can run unattended. Approving and publishing always need a person at
the keyboard: both ask for confirmation on the terminal.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone

from . import credentials
from .config import load_config
from .drafter import DraftError, draft_event
from .lint import weighted_length
from .publish import PublishError, approve, check, preflight, publish, reject
from .queue import all_drafts, load, render, save, seen_items
from .sources import note_event, scan_events


def _confirm(prompt: str, expected: str) -> bool:
    if not sys.stdin.isatty():
        print("Refusing: confirmation needs an interactive terminal.", file=sys.stderr)
        return False
    return input(prompt).strip() == expected


def _print_draft(draft, cfg) -> None:
    print(f"{draft.id}  [{draft.status}]  event={draft.event_id}  label={draft.label}")
    if draft.status == "skipped":
        print(f"  skipped: {draft.skip_reason}")
        return
    for i, text in enumerate(render(draft, cfg), 1):
        print(f"\n--- post {i} ({weighted_length(text)}/280) ---\n{text}")
    result = check(draft, cfg)
    print()
    for e in result.errors:
        print(f"  ERROR  {e}")
    for f in result.flags:
        print(f"  FLAG   {f}")
    if result.ok and not result.flags:
        print("  checks passed")
    for p in draft.published:
        print(f"  posted {p.index + 1}: {p.url}")


def cmd_scan(args, cfg) -> int:
    events = scan_events(cfg.root, seen_items(cfg))
    if not events:
        print("No new events.")
    for e in events:
        print(f"{e.id:28} {e.title}")
    return 0


def cmd_draft(args, cfg) -> int:
    if args.all:
        events = scan_events(cfg.root, seen_items(cfg))
    else:
        if not args.event_ids:
            print("Give event ids (see `scan`) or --all.", file=sys.stderr)
            return 2
        pool = scan_events(cfg.root, set() if args.force else seen_items(cfg))
        by_id = {e.id: e for e in pool}
        missing = [i for i in args.event_ids if i not in by_id]
        if missing:
            print(f"Not pending: {', '.join(missing)} (use --force to redraft).", file=sys.stderr)
            return 2
        events = [by_id[i] for i in args.event_ids]
    failures = 0
    for event in events:
        try:
            draft = draft_event(event, cfg)
        except DraftError as e:
            print(f"FAILED {event.id}: {e}", file=sys.stderr)
            failures += 1
            continue
        save(draft, cfg)
        print(f"{draft.status:8} {draft.id}")
    return 1 if failures else 0


def cmd_note(args, cfg) -> int:
    note_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    event = note_event(cfg.root, note_id, args.text)
    try:
        draft = draft_event(event, cfg)
    except DraftError as e:
        print(f"FAILED: {e}", file=sys.stderr)
        return 1
    save(draft, cfg)
    print(f"{draft.status:8} {draft.id}")
    return 0


def cmd_list(args, cfg) -> int:
    for d in all_drafts(cfg):
        if args.status and d.status != args.status:
            continue
        print(f"{d.status:9} {d.id:40} {d.label or '':12} {d.event_id}")
    return 0


def cmd_show(args, cfg) -> int:
    _print_draft(load(args.draft_id, cfg), cfg)
    return 0


def cmd_approve(args, cfg) -> int:
    draft = load(args.draft_id, cfg)
    _print_draft(draft, cfg)
    if not _confirm("\nApprove exactly this text? [y/N] ", "y"):
        print("Not approved.")
        return 1
    approve(draft, cfg)
    print(f"Approved {draft.id}.")
    return 0


def cmd_reject(args, cfg) -> int:
    reject(load(args.draft_id, cfg), cfg)
    print(f"Rejected {args.draft_id}.")
    return 0


def cmd_publish(args, cfg) -> int:
    from .xclient import XClient  # imported here so other commands never touch X credentials

    draft = load(args.draft_id, cfg)
    texts = preflight(draft, cfg)
    print(f"About to post {len(texts)} post(s) to @{cfg.x_handle}:")
    _print_draft(draft, cfg)
    if not _confirm("\nType 'post' to publish: ", "post"):
        print("Not published.")
        return 1
    publish(draft, cfg, XClient())
    for p in draft.published:
        print(f"Posted: {p.url}")
    return 0


def cmd_credentials(args, cfg) -> int:
    if args.action == "status":
        for name, present in credentials.status().items():
            print(f"{name:24} {'set' if present else 'missing'}")
        return 0
    names = credentials.X_KEYS if args.which == "x" else (credentials.ANTHROPIC_KEY,)
    print(f"Paste each value; input is hidden. Stored in Keychain under '{credentials.SERVICE}'.")
    credentials.prompt_and_store(names)
    print("Stored.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="genesis-dispatch", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("scan", help="list events that haven't been drafted").set_defaults(fn=cmd_scan)

    d = sub.add_parser("draft", help="draft posts for events with the Claude API")
    d.add_argument("event_ids", nargs="*")
    d.add_argument("--all", action="store_true", help="draft every pending event")
    d.add_argument("--force", action="store_true", help="redraft events that already have drafts")
    d.set_defaults(fn=cmd_draft)

    n = sub.add_parser("note", help="draft a post from an operator note")
    n.add_argument("text")
    n.set_defaults(fn=cmd_note)

    ls = sub.add_parser("list", help="list drafts")
    ls.add_argument("--status")
    ls.set_defaults(fn=cmd_list)

    for name, fn, help_ in (
        ("show", cmd_show, "show a draft as it would be posted, with checks"),
        ("approve", cmd_approve, "approve a draft (asks for confirmation)"),
        ("reject", cmd_reject, "reject a draft"),
        ("publish", cmd_publish, "post an approved draft to X (asks for confirmation)"),
    ):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("draft_id")
        sp.set_defaults(fn=fn)

    c = sub.add_parser("credentials", help="store or check API credentials in Keychain")
    c.add_argument("action", choices=["set", "status"])
    c.add_argument("which", nargs="?", choices=["x", "anthropic"])
    c.set_defaults(fn=cmd_credentials)

    args = p.parse_args(argv)
    if args.command == "credentials" and args.action == "set" and not args.which:
        p.error("credentials set needs 'x' or 'anthropic'")
    cfg = load_config()
    try:
        return args.fn(args, cfg)
    except (PublishError, FileNotFoundError) as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
