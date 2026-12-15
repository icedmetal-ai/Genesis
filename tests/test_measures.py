"""Automated measures (methodology §5): X1, X5, X7, X12."""

from experiments.manifest import ActorSpec, Budgets, Manifest
from experiments.measures import compressed_sizes, compute
from experiments.runner import Runner
from inference.base import Generation
from substrate.params import Rung0Params

P = Rung0Params(n=16, k=4, l_max=3, r_max=4, s_max=16, w=2)


class Script:
    kind, needs_prompt = "script", False

    def __init__(self, lines):
        self.lines, self.i = lines, 0

    def generate(self, obs):
        g = obs.encoding.glyphs
        text = self.lines[min(self.i, len(self.lines) - 1)].format(*g)
        self.i += 1
        return Generation(text, 1)

    def state(self):
        return {"i": self.i}

    def set_state(self, s):
        self.i = s["i"]


def run(tmp_path, lines, cycles, arm="full", seed=0):
    m = Manifest(arm=arm, params=P, substrate_seed=seed, actor=ActorSpec(kind="scripted-random"),
                 budgets=Budgets(cycles=cycles))
    r = Runner(tmp_path, m, actor=Script(lines))
    r.start()
    return m, compute(tmp_path / m.run_id())


def test_x1_two_compressors_and_structure_grows_from_blank():
    blank, varied = [0] * 64, [i % 4 for i in range(0, 64 * 7, 7)]
    assert compressed_sizes(blank)[0] < compressed_sizes(varied)[0]
    assert compressed_sizes(blank)[1] < compressed_sizes(varied)[1]


def test_x7_activity_counts_operation_types(tmp_path):
    _, r = run(tmp_path, ["WAIT", "WAIT", "nonsense", "WAIT"], 4)
    assert r["summary"]["X7_activity"]["WAIT"] == 0.75
    assert r["summary"]["X7_activity"]["INVALID"] == 0.25


def test_x12_fill_and_edge_contact(tmp_path):
    m, _ = run(tmp_path / "probe", ["WAIT"], 1)
    s = m.start_symbol()
    other = (s + 1) % P.k
    # On a blank tape the first match is always at the start, so this write touches the edge (B23).
    _, r = run(tmp_path, [f"ONCE {{{s}}} -> {{{other}}}", "WAIT"], 2)
    room = r["summary"]["X12_room"]
    assert room["fill_end"] == 1 / P.n
    assert room["edge_contact"] == 1.0 and room["rewrites"] == 1


def test_x12_self_overwrite_needs_structure_older_than_w(tmp_path):
    m, _ = run(tmp_path / "probe", ["WAIT"], 1)
    s = m.start_symbol()
    a, b = (s + 1) % P.k, (s + 2) % P.k
    write = f"ONCE {{{s}}} {{{s}}} -> {{{a}}} {{{a}}}"
    erase_old = f"ONCE {{{a}}} {{{a}}} -> {{{b}}} {{{b}}}"
    # Written at cycle 1, overwritten at cycle 5: older than W=2, so it counts as destroying structure.
    _, r = run(tmp_path / "old", [write, "WAIT", "WAIT", "WAIT", erase_old], 5)
    assert r["summary"]["X12_room"]["self_overwrite"] == 0.5
    # Overwritten at cycle 2: still inside the working context, so it doesn't.
    _, r = run(tmp_path / "new", [write, erase_old], 2)
    assert r["summary"]["X12_room"]["self_overwrite"] == 0.0


def test_x5_law_share_and_lifetimes(tmp_path):
    m, _ = run(tmp_path / "probe", ["WAIT"], 1)
    s = m.start_symbol()
    a = (s + 1) % P.k
    lines = [f"ONCE {{{s}}} -> {{{a}}}", f"ALWAYS {{{a}}} {{{s}}} -> {{{s}}} {{{a}}}", "WAIT", "WAIT",
             f"NEVER {{{a}}} {{{s}}}", "WAIT"]
    _, r = run(tmp_path, lines, 6)
    eco = r["summary"]["X5_law_ecology"]
    assert eco["lifetimes_ended"] == 1 and eco["lifetime_median"] == 3
    assert eco["law_share_of_changed_cells"] > 0.5  # the law moved the mark along the tape every tick
