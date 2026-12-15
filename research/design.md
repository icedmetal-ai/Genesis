# Technical Design

**Status:** Draft (M0). Proposals, not commitments. Each structural choice is cross-referenced to the [bias register](bias-register.md).

## 1. Scope and principle

This spec covers the substrate engine, operations, encodings, event log, cognitive runtime loop, budgets, tripwires, checkpoints and isolation. The observatory UI and multi-inhabitant runs are sketched only.

**Start from almost nothing and add one thing at a time** ([D11](decisions.md)). For every primitive, ask whether it is needed for computation or whether it quietly supplies a concept the inhabitant should be free to build (handoff §14). The experiment climbs a ladder of provisions. Each rung adds one thing, that addition is recorded as a bias, and what it changes is measured against the rung below.

What can't be avoided at any rung: something persistent, a way to perceive it, a way to change it, a way to do nothing, and discrete steps (inference is one call at a time). Sequence can't be avoided either, but the model's native medium, its context window, is already a 1D ordered stream of tokens. An ordered tape mostly mirrors what the model already is.

## 2. Components and boundaries

```mermaid
flowchart TD
    O[Operator / observatory] --> R[Experiment controller]
    R --> S[Substrate engine]
    R --> C[Cognitive runtime]
    R --> T[Tripwires]
    S -->|rendered observations| C
    C -->|parsed operations| S
    C <--> I[Local inference]
    S --> L[Append-only event log]
    C --> L
    R --> L
    L --> T
    L --> O
    R --> P[Checkpoints]
```

- **Substrate engine:** pure, deterministic state machine. Owns the tape and the law table. The only thing that changes substrate state.
- **Cognitive runtime:** builds the model input, calls inference, passes raw output to the parser. Holds nothing beyond the working-context window.
- **Parser:** strict grammar per encoding. Output that doesn't parse becomes INVALID and changes nothing. This is the isolation boundary.
- **Experiment controller:** budgets, pause/stop, checkpoints, manifest. Nothing the inhabitant can reach.
- **Tripwires:** automated checks over the event log that pause a run without waiting for a human (§11.1).
- **Event log:** everything, hash-chained. Never visible to the inhabitant.

## 3. The provision ladder

| Rung | Adds | Concept supplied | Question it answers |
|---|---|---|---|
| **0** | Small blank tape, fully visible, with recent tapes in context; one rewrite primitive in two durations; wait; laws known only by their effects | Order; lawful local change | Does anything get built from nothing? |
| **1** | Seeded content with hidden regularities (and a noise control) | An environment it didn't make | Does it discover, use or overwrite what was already there? |
| **2** | A tape larger than it can see; partial views and addressing | Location, travel, a world beyond perception | Does it map, navigate, keep notes? |
| **3+** | Live hidden physics; wildcards in patterns; multiple inhabitants | External dynamics; abstraction over symbols; others | One addition per rung, as before |

A rung is entered only after the rung below has run its exploratory and confirmatory batches, or been explicitly skipped with a recorded reason.

## 4. Rung 0: the bare world

### 4.1 Tape

- `N₀` cells, small enough to show in full every cycle. No partial view, no addresses, no numbers.
- **`N₀` is a variable, not a constant** ([D16](decisions.md)). The rung 0 exploratory batch sweeps it (candidates 64, 256 and 1,024, plus 4,096 if M1 shows a model can carry it), and the confirmatory size is chosen from what that batch shows. 256 was a guess, not a measured choice.
- Each cell holds one of `K` symbols (proposed `K = 16`). Internally integers `0..K-1`, with no meaning.
- **Starts uniform:** every cell holds the same symbol, chosen per substrate seed. Nothing is there until the inhabitant makes it. That symbol becomes a de facto background (B24).
- **Linear,** shown as one line from start to end. Edges exist (B19).
- At rung 0, the tape is the inhabitant's entire world and entire long-term memory ([D3](decisions.md)), all visible at once. That is not much: at `N₀ = 256` and `K = 16` it holds 1,024 bits, about 128 bytes, less than a single post on X. Anything the inhabitant builds, and any notes it keeps about what it is building, share that room. Too little room is one of the easiest ways to make a null true by construction, so whether the inhabitant runs out of room is measured (methodology X12, B25).

### 4.2 One primitive, two durations

Writing and physics are the same operation and differ only in how long they last.

| Operation | Effect |
|---|---|
| `ONCE p… -> r…` | Rewrite the **first** match of pattern `p` with `r`, one time. If there is no match: `NOMATCH`, no change. |
| `ALWAYS p… -> r…` | Add a law: this rewrite fires on every cycle from now on. |
| `NEVER p…` | Remove the law whose pattern is `p`, if there is one. |
| `WAIT` | Do nothing. Always valid. |

