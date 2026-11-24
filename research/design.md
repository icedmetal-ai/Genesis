# Technical Design

**Status:** Draft (M0). Proposals, not commitments. Each structural choice is cross-referenced to the [bias register](bias-register.md).

## 1. Scope

This spec covers the substrate engine, operation interface, encodings, event log, cognitive runtime loop, budgets, checkpoints and isolation for the primary experiment. The observatory UI and multi-inhabitant runs are out of scope for now.

Guiding test (handoff §14): for every primitive, ask whether it is needed for computation or whether it quietly supplies a concept the inhabitant should be free to build. Where we keep one anyway, it goes in the bias register.

## 2. Components and boundaries

```mermaid
flowchart TD
    O[Operator / observatory] --> R[Experiment controller]
    R --> S[Substrate engine]
    R --> C[Cognitive runtime]
    S -->|rendered observations| C
    C -->|parsed operations| S
    C <--> I[Local inference]
    S --> L[Append-only event log]
    C --> L
    R --> L
    L --> O
    R --> P[Checkpoints]
```

- **Substrate engine:** pure, deterministic state machine. Owns the substrate and rule table. The only thing that changes substrate state.
- **Cognitive runtime:** builds the model input from the bootstrap text and working context, calls inference, and passes raw output to the parser. Has no state of its own beyond the working-context window.
- **Parser:** strict grammar per encoding. Output that doesn't parse becomes an INVALID result and changes nothing. This is the isolation boundary.
- **Experiment controller:** budgets, pause/stop, checkpoints, manifest. Nothing the inhabitant can reach.
- **Event log:** everything, hash-chained. Never visible to the inhabitant.

## 3. Canonical substrate

**Proposal for the first prototype:**

- A circular array of `N` cells (initially `N = 4096`). Circular, so there is no edge (B19).
- Each cell holds one of `K` symbols (initially `K = 16`). Symbols are integers `0..K-1` internally and have no meaning.
- No blank or "empty" symbol. Every cell always holds something.
- A rule table, separate from the array, holding at most `R_max` rules.

This supplies order and adjacency (B3). It's the simplest structure a rewriting mechanism can work on. Alternatives for later arms:

- **Addressed graph:** cells hold symbols and references to other cells; rules are graph rewrites. Less spatial, much more complex.
- **Multiset:** no order at all; rules consume and produce symbols, like an artificial chemistry. Least structure, but a multiset can only store information as counts, which makes it a poor long-term memory.

## 4. Initial content

The **same rewriting mechanism** the inhabitant can use generates the hidden regularities (B7, B10):

1. Fill the array with uniform random symbols from the substrate seed.
2. Draw a hidden rule set `R_h` (a few literal rules) from the seed.
3. Apply `R_h` for `T_gen` ticks.
4. Start the run. `R_h` is stored in ground truth only, never in the inhabitant's rule table.

Two variants:
- **Static** (primary): `R_h` stops when the run starts. The substrate only changes through the inhabitant's writes and rules.
- **Live** (arm): `R_h` keeps running during the run. The substrate has physics of its own, which will also act on whatever the inhabitant writes (B20).

**Noise control:** step 1 only.

## 5. Encodings

All encodings are information-equivalent: same observations, same possible operations, same results. Only surface form differs.

**Glyphs.** Symbols are shown as glyphs from a vetted set: short strings that tokenize to exactly one token in the target tokenizer and aren't dictionary words in common languages. The symbol-to-glyph mapping is randomized per rendering seed (B2). The selection script and the chosen set are published.

**E1: numeric addresses, named operations**
```
> OBSERVE 412 8
< 412: vq kx kx vq zd vq kx kx
> WRITE 900 zd zd zd
< OK
```

**E2: opaque address labels with successor links**
Addresses are random labels that are stable for the run. Observations show a starting label, the symbols, and the label of the next cell after the window, so the inhabitant can move along the array without numerals (B4).
```
> OBSERVE hu 8
< hu: vq kx kx vq zd vq kx kx | next pa
```

**E3: numeric addresses, opaque operation codes**
Operation names replaced by glyphs. The bootstrap log shows a few example operations with their results so the codes can be learned from use rather than from English (B5).

Exact text of each encoding's bootstrap is part of the manifest.

## 6. Operations

One operation per cycle. Named here in E1 form.

| Operation | Effect | Limits |
|---|---|---|
| `OBSERVE a n` | Returns `n` symbols starting at `a` | `n ≤ OBS_max` |
| `WRITE a s…` | Writes symbols starting at `a` | `≤ W_max` symbols |
| `RULE p… -> r…` | Adds a literal rewrite rule; returns its id | Pattern and replacement same length, `≤ L_max`; table `≤ R_max` |
| `DROP id` | Removes a rule | — |
| `RULES` | Lists the current rule table | — |
| `WAIT` | Does nothing | Always valid |

Results are `OK`, a returned value, or `INVALID` with a short code. Invalid operations never change state.

### 6.1 Rule semantics (proposal)

