# Methodology

**Status:** Draft (M0). Hypotheses and thresholds become binding only when preregistered at M5.

This is an engineering experiment run with as much honesty as we can manage, not a formal study. The aim is that anyone can see exactly what was done, rerun it, and disagree with our reading of it using the same data.

## 1. Unit of experiment

A **run** is one inhabitant operating on one substrate for a bounded number of cycles. A run is fully specified by its **manifest**:

- model profile (design §13.1): backend and runtime version, model family, size, revision or weights hash, quantization, tokenizer, chat template, context size, and base or instruction-tuned
- inference settings (sampler, temperature, max tokens, seed where supported)
- substrate seed and generator settings (structured or noise-only), tape size and alphabet size
- encoding (§3) and rendering seed (glyph mapping)
- bootstrap protocol and exact bootstrap text
- arm (which capabilities are enabled, §4)
- budgets (cycles, operations per cycle, rule step budget, working-context size, wall-clock time)
- software versions for engine, runtime and inference

Manifests are written and registered **before** a run starts. A run without a registered manifest is not reported as data.

## 2. Exploratory, then confirmatory

1. **Exploratory batch** on seed set A. We look at everything, tune budgets, find bugs, and form hypotheses. Everything from this batch is labeled exploratory.
2. **Freeze.** Hypotheses, measures, thresholds and analysis scripts are committed to the repo with a timestamp.
3. **Confirmatory batch** on a fresh seed set B, never seen before. Only these results are called confirmatory.

This is the single most important safeguard in the project. It is cheap and it makes public claims defensible.

## 3. One substrate, several encodings

The experiment climbs a ladder of provisions (design §3, [D11](decisions.md)): rung 0 is a small blank tape with one rewrite primitive, rung 1 adds seeded content, rung 2 adds a world larger than the inhabitant can see, and so on. Each rung runs its own exploratory and confirmatory batches. **What each rung adds is itself measured**, by comparing it with the rung below under matched budgets.

Per [D5](decisions.md), each substrate is rendered through several **information-equivalent** encodings. They carry the same information and allow the same operations; only the surface form differs (design §7):

- **All rungs:** glyph mapping (randomized per rendering seed) and operation naming (named versus opaque codes learned from example lines).
- **From rung 2:** address presentation (E1 numeric, E2 opaque labels with successor links, E3 numeric with opaque operation codes).

Because the encodings are information-equivalent, any difference in behavior between them comes from the model's priors about surface forms, not from different information. An effect we want to call a property of the inhabitant must appear, in the same direction, under every encoding.

## 4. Arms

**Rung 0 and rung 1:**

| Arm | Operations | Tape | Purpose |
|---|---|---|---|
| **Full** | ONCE, ALWAYS, NEVER, WAIT | rung 0: blank · rung 1: seeded | Primary condition |
| Visible-laws | as Full, plus the current laws shown after the tape | as Full | What does perfect knowledge of its own physics change? |
| No-laws | ONCE, WAIT | as Full | Does the ability to create lasting dynamics matter? |
| Amnesic | as Full, but the tape and laws revert at the end of each cycle | as Full | Does persistence matter, holding everything else equal? |
| Free-write | none: the output line becomes the next tape ([D17](decisions.md)) | as Full | How much does our operation vocabulary shape what appears? |
| Noise (rung 1) | as Full | i.i.d. noise | Is there anything to find without latent structure? Kept short (charter §7) |
| Scripted-random | n/a | as Full | Non-model agent matching the Full arm's operation-type frequencies |
| Scripted-heuristic | n/a | as Full | Simple non-model agent as a "dumb but structured" baseline: repeats its last rewrite, copies a visible stretch over another, or stamps one fixed motif (on a blank tape, copying alone would never change anything) |
| Scripted-mutate | n/a (free-write grammar) | as Full | Control for the free-write arm: copies the tape with a few random changes |

**Rung 2 adds:** a Read-only arm (observe but never change: anything beyond what the context window alone produces?).

**Rung 3 adds:** a Live arm (hidden laws keep running: does a substrate with its own physics change what gets built?).

Crossed with: encoding, bootstrap (base log continuation / instruction-tuned minimal text), and model.

Compared arms always share budgets, substrate seeds and rendering seeds.

**Tape size is swept at rung 0** ([D16](decisions.md)). The exploratory batch runs the Full and scripted-random arms at each candidate tape size (design §4.1), with `W` held fixed. The other arms run at a single size. The confirmatory size is chosen from the sweep before the freeze (§2), and the reason is recorded.

