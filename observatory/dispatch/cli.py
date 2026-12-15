"""genesis-dispatch: draft, review, approve and publish Project Genesis posts.

Drafting can run unattended. Approving and publishing always need a person at
the keyboard: both ask for confirmation on the terminal.
"""

from __future__ import annotations

import argparse
import secrets
import sys
from datetime import datetime, timezone

from . import credentials, xoauth
from .config import load_config
from .drafter import LABELS, DraftError, draft_event
from .lint import weighted_length
from .publish import PublishError, approve, check, preflight, publish, reject
from .queue import all_drafts, load, operator_draft, render, save, seen_items
from .sources import SourceError, note_event, scan_events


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
    try:
        event = note_event(cfg.root, note_id, args.text, path=args.path)
    except SourceError as e:
        print(e, file=sys.stderr)
        return 2
    if args.verbatim:
        draft = operator_draft(event, cfg, args.label, args.text)
        save(draft, cfg)
        print(f"{draft.status:8} {draft.id}")
        return 0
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
    from .xclient import XClient, XError  # imported here so other commands never touch X credentials

    draft = load(args.draft_id, cfg)
    if draft.status == "draft":
        # Approve and publish in one sitting: two separate confirmations, same as the two commands.
        _print_draft(draft, cfg)
        if not _confirm("\nApprove exactly this text? [y/N] ", "y"):
            print("Not approved, not published.")
            return 1
        approve(draft, cfg)
        print(f"Approved {draft.id}.")
        texts = preflight(draft, cfg)
        print(f"\nAbout to post {len(texts)} post(s) to @{cfg.x_handle}.")
    else:
        texts = preflight(draft, cfg)
        print(f"About to post {len(texts)} post(s) to @{cfg.x_handle}:")
        _print_draft(draft, cfg)
    if not _confirm("\nType 'post' to publish: ", "post"):
        print("Not published.")
        return 1
    try:
        publish(draft, cfg, XClient(cfg))
    except XError as e:
        print(f"Not posted: {e}", file=sys.stderr)
        if draft.published:
            print(f"{len(draft.published)} post(s) went out; run publish again to resume.", file=sys.stderr)
        return 1
    for p in draft.published:
        print(f"Posted: {p.url}")
    return 0


def cmd_credentials(args, cfg) -> int:
    if args.action == "status":
        for name, present in credentials.status().items():
            print(f"{name:24} {'set' if present else 'missing'}")
        return 0
    if args.action == "authorize":
        return _authorize_x(cfg)
    print(f"Paste each value; input is hidden. Stored in Keychain under '{credentials.SERVICE}'.")
    if args.which == "x":
        credentials.prompt_x_client()
        print("Stored. Next: uv run genesis-dispatch credentials authorize x")
    else:
        credentials.prompt_anthropic()
        print("Stored.")
    return 0


def _authorize_x(cfg) -> int:
    """One-time OAuth 2.0 consent for the project account; stores only the refresh token."""
    if not cfg.x_handle:
        print("Set x_handle in posts/config.json first.", file=sys.stderr)
        return 1
    client_id, client_secret = credentials.x_client()
    verifier, challenge = xoauth.pkce_pair()
    state = secrets.token_urlsafe(24)
    url = xoauth.authorize_url(client_id, cfg.x_redirect_uri, state, challenge)
    print(f"Open this URL in a browser that is logged in to X as @{cfg.x_handle}")
    print("(a private window logged in only to that account is safest), then approve:\n")
    try:
        if xoauth.is_loopback(cfg.x_redirect_uri):
            with xoauth.CallbackServer(cfg.x_redirect_uri) as server:
                print(url + "\n\nWaiting for the browser to come back (5 minutes)...")
                callback = server.wait(300)
        else:
            print(url)
            callback = input("\nPaste the full URL the browser ended up on: ")
        code = xoauth.parse_callback(callback, state)
        tokens = xoauth.exchange_code(client_id, client_secret, code, verifier, cfg.x_redirect_uri)
        who = xoauth.username(tokens.access_token)
    except (xoauth.AuthError, OSError) as e:
        print(f"Not authorized: {e}", file=sys.stderr)
        return 1
    if who.lower() != cfg.x_handle.lower():
        xoauth.revoke(tokens.refresh_token or tokens.access_token, client_id, client_secret)
        print(f"That authorized @{who}, not @{cfg.x_handle}. Token revoked, nothing stored.\n"
              f"Log in as @{cfg.x_handle} and run this again.", file=sys.stderr)
        return 1
    if not tokens.refresh_token:
        print("X returned no refresh token (offline.access missing). Nothing stored.", file=sys.stderr)
        return 1
    credentials.store(credentials.X_REFRESH_TOKEN, tokens.refresh_token)
    print(f"Authorized as @{who}. Refresh token stored in Keychain.")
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
    n.add_argument("--path", help="link to this committed file or directory instead of the README")
    n.add_argument("--verbatim", action="store_true",
                   help="post the text exactly as written, with no drafting model")
    n.add_argument("--label", default="build", choices=LABELS,
                   help="label for a --verbatim post (default: build)")
    n.set_defaults(fn=cmd_note)

    ls = sub.add_parser("list", help="list drafts")
    ls.add_argument("--status")
    ls.set_defaults(fn=cmd_list)

    for name, fn, help_ in (
        ("show", cmd_show, "show a draft as it would be posted, with checks"),
        ("approve", cmd_approve, "approve a draft (asks for confirmation)"),
        ("reject", cmd_reject, "reject a draft"),
        ("publish", cmd_publish, "post a draft to X; approves it first if needed (asks for both confirmations)"),
    ):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("draft_id")
        sp.set_defaults(fn=fn)

    c = sub.add_parser("credentials", help="store, authorize or check credentials in Keychain")
    c.add_argument("action", choices=["set", "status", "authorize"])
    c.add_argument("which", nargs="?", choices=["x", "anthropic"])
    c.set_defaults(fn=cmd_credentials)

    args = p.parse_args(argv)
    if args.command == "credentials":
        if args.action == "set" and not args.which:
            p.error("credentials set needs 'x' or 'anthropic'")
        if args.action == "authorize" and args.which != "x":
            p.error("only 'credentials authorize x' exists")
    cfg = load_config()
    try:
        return args.fn(args, cfg)
    except (PublishError, FileNotFoundError) as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