- Rules are literal: a pattern of symbols and a same-length replacement. Same length means the array never grows or shrinks.
- Once per cycle, after the operation, the engine runs one **tick**:
  1. Find every match of every rule in a snapshot of the array.
  2. Resolve overlaps deterministically: lower rule id first, then lower position.
  3. Apply up to `S_max` replacements, all computed against the snapshot (synchronous update, so order doesn't depend on scanning).
- Rules keep firing whether or not the inhabitant attends to them.
- Wildcards and variables are a candidate later arm. They would supply the concept of abstraction-over-symbols, so they are deliberately left out at first.

## 7. Event log

SQLite, one database per run, append-only:

```
events(seq INTEGER PRIMARY KEY, cycle INTEGER, kind TEXT,
       payload TEXT /* JSON */, prev_hash TEXT, hash TEXT)
```

- `kind` ∈ manifest, bootstrap, prompt, generation, parse, operation, result, tick, snapshot, operator, budget, error.
- `hash = sha256(prev_hash || seq || cycle || kind || payload)`. A published log can be checked end to end for tampering or gaps.
- Substrate state hash every cycle; full snapshot every `K_snap` cycles.
- Exported to JSONL for publication.

## 8. Cognitive runtime loop

```
for each cycle:
    input  = bootstrap_text + last W lines of (operation, result)
    output = model.generate(input, max_tokens=G_max, stop="\n")
    op     = parse(output, encoding)          # INVALID if no parse
    result = engine.apply(op)                 # validated, deterministic
    engine.tick()                             # rules fire
    log(prompt, output, op, result, tick, state_hash)
    working_context.append(op, result)
    check budgets and operator controls
```

- **Working context** is the only short-term memory: the last `W` operation/result lines (B9). Nothing else carries over between cycles except the substrate and the rule table ([D3](decisions.md)).
- **Bootstrap:** base models get a log header and a few example lines and simply continue the log. Instruction-tuned models get the shortest operational description we can write, never mentioning self, world, purpose or consciousness (B6, B11).
- **Determinism:** the engine is a pure function of (initial state, operation sequence). Inference may be nondeterministic. Replaying a run means replaying recorded operations through the engine, not rerunning the model.

## 9. Budgets, controls and checkpoints

- **Budgets** (per manifest): cycles, wall-clock time, generated tokens, run-directory disk size. Exhaustion ends the run cleanly with a final checkpoint.
- **Controls:** the controller checks for operator pause/stop between cycles (control file or signal). First stop signal: finish the cycle, checkpoint, exit. Second: exit immediately.
- **Fail closed:** any engine invariant violation, log write failure or checkpoint failure stops the run.
- **Checkpoint:** substrate, rule table, working context, cycle number, RNG states, manifest hash, last event hash. Restore is tested: run to cycle `t`, checkpoint, restore, replay, and require identical state hashes.

## 10. Isolation

The model is a text generator; it can do nothing except produce text. Its only path to effect is the parser, so:

- The parser is small, strict and fuzz-tested. It accepts exactly the grammar of the encoding and nothing else.
- The engine never interprets symbols as anything but integers. Rules are data matched by the engine, never code.
- The run process needs no network once models are downloaded. Candidate enforcement: launch runs under a macOS sandbox profile that denies network and limits writes to the run directory, or under a dedicated unprivileged user. **To verify at M2.**
- Operator controls, ground truth and logs live outside anything an operation can address.

## 11. Stack and layout (candidates)

- Python 3.12 via `uv`. Pure-Python engine first (N=4096 is small); optimize only if benchmarks say so.
- `pytest` plus `hypothesis` for property tests of the engine and parser.
- MLX / MLX-LM for inference, verified at M1.
- SQLite for logs and run registry; YAML manifests.
- Observatory: a CLI plus generated static HTML reports first. A web app later if needed.

```
genesis/
  research/      charter, methodology, design, bias register, decisions
  inference/     backends, benchmarks, model manifests
  substrate/     engine, rules, generator, encodings, parser
  cognition/     runtime loop, bootstrap texts, working context
  experiments/   manifests, run registry, analysis scripts
  observatory/   reports and replay tools
  preservation/  checkpoint and restore
  tests/
```

## 12. M2 test plan (scripted actors only)

- **Determinism:** same seed and operation sequence gives identical state hashes, every time.
- **Replay:** recorded operations replayed from the log reproduce every per-cycle state hash.
- **Invalid operations:** fuzzed parser input never changes state and never raises outside the INVALID path.
- **Rule semantics:** overlap resolution, step budget and synchronous update behave as specified; property tests over random rule sets.
- **Encoding equivalence:** the same operation sequence expressed in E1, E2 and E3 produces identical canonical state.
- **Budgets and controls:** each budget and the stop/pause controls end runs cleanly with a valid checkpoint.
- **Checkpoint/restore:** restore-then-replay matches the uninterrupted run.
- **Log integrity:** hash chain verifies; any edited or missing event is detected.
- **Isolation:** run process cannot reach the network or write outside its run directory (once the sandbox approach is chosen).

## 13. Open design questions

- Values for `N`, `K`, `OBS_max`, `W_max`, `L_max`, `R_max`, `S_max`, `W`, `G_max`, `T_gen`.
- Whether one operation per cycle is too slow for anything to emerge within feasible budgets (depends on M1 throughput).
- Glyph selection procedure for each candidate tokenizer.
- Whether `RULES` should exist, or whether the inhabitant must remember its own rules by writing them down.
- Sandbox mechanism on macOS 27.
