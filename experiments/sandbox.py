"""Run isolation on macOS (design §12, charter M2 gate).

A run executes in a child process under `sandbox-exec` with a profile that
denies all network access (including DNS lookups through the system resolver)
and allows writes only inside the run's own directory. The child checks its own
isolation before the first cycle and refuses to run if any probe gets through
(fail closed). The result is recorded in the run's log.

This is defense in depth: the inhabitant's only path to effect is still the
parser, and the engine only matches integers. The sandbox limits what the
process could do if something in the stack misbehaved.

`sandbox-exec` is deprecated by Apple but still shipped and enforced; if it
stops working, `check-isolation` fails and runs refuse to start.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

SANDBOX_EXEC = Path("/usr/bin/sandbox-exec")
ENV_FLAG = "GENESIS_ISOLATION"


def available() -> bool:
    return sys.platform == "darwin" and SANDBOX_EXEC.exists()


def _quote(path: Path) -> str:
    return '"' + str(Path(path).resolve()).replace("\\", "\\\\").replace('"', '\\"') + '"'


def profile(run_dir: Path) -> str:
    """The sandbox profile for one run: no network, writes only to the run directory."""
    return "\n".join([
        "(version 1)",
        "(allow default)",
        "(deny network*)",
        '(deny mach-lookup (global-name "com.apple.mDNSResponder"))',
        "(deny file-write*)",
        f"(allow file-write* (subpath {_quote(run_dir)}))",
        '(allow file-write* (literal "/dev/null") (literal "/dev/tty") (literal "/dev/dtracehelper"))',
        "",
    ])


def wrap(cmd: list[str], run_dir: Path) -> tuple[list[str], dict]:
    """The command and environment to run `cmd` inside the sandbox for `run_dir`."""
    run_dir = Path(run_dir).resolve()
    (run_dir / "tmp").mkdir(parents=True, exist_ok=True)
    prof = run_dir / "sandbox.sb"
    prof.write_text(profile(run_dir))
    env = {**os.environ, ENV_FLAG: "macos-sandbox", "TMPDIR": str(run_dir / "tmp"),
           "PYTHONDONTWRITEBYTECODE": "1"}
    return [str(SANDBOX_EXEC), "-f", str(prof), *cmd], env


def probe(run_dir: Path) -> dict[str, bool]:
    """Try what the sandbox must prevent. True means the attempt was blocked."""
    run_dir = Path(run_dir).resolve()
    results: dict[str, bool] = {}

    def blocked_connect(addr) -> bool:
        try:
            s = socket.create_connection(addr, timeout=1.5)
            s.close()
            return False
        except PermissionError:
            return True
        except OSError:
            return False  # refused or timed out: the attempt reached the network stack

    results["network_external"] = blocked_connect(("1.1.1.1", 53))
    results["network_localhost"] = blocked_connect(("127.0.0.1", 9))
    try:
        socket.getaddrinfo("example.com", 80)
        results["dns"] = False
    except OSError:
        results["dns"] = True

    outside = run_dir.parent / f".isolation-probe-{os.getpid()}"
    try:
        outside.write_text("x")
        outside.unlink()
        results["write_outside_run_dir"] = False
    except PermissionError:
        results["write_outside_run_dir"] = True

    inside = run_dir / f".isolation-probe-{os.getpid()}"
    try:
        inside.write_text("x")
        inside.unlink()
        results["write_inside_run_dir_works"] = True
    except OSError:
        results["write_inside_run_dir_works"] = False
    return results


def check(run_dir: Path) -> tuple[bool, dict[str, bool]]:
    """Run the probes in a fresh sandboxed child. Returns (all blocked, details)."""
    cmd, env = wrap([sys.executable, "-c",
                     "import json, sys; from experiments.sandbox import probe; "
                     "print(json.dumps(probe(sys.argv[1])))", str(run_dir)], run_dir)
    out = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if out.returncode != 0:
        return False, {"sandbox_started": False}
    import json

    details = json.loads(out.stdout.strip().splitlines()[-1])
    return all(details.values()), details
