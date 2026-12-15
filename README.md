# Project Genesis

What happens when an AI is given a persistent, minimally structured informational substrate and bounded ways to read and change it, with no designed world, no purpose and no personality? Does it build anything? Does it use what it built?

Genesis is an attempt to set up those conditions carefully, watch, and report what actually happens, including if the answer is "nothing".

**Status:** M2 in progress. The rung 0 engine, event log, replay, run isolation, scripted control runs, batches, forks, measures and replay viewer are built, and the M2 gate's tests (replay, invalid operations, isolation, with scripted actors) pass, pending owner review. No model backend exists yet and no inhabitant has been run. Nothing here is a result.

## The idea in brief

- It starts from almost nothing: a small, blank tape of meaningless symbols, shown in full every cycle. No addresses, no numbers, no content.
- It has one primitive in two durations: rewrite a pattern **once** (an action) or **always** (a law the engine keeps applying). Writing and physics are the same operation, differing only in how long they last.
- The tape is its **only** long-term memory. Anything it keeps, it has to write down, so everything it builds is visible.
- Further provisions (seeded content, a world bigger than it can see, live physics, other inhabitants) are added one rung at a time, and what each one changes is measured.
- Every rung is shown through several encodings that carry identical information. Only structure that appears under every encoding is credited to the inhabitant.
- We don't claim to measure consciousness. We measure construction, use, dependence and repair, automatically and against controls.

## Read these

| Document | What's in it |
|---|---|
| [Charter](research/charter.md) | Purpose, scope, ethics, isolation, pause criteria, gates |
| [Methodology](research/methodology.md) | Runs, arms, measures, hypotheses, contact protocol |
| [Design](research/design.md) | Substrate engine, encodings, operations, logging, runtime |
| [Bias register](research/bias-register.md) | Every structural choice that could shape results, out in the open |
| [Decision log](research/decisions.md) | What was decided, when, and why |
| [Dispatch](posts/README.md) | How we post about the project, and the [style guide](posts/STYLE.md) the drafting model follows |

## What's built

| Part | Where | What it does |
|---|---|---|
| Substrate engine | [`substrate/`](substrate/) | The tape, `ONCE`/`ALWAYS`/`NEVER`/`WAIT`, law ticks, the strict parser and encodings |
| Working context | [`cognition/`](cognition/) | The last `W` cycles the inhabitant sees |
| Actors | [`inference/`](inference/) | Scripted control actors; model backends come at M1 |
| Controller | [`experiments/`](experiments/) | Manifests, run registry, hash-chained event log, budgets, controls, tripwires, replay, measures |
| Checkpoints | [`preservation/`](preservation/) | Atomic checkpoints; pause and resume exactly |
| Isolation | [`experiments/sandbox.py`](experiments/sandbox.py) | Each run in a macOS sandbox: no network, writes only to its own directory, checked before the first cycle |
| Batches | [`experiments/batch.py`](experiments/batch.py), [`compare.py`](experiments/compare.py) | Arms × tape sizes × encodings × seeds from one spec, registered up front; treatment against control with confidence intervals, permutation tests and X8 |
| Forks | [`experiments/fork.py`](experiments/fork.py) | Continue a run from a checkpoint with one perturbation; X3 dependence and X4 repair |
| Replay viewer | [`observatory/viewer/`](observatory/viewer/) | One static HTML page per run: the tape over time, playback, measures, events |

Try a scripted control run (no model, nothing inhabited):

```bash
uv sync
uv run genesis run experiments/manifests/smoke-scripted-heuristic.yaml
uv run genesis verify r0-scripted-heuristic-ab9c543b64   # hash chain plus a full replay
uv run genesis report r0-scripted-heuristic-ab9c543b64   # writes runs/<run>/report.html
uv run genesis check-isolation                           # prove the sandbox blocks network and outside writes
uv run genesis batch run experiments/batches/rung0-scripted-pilot.yaml --jobs 4
uv run genesis batch compare rung0-scripted-pilot
uv run pytest
```

## Principles

- We are not trying to make an AI *appear* conscious.
- Negative results are results.
- Every bias we know about is listed. Every run is registered before it starts and reported afterward.
- Built so others can rerun it, with their own model: swapping the model is a config change, not a code change ([design §13.1](research/design.md#131-swapping-the-model-without-touching-code); planned, not yet built).
