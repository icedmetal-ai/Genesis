"""genesis: register, run, control and inspect experiment runs.

Only scripted control actors can run until the model backends are built (M1),
and an inhabited run needs the owner's explicit approval (charter §8).
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
from pathlib import Path

from .log import EventLog
from .manifest import Registry
from .manifest import load as load_manifest
from .replay import replay
from .runner import NotAvailable, Runner, read_status, runner_for

DEFAULT_RUNS = Path("runs")


def _install_signals(runner: Runner) -> None:
    """First signal: finish the cycle, checkpoint, exit. Second: exit immediately (design §11)."""

    def handler(signum, frame):
        runner.controls.signals += 1
        if runner.controls.signals >= 2:
            os._exit(130)
        print("\nStopping after this cycle (signal again to exit immediately).", file=sys.stderr)

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)


def _print_status(status) -> int:
    print(f"{status.run_id}: {status.state} at cycle {status.cycle} ({status.reason})")
    return 0 if status.state in ("completed", "paused", "stopped") else 1


def cmd_register(args) -> int:
    m = load_manifest(args.manifest)
    run_dir = Registry(args.runs).register(m)
    print(f"registered {m.run_id()} in {run_dir}")
    return 0


def cmd_run(args) -> int:
    try:
        runner = Runner(args.runs, load_manifest(args.manifest))
    except NotAvailable as e:
        print(e, file=sys.stderr)
        return 2
    _install_signals(runner)
    print(f"running {runner.run_id}")
    return _print_status(runner.start())


def cmd_resume(args) -> int:
    runner = runner_for(args.runs, args.run_id)
    _install_signals(runner)
    return _print_status(runner.resume())


def cmd_control(args) -> int:
    run_dir = args.runs / args.run_id
    if not run_dir.exists():
        print(f"no run {args.run_id}", file=sys.stderr)
        return 1
    (run_dir / "CONTROL").write_text(args.command + "\n")
    print(f"{args.command} requested; the run acts on it between cycles")
    return 0


def cmd_list(args) -> int:
    for e in Registry(args.runs).entries():
        st = read_status(args.runs / e["run_id"]) or {"state": "registered", "cycle": 0}
        tag = "exploratory" if e["exploratory"] else "confirmatory"
        print(f"{e['run_id']:36} {st['state']:10} cycle {st['cycle']:>7}  {tag}")
    return 0


def cmd_verify(args) -> int:
    run_dir = args.runs / args.run_id
    ok, msg = EventLog(run_dir / "events.sqlite", readonly=True).verify()
    print(f"log: {msg}" if ok else f"log BROKEN: {msg}")
    report = replay(run_dir)
    print(f"replay: {report.cycles} cycles, " + ("every tape matches" if report.ok else f"{len(report.mismatches)} mismatches"))
    for m in report.mismatches[:20]:
        print(f"  {m}")
    return 0 if ok and report.ok else 1


def cmd_export(args) -> int:
    run_dir = args.runs / args.run_id
    out = args.out or run_dir / "events.jsonl"
    n = EventLog(run_dir / "events.sqlite", readonly=True).export_jsonl(out)
    print(f"wrote {n} events to {out}")
    return 0


def cmd_measure(args) -> int:
    from .measures import compute, write

    run_dir = args.runs / args.run_id
    result = compute(run_dir)
    path = write(run_dir, result)
    print(json.dumps(result["summary"], indent=2))
    print(f"wrote {path}")
    return 0


def cmd_report(args) -> int:
    from observatory.viewer.build import build

    path = build(args.runs / args.run_id)
    print(f"wrote {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="genesis", description=__doc__)
    p.add_argument("--runs", type=Path, default=DEFAULT_RUNS, help="runs directory (default: runs/)")
    sub = p.add_subparsers(dest="command", required=True)

    for name, fn, help_ in (("register", cmd_register, "register a manifest without running it"),
                            ("run", cmd_run, "register and run a manifest")):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("manifest", type=Path)
        sp.set_defaults(fn=fn)

    for name, fn, help_ in (
        ("resume", cmd_resume, "resume a paused run from its last checkpoint"),
        ("pause", cmd_control, "ask a running run to checkpoint and pause"),
        ("stop", cmd_control, "ask a running run to checkpoint and stop"),
        ("verify", cmd_verify, "check the log's hash chain and replay every tape"),
        ("export", cmd_export, "export the log as JSONL for publication"),
        ("measure", cmd_measure, "compute the automated measures"),
        ("report", cmd_report, "build the replay viewer (static HTML)"),
    ):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("run_id")
        if name == "export":
            sp.add_argument("--out", type=Path)
        sp.set_defaults(fn=fn)

    sub.add_parser("list", help="registered runs and their state").set_defaults(fn=cmd_list)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
