"""genesis: register, run, control and inspect experiment runs.

Only scripted control actors can run until the model backends are built (M1),
and an inhabited run needs the owner's explicit approval (charter §8).
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from .log import EventLog
from .manifest import Registry
from .manifest import load as load_manifest
from . import sandbox
from .replay import replay
from .runner import IsolationFailure, NotAvailable, Runner, read_status, runner_for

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


def _sandboxed(args, action: str, run_id: str) -> int:
    """Run or resume in a child process under the macOS sandbox (design §12)."""
    run_dir = args.runs / run_id
    cmd, env = sandbox.wrap([sys.executable, "-m", "experiments.cli", "--runs", str(args.runs.resolve()),
                             "_inside", action, run_id], run_dir)
    # The terminal sends Ctrl-C to both processes; the child handles it (finish the cycle, checkpoint).
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        return subprocess.run(cmd, env=env).returncode
    finally:
        signal.signal(signal.SIGINT, previous)


def _check_sandbox_available(args) -> bool:
    if args.no_sandbox:
        print("WARNING: running without the sandbox; the run's log records isolation as none.", file=sys.stderr)
        return False
    if not sandbox.available():
        print("The macOS sandbox isn't available here. Use --no-sandbox to run without it "
              "(recorded in the log).", file=sys.stderr)
        raise SystemExit(2)
    return True


def cmd_run(args) -> int:
    manifest = load_manifest(args.manifest)
    try:
        runner = Runner(args.runs, manifest)
    except NotAvailable as e:
        print(e, file=sys.stderr)
        return 2
    if _check_sandbox_available(args):
        Registry(args.runs).register(manifest)  # registered before it runs, outside the sandbox
        print(f"running {runner.run_id} in the sandbox", flush=True)
        return _sandboxed(args, "run", runner.run_id)
    _install_signals(runner)
    print(f"running {runner.run_id}")
    return _print_status(runner.start())


def cmd_resume(args) -> int:
    if _check_sandbox_available(args):
        return _sandboxed(args, "resume", args.run_id)
    runner = runner_for(args.runs, args.run_id)
    _install_signals(runner)
    return _print_status(runner.resume())


def cmd_inside(args) -> int:
    """The sandboxed child. Not for direct use."""
    runner = runner_for(args.runs, args.run_id)
    _install_signals(runner)
    try:
        status = runner.start() if args.action == "run" else runner.resume()
    except IsolationFailure as e:
        print(f"refusing to run: {e}", file=sys.stderr)
        return 3
    return _print_status(status)


def cmd_check_isolation(args) -> int:
    import tempfile

    if not sandbox.available():
        print("The macOS sandbox isn't available here.")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp) / "probe-run"
        run_dir.mkdir()
        ok, details = sandbox.check(run_dir)
    for name, blocked in details.items():
        print(f"  {'ok     ' if blocked else 'FAILED '} {name}")
    print("isolation holds" if ok else "isolation does NOT hold; runs will refuse to start")
    return 0 if ok else 1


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


def cmd_batch(args) -> int:
    from concurrent.futures import ThreadPoolExecutor

    from . import batch as batches
    from .compare import compare, table

    if args.action == "compare":
        print(table(compare(args.runs, args.target)))
        print(f"\nwrote {batches.batch_dir(args.runs, args.target) / 'comparison.json'}")
        return 0
    if args.action == "status":
        counts: dict[str, int] = {}
        for m in batches.members(args.runs, args.target):
            st = (read_status(args.runs / m["run_id"]) or {"state": "registered"})["state"]
            counts[st] = counts.get(st, 0) + 1
        print(", ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
        return 0

    spec = batches.load(args.target)
    members = batches.register(spec, args.runs)
    print(f"registered {len(members)} runs for batch {spec.name}", flush=True)
    if args.action == "register":
        return 0
    todo = [m for m in members if read_status(args.runs / m["run_id"]) is None]
    print(f"{len(members) - len(todo)} already started; running {len(todo)}", flush=True)
    stop = {"requested": False}

    def on_signal(signum, frame):
        stop["requested"] = True  # children checkpoint themselves; launch nothing new

    signal.signal(signal.SIGINT, on_signal)
    flag = ["--no-sandbox"] if args.no_sandbox else []

    def one(m):
        if stop["requested"]:
            return m["run_id"], "skipped"
        manifest_path = args.runs / m["run_id"] / "manifest.yaml"
        out = subprocess.run([sys.executable, "-m", "experiments.cli", "--runs", str(args.runs), "run",
                              str(manifest_path), *flag], capture_output=True, text=True,
                             start_new_session=True)
        st = read_status(args.runs / m["run_id"]) or {"state": "failed to start"}
        return m["run_id"], st["state"] if out.returncode in (0, 1) else f"error: {out.stderr.strip()[-200:]}"

    failures = 0
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for run_id, state in pool.map(one, todo):
            print(f"  {run_id:40} {state}", flush=True)
            failures += state not in ("completed", "skipped")
    return 1 if failures else 0


def _launch(args, manifest) -> str:
    """Register and run one manifest in a child process (sandboxed unless --no-sandbox). Returns its state."""
    run_dir = Registry(args.runs).register(manifest)
    flag = ["--no-sandbox"] if args.no_sandbox else []
    subprocess.run([sys.executable, "-m", "experiments.cli", "--runs", str(args.runs), "run",
                    str(run_dir / "manifest.yaml"), *flag], capture_output=True, text=True)
    return (read_status(run_dir) or {"state": "failed to start"})["state"]


def cmd_fork(args) -> int:
    from .fork import fork_manifest, load_parent

    m = fork_manifest(load_parent(args.runs, args.run_id), args.at, args.region, args.cycles, args.length, args.seed)
    state = _launch(args, m)
    print(f"{m.run_id()}: {state}")
    return 0 if state == "completed" else 1


def cmd_dependence(args) -> int:
    """X3 and X4: three forks at one checkpoint (made region, untouched region, no perturbation)."""
    from .fork import dependence_report, fork_manifest, load_parent, write_report

    from .fork import choose_region, made_mask

    parent = load_parent(args.runs, args.run_id)
    mask = made_mask(args.runs / args.run_id, args.at)
    try:  # check both regions exist before launching anything
        made, untouched = (choose_region(mask, args.length, r)[0] for r in ("made", "untouched"))
    except ValueError as e:
        print(f"can't run X3 here: {e}", file=sys.stderr)
        return 2
    print(f"made region at cell {made}, untouched region at cell {untouched}, {args.length} cells each")
    dirs = {}
    for region in ("none", "made", "untouched"):
        m = fork_manifest(parent, args.at, region, args.cycles, args.length, args.seed)
        state = _launch(args, m)
        print(f"  {region:10} {m.run_id():40} {state}", flush=True)
        if state != "completed":
            return 1
        dirs[region] = args.runs / m.run_id()
    report = dependence_report(dirs["made"], dirs["untouched"], dirs["none"], window=args.cycles)
    path = write_report(args.runs / args.run_id, args.at, report)
    print(json.dumps({k: report[k] for k in ("X3_dependence", "X4_repair")}, indent=2))
    print(f"wrote {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="genesis", description=__doc__)
    p.add_argument("--runs", type=Path, default=DEFAULT_RUNS, help="runs directory (default: runs/)")
    sub = p.add_subparsers(dest="command", required=True)

    for name, fn, help_ in (("register", cmd_register, "register a manifest without running it"),
                            ("run", cmd_run, "register and run a manifest (in the macOS sandbox)")):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("manifest", type=Path)
        if name == "run":
            sp.add_argument("--no-sandbox", action="store_true", help="run without isolation (recorded)")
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
        if name == "resume":
            sp.add_argument("--no-sandbox", action="store_true", help="resume without isolation (recorded)")
        sp.set_defaults(fn=fn)

    inside = sub.add_parser("_inside")  # the sandboxed child; not for direct use
    inside.add_argument("action", choices=["run", "resume"])
    inside.add_argument("run_id")
    inside.set_defaults(fn=cmd_inside)

    sub.add_parser("check-isolation", help="prove the sandbox blocks network and outside writes"
                   ).set_defaults(fn=cmd_check_isolation)

    sub.add_parser("list", help="registered runs and their state").set_defaults(fn=cmd_list)

    bp = sub.add_parser("batch", help="register, run, check and compare a batch of matched runs")
    bp.add_argument("action", choices=["register", "run", "status", "compare"])
    bp.add_argument("target", help="a batch spec file (register, run) or a batch name (status, compare)")
    bp.add_argument("--jobs", type=int, default=1, help="runs at once (default 1)")
    bp.add_argument("--no-sandbox", action="store_true", help="run without isolation (recorded)")
    bp.set_defaults(fn=cmd_batch)

    for name, fn, help_ in (
        ("fork", cmd_fork, "continue a run from a checkpoint with one perturbation"),
        ("dependence", cmd_dependence, "X3/X4: fork at a checkpoint three ways and compare"),
    ):
        fp = sub.add_parser(name, help=help_)
        fp.add_argument("run_id")
        fp.add_argument("--at", type=int, required=True, help="a cycle the parent checkpointed")
        if name == "fork":
            fp.add_argument("--region", choices=["made", "untouched", "none"], required=True)
        fp.add_argument("--cycles", type=int, default=100, help="cycles to run after the fork point")
        fp.add_argument("--length", type=int, default=8, help="cells to perturb")
        fp.add_argument("--seed", type=int, default=0, help="seed for the perturbation's new symbols")
        fp.add_argument("--no-sandbox", action="store_true", help="run without isolation (recorded)")
        fp.set_defaults(fn=fn)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