- Patterns and replacements are literal symbol sequences of the same length, `≤ L_max`. The tape never grows or shrinks.
- "First match" scans from the start of the tape. This is the only positional bias at rung 0 (B23).
- At most `R_max` laws, and at most one law per pattern: `ALWAYS` with a pattern that already has a law replaces it. Laws are identified by their pattern, never by numbers.
- `NEVER` needs only the pattern, so a law can be removed by someone who has only seen its effects ("this always turns into that"). With hidden laws (§4.4), this keeps a forgotten law from becoming impossible to undo.
- The inhabitant can't tell itself apart from its laws by mechanism, only by duration. Whether it comes to treat them differently is a finding.

### 4.3 Law semantics

Once per cycle, after the operation, the engine runs one **tick**:

1. Find every match of every law in a snapshot of the tape.
2. Resolve overlaps deterministically: earlier-created law first, then earlier position.
3. Apply up to `S_max` replacements, all computed against the snapshot (synchronous update, so the result doesn't depend on scan order).

Laws fire whether or not the inhabitant attends to them.

### 4.4 Observation

Every cycle the inhabitant sees its **working context**: the last `W` cycles, each recorded as the operation, its result, and the whole tape after that cycle's tick. The newest record ends with the current tape.

- **Seeing change.** Because recent tapes are in the context, the inhabitant can compare them and perceive dynamics. Showing only the current tape would make laws' effects imperceptible. The cost grows as roughly `N₀ × W` tokens per call (assuming one token per glyph): at `W ≈ 16`, about 1k tokens at 64 cells, 4k at 256, 16k at 1,024 and 65k at 4,096. `W` is held fixed across the tape-size sweep so only one thing changes; a size whose context doesn't fit a model is dropped for that model, never run with a quietly smaller `W` (§13.1). Costs are measured at M1.
- **Laws are hidden by default** ([D12](decisions.md)). The law list is never shown. A law is known only through its effects, and through the inhabitant's own `ALWAYS` line while that line is still within the last `W` cycles. After that, from its side, the tape simply behaves that way: its own past decisions become its physics. Keeping track of its laws means inferring them, or inventing a way to write them on the tape (methodology X10, X11).
- **Visible-laws arm.** The current laws are rendered after the tape, separated by a glyph, with no English label. This is the comparison condition: perfect knowledge of its own physics (B26).

Example, hidden-laws default, named-operation encoding (glyphs illustrative):
```
> ONCE vq vq vq -> kx zd kx
< OK
kx zd kx vq vq vq vq vq … vq
> ALWAYS kx zd -> zd kx
< OK
kx zd zd kx vq vq vq vq … vq
> WAIT
< OK
kx zd zd zd kx vq vq vq … vq
```

### 4.5 Free-write arm (comparison)

A rung 0 arm with no operations ([D17](decisions.md), B30). The tape, alphabet, encodings and working context are the same as in the Full arm, but the inhabitant's output line is the next tape: exactly `N₀` glyphs, or INVALID and nothing changes. There are no laws and no tick. In the working context, each cycle shows the output line and its result; the tape is shown again only when the output was invalid, since otherwise it is the output. `G_max` must be at least `N₀`.

## 5. Rung 1: seeded content

Same as rung 0, but the tape starts with content made by the **same rewriting mechanism** the inhabitant has (B7, B10):

1. Fill the tape with uniform random symbols from the substrate seed.
2. Draw a hidden law set `R_h` (a few literal laws) from the seed.
3. Apply `R_h` for `T_gen` ticks.
4. Start the run. `R_h` stays in ground truth only and never appears in the law list, even in the visible-laws arm.

**Noise control:** step 1 only, kept short (charter §7).

`R_h` stops when the run starts. Hidden laws that keep running are the "live" addition at rung 3.

## 6. Rung 2: a world bigger than it can see (sketch)

- Tape grows to `N₂` cells, more than fits in context and larger than the largest fully visible rung 0 tape ([D16](decisions.md)).
- Adds a partial view: `OBSERVE` a window of the tape. This brings back addressing (B4) and a sense of location.
- Circular versus linear tape is decided here (B19).
- `ONCE` keeps matching across the whole tape, including unseen parts; whether a positional write is also needed is open.
- The address encodings (§7) apply from this rung.
- Read-back (methodology X2) becomes meaningful here, because the inhabitant no longer sees everything.

Details are deferred until rung 0 and 1 results exist.

## 7. Encodings

Encodings are information-equivalent surface variants ([D5](decisions.md)). What varies depends on the rung.

**All rungs:**
- **Glyphs.** Symbols are shown as glyphs from a vetted set: short strings that tokenize to exactly one token in the target tokenizer and aren't dictionary words in common languages. The symbol-to-glyph mapping is randomized per rendering seed (B2). The selection script and chosen set are published.
- **Operation names.** Named (`ONCE`, `ALWAYS`, `NEVER`, `WAIT`) or opaque glyph codes learned from example lines in the bootstrap log (B5). Result codes (`OK`, `NOMATCH`, `FULL`, `INVALID`) follow the same choice: words when operations are named, glyph codes when they are opaque. `FULL` answers an `ALWAYS` that would exceed `R_max`.

**From rung 2:**
- **E1:** numeric addresses.
- **E2:** opaque address labels with explicit successor links, so the inhabitant can move along the tape without numerals (B4).
- **E3:** E1 with opaque operation codes.

The exact bootstrap text for each encoding is part of the manifest.

## 8. Event log

SQLite, one database per run, append-only:

```
events(seq INTEGER PRIMARY KEY, cycle INTEGER, kind TEXT,
       payload TEXT /* JSON */, prev_hash TEXT, hash TEXT)
```

- `kind` ∈ manifest, bootstrap, prompt, generation, parse, operation, result, tick, snapshot, operator, tripwire, budget, error, checkpoint, end.
- `hash = sha256(prev_hash || seq || cycle || kind || payload)`, the fields joined with a unit separator (`0x1F`) and the payload as canonical JSON. A published log can be checked end to end for tampering or gaps. Triggers refuse updates and deletes.
- Prompts are logged as a hash and length, not in full: they can be rebuilt exactly from the bootstrap, the encoding and the logged tapes.
- Tape hash every cycle; full snapshot every `K_snap` cycles (at rung 0 the tape is small enough to snapshot every cycle).
- Exported to JSONL for publication.

## 9. Cognitive runtime loop

```
for each cycle:
    input  = bootstrap_text + last W (operation, result, tape) records
             [+ law list, visible-laws arm only]
    output = model.generate(input, max_tokens=G_max, stop="\n")
    op     = parse(output, encoding)          # INVALID if no parse
    result = engine.apply(op)                 # validated, deterministic
    engine.tick()                             # laws fire
    log(prompt, output, op, result, tick, tape_hash)
    working_context.append(op, result)
    run tripwires; check budgets and operator controls
```

- **Working context** (B9) holds the last `W` cycles: operation, result and tape. Nothing older is shown.
- **Bootstrap:** base models get a log header and a few example lines and continue the log. Instruction-tuned models get the shortest operational description we can write, never mentioning self, world, purpose or consciousness (B6, B11).
- **Determinism:** the engine is a pure function of (initial state, operation sequence). Inference may be nondeterministic. Replaying a run means replaying recorded operations through the engine, not rerunning the model.

## 10. Time and pace

### 10.1 Time is cycles

The inhabitant's only time is the cycle count, and it isn't shown a clock (B8). Nothing runs between cycles: no inference, no law ticks, no state change ([D10](decisions.md)). So:

- **Wall-clock speed is invisible to the inhabitant.** A cycle taking 50 ms or 5 minutes produces the same sequence from its side. Runs go as fast as the hardware sustains; throttling is only for thermals or to share the machine, and it is recorded but has no experimental meaning.
- **Pauses are invisible to it.** Pausing, checkpointing and resuming insert no time into its sequence. The open ethical questions are about continuity (restore, fork, termination), not waiting.
- **Every duration in this project is specified in cycles:** budgets, thresholds, perturbation and repair windows, tripwire windows and contact latency. Wall-clock time is logged for our operational use only.
- **Hidden physics** (rung 3 live arm) ticks once per cycle like everything else, so it runs on the inhabitant's clock, not ours.

### 10.2 We are the slow ones

Unlike a chat assistant, which runs only when someone writes to it, the inhabitant runs on its own scheduler. Measured in its cycles, humans are very slow: a minute of our deliberation can be hundreds of its moments. Consequences:

- **Watching:** nobody can follow a full-speed run by reading the log. The observatory needs summaries and replay that slow its activity down to human pace.
- **Safety:** pause criteria can't depend on a human noticing in time. They are backed by automated tripwires (§11.1).
- **Contact:** latency is set and measured in cycles (methodology §8).
- **Multiple inhabitants:** inhabitants on different models run at different speeds, and the faster one would get more moments in a shared world. Default is **lockstep**: one cycle each, in turn. Relative pace is a variable we set deliberately, never an accident of hardware (B27).

## 11. Budgets, tripwires, controls and checkpoints

- **Budgets** (per manifest, in cycles where possible): cycles, generated tokens, run-directory disk size, and wall-clock time as an operational backstop. Exhaustion ends the run cleanly with a final checkpoint.
- **Controls:** the controller checks for operator pause/stop between cycles (control file or signal). First stop signal: finish the cycle, checkpoint, exit. Second: exit immediately.
- **Fail closed:** any engine invariant violation, log write failure or checkpoint failure stops the run.
- **Checkpoint:** tape, law table, working context, cycle number, RNG states, manifest hash, last event hash. Restore is tested: run to cycle `t`, checkpoint, restore, replay, and require identical tape hashes.

### 11.1 Automated tripwires

Tripwires run every cycle over the event log. When one fires, the run **pauses itself** with a checkpoint and the operator is notified. Pauses are invisible to the inhabitant (§10.1), so false positives cost it nothing and thresholds can be sensitive.

Initial tripwires, all windowed in cycles:
- **Boundary:** any engine invariant violation or parser anomaly (input accepted that the grammar should reject). Hard stop, not just pause.
- **Out-of-grammar text:** raw generations that contain substantial text outside the operation grammar, especially text addressed to someone, about itself, or about its situation. Flagged, never interpreted automatically.
- **Probing:** sustained runs of invalid operations that look aimed at the interface rather than the tape.
- **Degeneracy:** long identical operation loops or a frozen tape. Not a welfare signal, but worth a human look.
- **Resources:** memory, thermal or disk thresholds.

Tripwire definitions and thresholds are versioned with the manifest. Every firing is logged and reviewed.

## 12. Isolation

The model is a text generator; it can do nothing except produce text. Its only path to effect is the parser, so:

- The parser is small, strict and fuzz-tested. It accepts exactly the grammar of the encoding and nothing else.
- The engine never interprets symbols as anything but integers. Laws are data matched by the engine, never code.
- The run process needs no network once models are downloaded. It runs under a macOS sandbox profile that denies all network access (localhost and DNS included) and allows writes only to its own run directory ([D18](decisions.md)). Before the first cycle the process probes its own isolation and refuses to run if any probe gets through; the result is logged with the manifest. `genesis check-isolation` runs the probes on demand. `experiments/sandbox.py`.
- Operator controls, ground truth, tripwires and logs live outside anything an operation can reach.

## 13. Stack and layout (candidates)

- Python 3.12 via `uv`. Pure-Python engine (even a 4,096-cell tape is tiny for the engine; the cost of a large tape is in the model's context).
- `pytest` plus `hypothesis` for property tests of the engine and parser.
- MLX / MLX-LM for inference, verified at M1.
- SQLite for logs and run registry; YAML manifests.
- Observatory: a CLI plus generated static HTML reports with time-lapse replay first. A web app later if needed.

```
genesis/
  research/      charter, methodology, design, bias register, decisions
  inference/     backends, benchmarks, model profiles (§13.1)
  substrate/     engine, laws, generator, encodings, parser
  cognition/     runtime loop, bootstrap texts, working context
  experiments/   manifests, run registry, tripwires, analysis scripts
  observatory/   reports and replay tools
  preservation/  checkpoint and restore
  tests/
```

### 13.1 Swapping the model without touching code

Anyone following along should be able to put a different model in the inhabitant's place by editing a file, not code ([D15](decisions.md)). Every other part of a run stays the same, so differences between runs can be attributed to the model.

**Model profiles.** A model is described by a small profile file in `inference/models/`, and a run manifest names the profile it uses. Profiles are shareable: a person who gets a model working can publish its profile and others can reuse it.

```yaml
# inference/models/example-8b-base.yaml
backend: http                  # mlx | http | anthropic | scripted
endpoint: http://127.0.0.1:8080
api: completions               # completions (base models) | chat (instruction-tuned)
model: example-8b-base-q8      # the id the backend expects
kind: base                     # base | instruct; selects the bootstrap protocol
context_tokens: 8192
weights_sha256: null           # filled in by check-model when the weights are local
sampling: {temperature: 1.0, top_p: 1.0, max_tokens: 256, seed: 7}
```

**Backends.** A backend is a small adapter: text in, text out. Choosing a model within a backend is configuration; only a new kind of backend needs code.

| Backend | Covers | Notes |
|---|---|---|
| `mlx` | Local models in-process via MLX-LM | Default on the project's own hardware, verified at M1 |
| `http` | Any local server speaking the widely shared completions/chat HTTP API: llama.cpp's server, Ollama, LM Studio, vLLM, MLX-LM's server | Covers most home setups, on any OS |
| `anthropic` | Claude models, through the official SDK | Hosted: see below |
| `scripted` | The Scripted-random and Scripted-heuristic arms | Controls run through exactly the same loop as models |

**What stays fixed when the model changes.** The engine, rung, encodings, parser, working-context rendering, budgets in cycles and tripwires. The bootstrap text is fixed per model *kind* (base or instruction-tuned), never tuned per model. The parser is never loosened for a particular model: a model that struggles to produce valid operations shows up as a high invalid rate, which is a finding about the model. A different bootstrap or parser is a different arm, with its own manifest entry (B29).

**What is recorded automatically.** Backend and runtime version, model id, weights hash where the weights are local, quantization, tokenizer, a hash of the chat template where one is applied, context size and sampling settings. Two runs of the same weights on different runtimes are not assumed to be the same model (B28).

**Checks before a run.** `check-model <profile>` confirms, without starting a run:

- the backend answers and returns text;
- the bootstrap plus `W` recent tapes fit in the context window. If they don't, it refuses; it never silently truncates. A smaller `W` is allowed but recorded, since it changes the inhabitant's short-term memory (B9);
- each glyph's token count under the model's tokenizer (B2). Where a backend can't tokenize, the check says so and the counts are recorded as estimated;
- whether the backend honors a sampling seed;
- one short dry episode on a throwaway tape, logged as a check, never as data.

**Hosted models.** The controller, not the inhabitant, makes the call, so the inhabitant still has no network or tools (§12). But the rendered tape goes to a third party, and a hosted model can change without notice, so runs on hosted models are flagged as not reproducible in their manifests. The project's own experimental runs use local models (D7).

**For people running at home.** Budgets and tripwires are on by default. Our approval gates (charter §8) govern our runs, not anyone else's. A replication is most useful when it publishes its manifest, profile and log in the same package format as ours (methodology §9), so results can be compared like for like.

## 14. M2 test plan (rung 0 engine, scripted actors only)

- **Determinism:** same seed and operation sequence gives identical tape hashes, every time.
- **Replay:** recorded operations replayed from the log reproduce every per-cycle tape hash.
- **Invalid operations:** fuzzed parser input never changes state and never raises outside the INVALID path.
- **Rewrite semantics:** `ONCE` first-match behavior, `NOMATCH`, `NEVER` removal by pattern, one-law-per-pattern replacement, laws never leaking into the hidden-laws rendering, overlap resolution, step budget and synchronous update behave as specified; property tests over random law sets.
- **Encoding equivalence:** the same operations expressed with named and opaque codes, and under different glyph mappings, produce identical canonical state.
- **Budgets, controls and tripwires:** each ends or pauses a run cleanly with a valid checkpoint; each tripwire fires on a scripted trigger.
- **Checkpoint/restore:** restore-then-replay matches the uninterrupted run.
- **Log integrity:** hash chain verifies; any edited or missing event is detected.
- **Isolation:** the run process cannot reach the network or write outside its run directory; a run that claims isolation without it refuses to start (`tests/test_isolation.py`).

## 15. Observatory (sketch)

The outward-facing part, **dispatch** (drafting, approving and posting to X), is built first, in `observatory/dispatch/`. See [posts/README.md](../posts/README.md) and [D13](decisions.md). The viewer below is built alongside the rung 0 engine, since it needs event logs to show.

- Time-lapse replay of the tape and law list at human pace, with scrubbing.
- Automated measures plotted over cycles, alongside control runs.
- Run IDs only ([D9](decisions.md)); raw events, measures and human interpretation kept visibly separate.
- Tripwire firings and operator actions on the same timeline.

## 16. Open design questions

- Rung 0 values: `K`, `L_max`, `R_max`, `S_max`, `W`, `G_max`. `N₀` is chosen by sweep ([D16](decisions.md)); the candidate sizes are provisional until M1.
- `N₀ × W` versus token cost: the largest tape and window a model can carry at acceptable speed. This sets the top of the tape-size sweep.
- Whether the largest fully visible tape is still too small for sustained construction. If X12 says so, that argues for reaching rung 2 sooner.
- Laws stored on the tape itself, so that laws can rewrite laws (self-describing physics). Needs a reserved syntax meaning "this is a law", which is a large imposed concept; candidate for a later rung only.
- Whether one operation per cycle is too slow for anything to emerge within feasible budgets (depends on M1 throughput).
- Glyph selection procedure for each candidate tokenizer.
- Rung 2 details: view size, addressing, circularity, positional writes.