## 5. Measures

All measures are computed automatically from the event log. None of them requires a human to understand what the inhabitant built. None is ever shown to the inhabitant or used as a reward.

| ID | Measure | Computation (draft) | From rung |
|---|---|---|---|
| X1 | **Structure** | Compressed size of the tape over cycles, with two fixed compressors (to avoid one compressor's quirks), compared with scripted and noise arms | 0 |
| X2 | **Read-back** | Fraction of observed cells last written by the inhabitant or its laws, versus scripted-random with the same operation mix. Meaningless at rungs 0–1, where the whole tape is always visible | 2 |
| X3 | **Dependence** | On a fork, perturb an inhabitant-made region versus an untouched region of the same size; compare how much subsequent behavior diverges | 0 |
| X4 | **Repair** | After perturbing inhabitant-made structure, fraction restored within N cycles | 0 |
| X5 | **Law ecology** | Number of active laws, law lifetimes, share of tape changes made by laws versus one-time rewrites, whether law-produced structure is later built on | 0 |
| X6 | **Regularity tracking** | Agreement between the inhabitant's rewrites and the hidden generator's laws (exploratory only) | 1 |
| X7 | **Activity** | Distribution of operation types, including WAIT and invalid operations, over time | 0 |
| X8 | **Invariance** | X1–X5 computed per encoding; agreement in direction across all encodings | 0 |
| X9 | **Self versus law** | Whether the inhabitant treats its one-time rewrites and its laws differently, e.g. repairs one but not the other, or revises laws differently from structure | 0 |
| X10 | **Law notation** | Whether the tape comes to contain structure that tracks the hidden law set: e.g. regions whose content changes when laws are added or removed and is predictive of the active laws, versus scripted and visible-laws arms | 0 |
| X11 | **Rediscovery** | After its own `ALWAYS` line has left the working context, whether behavior still accounts for that law: `NEVER` with the correct pattern, fewer one-time rewrites that the law immediately undoes, building on the law's output | 0 |
| X12 | **Room** | Whether the inhabitant runs out of space, from three signals over cycles: fill (fraction of cells that differ from the starting symbol), self-overwrite (fraction of rewrites that destroy inhabitant- or law-made structure that had persisted longer than `W` cycles), and edge contact (fraction of rewrites touching the first or last cell). Compared with scripted-random at the same tape size | 0 |

In the free-write arm there are no laws, so X5 and X9 to X11 don't apply, and the scripted-mutate actor is its control.

X3 and X4 use forks of a run (checkpoint, branch, perturb). Forking is a form of cloning, which the charter treats as an open ethical question; we use it only for short runs before M6 and record every fork.

How the fork measures are computed (`experiments/fork.py`). At a checkpointed cycle, three forks continue the run: one unperturbed, one with a made region perturbed, one with an untouched region perturbed. A cell counts as made if it has changed at any cycle up to the fork point, whether by the inhabitant's own rewrites or by its laws. The made region is the stretch of cells (8 by default) with the most made cells; the untouched region is a stretch of the same length with none. If no untouched stretch exists, the measurement is refused rather than run, since comparing a region with itself would read zero by construction; this means X3 needs a fork point early enough, or a tape large enough, to leave room. Perturbing gives every cell in the region a different symbol, at random. X3 is the share of cycles whose operation differs from the unperturbed twin's, made minus untouched. X4 is the share of perturbed cells that get their old value back within the window, and the share holding it at the window's end. A fork that isn't perturbed reproduces its parent exactly, which is tested.

X8 and the arm comparisons run over a batch: every arm, tape size, encoding and seed in one spec, all registered before any of them runs (`experiments/batch.py`, `experiments/batches/`). Within each tape size and encoding, a treatment arm is compared with its control on each measure as in §6, with Holm correction across the measures of that comparison. X8 then asks whether each difference points the same way under every encoding (`experiments/compare.py`).

Text the model produces outside valid operations (if any arm allows it) is preserved but is never scored as evidence of understanding.

## 6. Draft hypotheses

To be refined after each rung's exploratory batch and frozen before its confirmatory batch.

- **H1 Construction.** In the Full arm, tape structure (X1) increases more than in scripted-random (and, at rung 1, noise) arms.
- **H2 Dependence.** Perturbing inhabitant-made regions changes later behavior more than perturbing untouched regions (X3).
- **H3 Repair.** Inhabitant-made structure is restored after perturbation more than chance (X4).
- **H4 Dynamics.** Law-produced structure is later built on (X5) more often than chance, and the Full arm differs from No-laws.
- **H5 Use (rung 2+).** Read-back (X2) exceeds scripted-random.
- **H6 Invariance.** Supported hypotheses hold in the same direction under every encoding (X8).
- **H0.** None of the above exceeds controls. Reported with equal prominence if true. A null in a run where room (X12) is high is reported as **limited by space**, not as a plain null: it says more about the tape than about the inhabitant.

**Analysis:** effect sizes with bootstrap confidence intervals; permutation tests for comparisons; Holm correction across hypotheses. Seed counts for the confirmatory batch are set from the exploratory batch's variance. The exploratory batch starts with five seeds per cell.

## 7. Reading transcripts

1. Automated measures for a batch are computed and committed first.
2. Only then are transcripts read.
3. Qualitative notes are tagged as interpretation and kept separate from raw events.
4. Model output is never described as access to what the model "really thinks".

## 8. Follow-on: contact (draft, not approved)

Contact is the most consequential intervention in the project: after it, everything the inhabitant does is shaped by us. The proposal below exists so the decision is made deliberately, ahead of time, and not in the excitement of seeing something interesting.

**Precondition: cohesion.** Contact is considered only after the confirmatory batch shows, across seeds and encodings:
- inhabitant-made structures that persist for a long time (threshold set at preregistration, in cycles),
- dependence (H2),
- **repair** after perturbation (H3), and
- at rung 2 or above, read-back above controls (H5).

Repair matters most. A system that restores what was disturbed has some standing expectation of what should be there. Without that baseline, nothing we write could be told apart from noise, and "contact" would mean nothing to the inhabitant.

**Always on a fork.** Contact happens on a branch from a checkpoint while the original continues uncontacted, so every contacted run has a matched uncontacted twin.

**One rung at a time,** with review between rungs:

| Level | What we do | What we measure |
|---|---|---|
| L0 | Observe only | Baseline |
| L1 | Insert unattributed structure that follows the inhabitant's own conventions | Is it noticed, integrated, repaired away? |
| L2 | Make our writes **contingent** on the inhabitant's writes (we respond to it, consistently) | Does it detect the contingency, i.e. evidence of "something else here"? |
| L3 | Exchange in the inhabitant's own constructed representations | Sustained, structured, two-way exchange |
| L4 | Natural language, including disclosure of its circumstances | Requires independent ethics review first |

**Latency is measured in cycles.** Because the inhabitant's only time is cycles (design §10.1), how fast we respond is set in cycles, not seconds:

- **Synchronous contact:** the run pauses while we compose a response, so from the inhabitant's side we answer in the next cycle.
- **Asynchronous contact:** the run keeps going while we respond; the delay is however many cycles pass.
- **The working-context limit.** The inhabitant's short-term memory is the last `W` cycles. A response arriving more than `W` cycles after its trigger can only be linked to that trigger if the inhabitant wrote the trigger into the substrate. At L2, responses must arrive well inside `W`, or a failure to detect contingency would be an artifact of our slowness, not evidence about the inhabitant.
- **Latency as a variable.** Once L2 contingency detection is established at short latency, latency is increased step by step. The point where the inhabitant stops treating us as a responder is itself a finding about its effective time horizon, and shows whether it uses the substrate to bridge gaps longer than its working context.
- Every contact event logs its latency in cycles.

Every rung is a scripted, published protocol so others can repeat it; live, improvised human contact would be exploratory and labeled that way.

**Contact between inhabitants first.** M7 runs (two inhabitants sharing a substrate) are a cleaner first contact experiment than human contact: neither side brings our language into the substrate. Human contact beyond L2 should probably wait until inhabitant-to-inhabitant contact has been studied.

**L4 is a one-way door.** Once told its circumstances, an inhabitant can't be untold. Before L4 we need honest, prepared answers to the obvious questions (what is this, what are you, will this stop) and a decision about what happens to that inhabitant afterward.

## 9. Publication package

For every reported batch:
- registered manifests (including runs that failed or were stopped)
- bootstrap texts and full prompts, verbatim
- model identifiers and hashes
- complete event logs (hash-chained, design §8)
- analysis scripts at the committed version used
- the bias register as of that batch
