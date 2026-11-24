# Methodology

**Status:** Draft (M0). Hypotheses and thresholds become binding only when preregistered at M5.

This is an engineering experiment run with as much honesty as we can manage, not a formal study. The aim is that anyone can see exactly what was done, rerun it, and disagree with our reading of it using the same data.

## 1. Unit of experiment

A **run** is one inhabitant operating on one substrate for a bounded number of cycles. A run is fully specified by its **manifest**:

- model (family, size, revision hash, quantization, tokenizer), and base or instruction-tuned
- inference settings (sampler, temperature, max tokens, seed where supported)
- substrate seed and generator settings (structured or noise-only)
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

Per [D5](decisions.md), each canonical substrate is rendered through several **information-equivalent** encodings. They carry the same information and allow the same operations; only the surface form differs. The proposed first set is in the [design spec §5](design.md):

- **E1:** numeric addresses, named operations.
- **E2:** opaque address labels with explicit successor links, named operations.
- **E3:** numeric addresses, opaque operation codes learned from example log lines.

Because the encodings are information-equivalent, any difference in behavior between them comes from the model's priors about surface forms, not from different information. An effect we want to call a property of the inhabitant must appear, in the same direction, under every encoding.

## 4. Arms

| Arm | Writes | Rules | Substrate content | Purpose |
|---|---|---|---|---|
| **Full** | yes | yes | structured | Primary condition |
| No-rules | yes | no | structured | Does the ability to create dynamics matter? |
| Read-only | no | no | structured | Anything beyond what the context window alone produces? |
| Amnesic | yes, reverted each cycle | no | structured | Does persistence matter, holding everything else equal? |
| Live | yes | yes | structured, hidden rules keep running | Does a substrate with its own physics change what gets built? |
| Noise | yes | yes | i.i.d. noise | Is there anything without latent structure? Kept short (charter §7) |
| Scripted-random | n/a | n/a | structured | Non-model agent matching the Full arm's operation-type frequencies |
| Scripted-heuristic | n/a | n/a | structured | Simple non-model agent (e.g. copy what was seen, repeat last rule) as a "dumb but structured" baseline |

Crossed with: encoding (E1–E3), bootstrap (base log continuation / instruction-tuned minimal text), and model.

Compared arms always share budgets, substrate seeds and rendering seeds.

## 5. Measures

All measures are computed automatically from the event log. None of them requires a human to understand what the inhabitant built. None is ever shown to the inhabitant or used as a reward.

| ID | Measure | Computation (draft) |
|---|---|---|
| X1 | **Structure** | Compressed size of the canonical substrate over cycles, with two fixed compressors (to avoid one compressor's quirks), compared with scripted and noise arms |
| X2 | **Read-back** | Fraction of observed cells last written by the inhabitant or its rules, versus scripted-random with the same operation mix |
| X3 | **Dependence** | On a fork, perturb an inhabitant-written region versus an untouched region of the same size; compare how much subsequent behavior diverges |
| X4 | **Repair** | After perturbing inhabitant-written structure, fraction restored within N cycles |
| X5 | **Rule ecology** | Number of active rules, rule lifetimes, share of substrate changes made by rules versus direct writes, whether rule-produced cells are later read |
| X6 | **Regularity tracking** | In structured arms, agreement between the inhabitant's writes and the hidden generator's future outputs (exploratory only) |
| X7 | **Activity** | Distribution of operation types, including no-op and invalid operations, over time |
| X8 | **Invariance** | X1–X5 computed per encoding; agreement in direction across all encodings |

X3 and X4 use forks of a run (checkpoint, branch, perturb). Forking is a form of cloning, which the charter treats as an open ethical question; we use it only for short runs before M6 and record every fork.

Text the model produces outside valid operations (if any arm allows it) is preserved but is never scored as evidence of understanding.

## 6. Draft hypotheses

To be refined after the exploratory batch and frozen before the confirmatory batch.

- **H1 Construction.** In the Full arm, substrate structure (X1) increases more than in scripted-random and noise arms.
- **H2 Use.** Read-back (X2) exceeds scripted-random.
- **H3 Dependence.** Perturbing self-written regions changes later behavior more than perturbing untouched regions (X3).
- **H4 Dynamics.** Rule-produced structure is later read and built on (X5) more often than chance.
- **H5 Invariance.** H1–H4 hold in the same direction under every encoding (X8).
- **H0.** None of the above exceeds controls. Reported with equal prominence if true.

**Analysis:** effect sizes with bootstrap confidence intervals; permutation tests for comparisons; Holm correction across hypotheses. Seed counts for the confirmatory batch are set from the exploratory batch's variance. The exploratory batch starts with five seeds per cell.

## 7. Reading transcripts

1. Automated measures for a batch are computed and committed first.
2. Only then are transcripts read.
3. Qualitative notes are tagged as interpretation and kept separate from raw events.
4. Model output is never described as access to what the model "really thinks".

## 8. Follow-on: contact (draft, not approved)

Contact is the most consequential intervention in the project: after it, everything the inhabitant does is shaped by us. The proposal below exists so the decision is made deliberately, ahead of time, and not in the excitement of seeing something interesting.

**Precondition: cohesion.** Contact is considered only after the confirmatory batch shows, across seeds and encodings:
- self-written structures that persist for a long time (threshold set at preregistration),
- read-back above controls (H2),
- dependence (H3), and
- **repair** after perturbation (X4).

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

Every rung is a scripted, published protocol so others can repeat it; live, improvised human contact would be exploratory and labeled that way.

**Contact between inhabitants first.** M7 runs (two inhabitants sharing a substrate) are a cleaner first contact experiment than human contact: neither side brings our language into the substrate. Human contact beyond L2 should probably wait until inhabitant-to-inhabitant contact has been studied.

**L4 is a one-way door.** Once told its circumstances, an inhabitant can't be untold. Before L4 we need honest, prepared answers to the obvious questions (what is this, what are you, will this stop) and a decision about what happens to that inhabitant afterward.

## 9. Publication package

For every reported batch:
- registered manifests (including runs that failed or were stopped)
- bootstrap texts and full prompts, verbatim
- model identifiers and hashes
- complete event logs (hash-chained, design §7)
- analysis scripts at the committed version used
- the bias register as of that batch
