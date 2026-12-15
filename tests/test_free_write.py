"""The free-write arm (D17, design §4.5): no operations, the output line is the next tape."""

import pytest
from pydantic import ValidationError

from cognition.context import Record, WorkingContext
from experiments.manifest import ActorSpec, Budgets, Manifest
from experiments.measures import compute
from experiments.replay import replay, states
from experiments.runner import Runner
from inference.base import Generation
from observatory.viewer.build import build
from substrate.encoding import Encoding, EncodingSpec
from substrate.engine import Engine, OperationRejected
from substrate.ops import Invalid, Result, Write
from substrate.params import Rung0Params

P = Rung0Params(n=12, k=4, l_max=3, w=4, g_max=12)
ENC = Encoding.build(EncodingSpec(rendering_seed=5), P.k)


def line(*syms):
    return " ".join(ENC.glyphs[s] for s in syms)


def manifest(cycles=60, actor="scripted-mutate", **kw):
    return Manifest(arm="free-write", params=P, actor=ActorSpec(kind=actor, seed=2),
                    budgets=Budgets(cycles=cycles), **kw)


def test_parser_accepts_exactly_one_whole_tape():
    tape = [i % 4 for i in range(12)]
    assert ENC.parse_tape(line(*tape) + "\nanything after", P.n) == Write(tuple(tape))
    assert isinstance(ENC.parse_tape(line(*tape[:11]), P.n), Invalid)
    assert isinstance(ENC.parse_tape(line(*tape) + " " + ENC.glyphs[0], P.n), Invalid)
    assert isinstance(ENC.parse_tape("ONCE " + line(*tape[:11]), P.n), Invalid)
    assert isinstance(ENC.parse_tape("", P.n), Invalid)


def test_operations_are_not_the_free_write_grammar():
    assert isinstance(ENC.parse_tape("WAIT", P.n), Invalid)


def test_engine_writes_whole_tapes_only():
    e = Engine.blank(P, 0)
    assert e.apply(Write(tuple([1] * 12))).result is Result.OK and e.tape == [1] * 12
    with pytest.raises(OperationRejected):
        e.apply(Write((1, 2)))
    with pytest.raises(OperationRejected):
        e.apply(Write(tuple([9] * 12)))


def test_manifest_rules():
    with pytest.raises(ValidationError, match="g_max"):
        Manifest(arm="free-write", params=Rung0Params(n=256), actor=ActorSpec(kind="scripted-mutate"))
    with pytest.raises(ValidationError, match="free-write arm takes"):
        Manifest(arm="free-write", params=P, actor=ActorSpec(kind="scripted-random"))
    with pytest.raises(ValidationError, match="only in the free-write arm"):
        Manifest(arm="full", params=P, actor=ActorSpec(kind="scripted-mutate"))


def test_context_does_not_repeat_a_valid_output():
    ctx = WorkingContext(4, [Record(None, None, tuple([0] * 12)),
                             Record(line(*[1] * 12), Result.OK, tuple([1] * 12)),
                             Record("junk", Result.INVALID, tuple([1] * 12))])
    text = ctx.render(ENC, free_write=True)
    assert text.count(line(*[1] * 12)) == 2  # once as the output, once repeated after the invalid line
    assert text.splitlines()[-1] == ">"


def test_scripted_mutate_run_replays_and_measures(tmp_path):
    m = manifest()
    status = Runner(tmp_path, m).start()
    assert status.state == "completed"
    run_dir = tmp_path / m.run_id()
    assert replay(run_dir).ok
    s = compute(run_dir)["summary"]
    assert s["X5_law_ecology"] is None
    assert s["X7_activity"]["WRITE"] == 1.0
    assert 0.0 < s["X12_room"]["fill_end"] <= 1.0
    assert 0.0 <= s["X12_room"]["edge_contact"] < 1.0  # edges count only when the edge cells changed
    assert all(not st.laws for st in states(run_dir))
    assert "no operations and no laws" in build(run_dir).read_text()


class Fixed:
    kind, needs_prompt = "fixed", False

    def __init__(self, text):
        self.text = text

    def generate(self, obs):
        return Generation(self.text, 1)

    def state(self):
        return {}

    def set_state(self, s):
        pass


def test_invalid_output_changes_nothing(tmp_path):
    m = manifest(cycles=5)
    runner = Runner(tmp_path, m, actor=Fixed("ONCE " + line(1, 1) + " -> " + line(2, 2)))
    runner.start()
    start = m.start_symbol()
    tapes = [st.tape for st in states(tmp_path / m.run_id())]
    assert all(t == [start] * P.n for t in tapes)
