"""Rung 0 engine semantics (design §4, M2 test plan §14)."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from substrate.engine import Engine, EngineInvariantError, Law, OperationRejected
from substrate.ops import Always, Invalid, Never, Once, Result, Wait
from substrate.params import Rung0Params

P = Rung0Params(n=12, k=4, l_max=3, r_max=3, s_max=100)


def eng(tape="000000000000", laws=()):
    return Engine(P, [int(c) for c in tape], [Law(tuple(p), tuple(r)) for p, r in laws])


def tape(e):
    return "".join(map(str, e.tape))


def test_blank_start_is_uniform():
    e = Engine.blank(P, 2)
    assert e.tape == [2] * 12 and e.laws == []


def test_once_rewrites_first_match_only():
    e = eng("010010000000")
    a = e.apply(Once((1,), (3,)))
    assert a.result is Result.OK and a.writes == [(1, 1)]
    assert tape(e) == "030010000000"


def test_once_without_match_changes_nothing():
    e = eng()
    assert e.apply(Once((1, 2), (2, 1))).result is Result.NOMATCH
    assert tape(e) == "000000000000"


def test_wait_and_invalid_change_nothing():
    e = eng("012301230123")
    assert e.apply(Wait()).result is Result.OK
    assert e.apply(Invalid("no parse")).result is Result.INVALID
    assert tape(e) == "012301230123"


def test_always_adds_law_that_fires_every_tick():
    e = eng("100000000000")
    assert e.apply(Always((1, 0), (0, 1))).result is Result.OK
    assert e.tape[0] == 1  # adding a law changes nothing until the tick
    e.tick()
    assert tape(e) == "010000000000"
    e.tick()
    assert tape(e) == "001000000000"


def test_laws_stop_at_the_edge():
    e = eng("000000000001", [((1, 0), (0, 1))])
    e.tick()
    assert tape(e) == "000000000001"  # nothing past the last cell to match


def test_one_law_per_pattern_and_replacement_counts_as_new():
    e = eng(laws=[((1,), (2,)), ((2,), (3,))])
    e.apply(Always((1,), (3,)))
    assert [law.pattern for law in e.laws] == [(2,), (1,)]
    assert e.laws[-1].replacement == (3,)


def test_r_max_reports_full():
    e = eng(laws=[((1,), (2,)), ((2,), (3,)), ((3,), (1,))])
    assert e.apply(Always((0,), (1,))).result is Result.FULL
    assert len(e.laws) == 3
    assert e.apply(Always((1,), (0,))).result is Result.OK  # replacing an existing pattern is fine


def test_never_removes_by_pattern():
    e = eng(laws=[((1, 2), (2, 1))])
    assert e.apply(Never((2, 1))).result is Result.NOMATCH
    assert e.apply(Never((1, 2))).result is Result.OK
    assert e.laws == []


def test_tick_is_synchronous_against_snapshot():
    # 0->1 and 1->0 swap every cell at once; a sequential update would turn everything to 0.
    e = eng("010101010101", [((0,), (1,)), ((1,), (0,))])
    e.tick()
    assert tape(e) == "101010101010"


def test_overlaps_go_to_earlier_law_then_earlier_position():
    e = eng("011000000000", [((1, 1), (2, 2)), ((0, 1), (3, 3))])
    t = e.tick()
    # law 1 (earlier) claims cells 1-2 first; law 2's match at 0-1 overlaps and is skipped
    assert t.fired == [((1, 1), 1)]
    assert tape(e) == "022000000000"


def test_overlapping_matches_of_one_law():
    e = eng("111100000000", [((1, 1), (2, 2))])
    e.tick()
    assert tape(e) == "222200000000"  # matches at 0 and 2 claimed; 1 and 3 overlap


def test_step_budget_limits_replacements():
    e = Engine(P.model_copy(update={"s_max": 2}), [0] * 12, [Law((0,), (1,))])
    e.tick()
    assert e.tape.count(1) == 2 and e.tape[:2] == [1, 1]


@pytest.mark.parametrize("op", [
    Once((), ()), Once((1, 2), (1,)), Once((9,), (1,)), Always((1, 1, 1, 1), (1, 1, 1, 1)), Never((5,)),
])
def test_engine_refuses_what_the_parser_should_have_caught(op):
    with pytest.raises(OperationRejected):
        eng().apply(op)


def test_invariants_fail_closed():
    e = eng()
    e.tape.append(0)
    with pytest.raises(EngineInvariantError):
        e.check_invariants()


def test_state_round_trip():
    e = eng("012301230123", [((0, 1), (1, 0))])
    f = Engine.from_state(P, e.state())
    assert f.state() == e.state() and f.tape_hash() == e.tape_hash()


# -- property tests -----------------------------------------------------------

sym = st.integers(0, P.k - 1)
seq = st.lists(sym, min_size=1, max_size=P.l_max).map(tuple)


@st.composite
def ops(draw):
    kind = draw(st.sampled_from(["once", "always", "never", "wait"]))
    if kind == "wait":
        return Wait()
    p = draw(seq)
    if kind == "never":
        return Never(p)
    r = tuple(draw(st.lists(sym, min_size=len(p), max_size=len(p))))
    return Once(p, r) if kind == "once" else Always(p, r)


@settings(max_examples=300)
@given(start=st.lists(sym, min_size=P.n, max_size=P.n), program=st.lists(ops(), max_size=40))
def test_engine_is_deterministic_and_keeps_invariants(start, program):
    runs = []
    for _ in range(2):
        e = Engine(P, start)
        hashes = []
        for op in program:
            e.apply(op)
            e.tick()
            e.check_invariants()
            hashes.append(e.tape_hash())
        runs.append(hashes)
    assert runs[0] == runs[1]


@settings(max_examples=200)
@given(start=st.lists(sym, min_size=P.n, max_size=P.n),
       laws=st.lists(st.tuples(seq, seq), max_size=P.r_max))
def test_tick_does_not_depend_on_write_order(start, laws):
    laws = [Law(p, tuple((list(r) * P.l_max)[: len(p)])) for p, r in laws]
    laws = list({law.pattern: law for law in laws}.values())
    e = Engine(P, start, laws)
    t = e.tick()
    # Rebuild by writing the fired matches in reverse: claimed spans are disjoint, so same result.
    rebuilt = list(start)
    by = {law.pattern: law.replacement for law in laws}
    for pattern, pos in reversed(t.fired):
        rebuilt[pos:pos + len(pattern)] = by[pattern]
    assert rebuilt == e.tape
    spans = sorted((pos, pos + len(p)) for p, pos in t.fired)
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))
