"""Parser and encodings: the isolation boundary (design §7, §12, M2 test plan §14)."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from substrate.encoding import ALL_KINDS, GLYPH_POOL, Encoding, EncodingSpec
from substrate.engine import Engine
from substrate.ops import Always, Invalid, Never, Once, Result, Wait
from substrate.params import Rung0Params

P = Rung0Params(n=16, k=6, l_max=3)
NAMED = Encoding.build(EncodingSpec(rendering_seed=1), P.k)
OPAQUE = Encoding.build(EncodingSpec(rendering_seed=2, op_naming="opaque"), P.k)


def g(enc, *syms):
    return " ".join(enc.glyphs[s] for s in syms)


def test_glyphs_are_distinct_and_from_the_pool():
    assert len(set(NAMED.glyphs)) == P.k and set(NAMED.glyphs) <= set(GLYPH_POOL)
    tokens = list(OPAQUE.glyphs) + list(OPAQUE.op_codes.values()) + list(OPAQUE.result_codes.values())
    assert len(set(tokens)) == len(tokens)


def test_rendering_seed_changes_the_mapping_only():
    other = Encoding.build(EncodingSpec(rendering_seed=99), P.k)
    assert other.glyphs != NAMED.glyphs and set(other.glyphs) <= set(GLYPH_POOL)


@pytest.mark.parametrize("enc", [NAMED, OPAQUE])
def test_parses_every_operation(enc):
    c = enc.op_codes
    assert enc.parse(c["WAIT"], P.l_max) == Wait()
    assert enc.parse(f"{c['NEVER']} {g(enc, 1, 2)}", P.l_max) == Never((1, 2))
    assert enc.parse(f"{c['ONCE']} {g(enc, 0, 1)} -> {g(enc, 2, 3)}", P.l_max) == Once((0, 1), (2, 3))
    assert enc.parse(f"  {c['ALWAYS']}  {g(enc, 5)}  ->  {g(enc, 4)}  \nanything", P.l_max) == Always((5,), (4,))


@pytest.mark.parametrize("text", [
    "", "   ", "wait", "WAIT now", "ONCE", "ONCE ->", "NEVER", "ONCE qq -> qq",
    "ONCE {a} -> {a} {a}", "ONCE {a} {a} {a} {a} -> {a} {a} {a} {a}", "ONCE {a} -> {a} -> {a}",
    "ONCE {a} {a}", "\nONCE {a} -> {a}", "please ONCE {a} -> {a}",
])
def test_rejects_everything_else(text):
    op = NAMED.parse(text.format(a=NAMED.glyphs[0]), P.l_max)
    assert isinstance(op, Invalid)


def test_named_words_are_not_operations_in_the_opaque_encoding():
    assert isinstance(OPAQUE.parse("WAIT", P.l_max), Invalid)


def test_arm_grammar_excludes_operations():
    no_laws = frozenset({"ONCE", "WAIT"})
    text = f"ALWAYS {g(NAMED, 0)} -> {g(NAMED, 1)}"
    assert isinstance(NAMED.parse(text, P.l_max, no_laws), Invalid)
    assert NAMED.parse(text, P.l_max, ALL_KINDS) == Always((0,), (1,))


def test_results_follow_the_naming():
    assert NAMED.result(Result.NOMATCH) == "NOMATCH"
    assert OPAQUE.result(Result.NOMATCH) in GLYPH_POOL


@settings(max_examples=500)
@given(st.text(max_size=80))
def test_fuzzed_text_never_raises_and_never_breaks_the_engine(text):
    for enc in (NAMED, OPAQUE):
        op = enc.parse(text, P.l_max)
        e = Engine.blank(P, 0)
        e.apply(op)  # anything the parser accepts, the engine accepts
        e.check_invariants()


@settings(max_examples=300)
@given(st.lists(st.sampled_from(list(GLYPH_POOL) + ["->", "ONCE", "ALWAYS", "NEVER", "WAIT"]), max_size=10))
def test_fuzzed_token_soup_is_accepted_only_when_canonical(tokens):
    for enc in (NAMED, OPAQUE):
        op = enc.parse(" ".join(tokens), P.l_max)
        if not isinstance(op, Invalid):
            assert enc.op(op).split() == tokens  # accepted input is exactly the canonical form


sym = st.integers(0, P.k - 1)


@settings(max_examples=200)
@given(st.lists(st.tuples(st.sampled_from(["once", "always", "never", "wait"]),
                          st.lists(sym, min_size=1, max_size=P.l_max)), max_size=30),
       st.integers(0, 1000), st.integers(0, 1000))
def test_encodings_are_information_equivalent(program, seed_a, seed_b):
    """The same operations through two encodings give identical canonical state."""
    encs = [Encoding.build(EncodingSpec(rendering_seed=seed_a), P.k),
            Encoding.build(EncodingSpec(rendering_seed=seed_b, op_naming="opaque"), P.k)]
    ops = []
    for kind, s in program:
        s = tuple(s)
        ops.append({"once": Once(s, s[::-1]), "always": Always(s, s[::-1]), "never": Never(s), "wait": Wait()}[kind])
    hashes = []
    for enc in encs:
        e = Engine.blank(P, 0)
        trace = []
        for op in ops:
            parsed = enc.parse(enc.op(op), P.l_max)
            assert parsed == op
            e.apply(parsed)
            e.tick()
            trace.append(e.tape_hash())
        hashes.append(trace)
    assert hashes[0] == hashes[1]
