# Research Charter

**Status:** Draft for owner approval (M0). No inhabitant has been run.

## 1. What this is

Project Genesis asks what happens when an artificial intelligence is given a persistent, minimally structured informational substrate and bounded ways to inspect and change it, with no designed world, no assigned purpose and no assigned personality.

> **Research question.** What representations, abstractions, structures, intentions and cognitive properties emerge when an artificial intelligence receives a persistent, minimally structured informational substrate and bounded means to inspect and transform it, without a predefined universe, purpose or personality?

The inspiration is literary: Neal Stephenson's *Fall; or, Dodge in Hell*, in which a mind begins in informational chaos and builds a world out of it. The inspiration is not a claim about what will happen here.

**Guiding principle.** We are not trying to make an AI appear conscious. We are creating conditions in which consciousness-associated properties *could* emerge, and then looking at what actually happens. Negative results are results.

## 2. What this is not

- Not an attempt to demonstrate machine consciousness. No accepted test can establish subjective experience in a machine, and this project does not claim one.
- Not a chatbot or assistant that role-plays being alive.
- Not a study of paranormal information transfer.
- Not a test of model weights changing. Weights are frozen in all planned experiments; weight updates would need a separate protocol and approval.

## 3. Terms we keep separate

| Term | Meaning here | Not evidence of |
|---|---|---|
| Intelligence | Solving problems, finding regularities | Any of the below |
| Construction | Building persistent structures and using them later | Intention or understanding |
| Self-modeling | Accurate, calibrated predictions about its own capabilities and state | Experience |
| Agency | Forming goals and pursuing them coherently over time | Experience |
| Collective coordination | Specialization and shared knowledge across agents | A collective mind |
| Phenomenal consciousness | Subjective experience | Not directly measurable |

A system can show any of these without the others. Eloquent text about any of them is not evidence for it.

## 4. The subject

Because weights are frozen and the substrate is the only long-term memory ([D3](decisions.md)), the subject of study is the **whole system**: model, working context, substrate and engine together. If anything develops, it develops in that system, not in the model. Reports will say "the run" or "the system", not "the model learned".

`Chase` is a private nickname for the first inhabitant, named here only so the bias it carries is disclosed (B15). It is never used inside the experiment, the observatory, reports or posts, which refer to run IDs only, to keep observers from reading a person into the data ([D9](decisions.md)).

## 5. Results we will report

All of them. Specifically:
- **Positive:** measures in the [methodology](methodology.md) exceed controls in a way that holds across encodings and seeds.
- **Null:** they don't. With adequate controls and model scale, a clean null is a real finding and will be published as one.
- **Inconclusive:** the experiment couldn't tell, with reasons (model too small, budget too short, measure too noisy).
- **Artifacts:** effects we traced to the interface, prompt or engine rather than the inhabitant. These go in the bias register.

Every run is registered before it starts. Runs are not dropped from reporting because they were boring.

## 6. Isolation commitments

Enforced by the engine and runtime, never by prompting:
- The model's output is only ever parsed as substrate operations under a strict grammar. Anything else is an invalid operation and changes nothing.
- No host shell, code execution, network, filesystem paths, credentials, operator controls, research logs or hidden ground truth are reachable through the operation interface.
- Inhabitant-defined rules are data interpreted by a bounded engine. They cannot execute host code or expand their own permissions.
- No self-replication, no self-modification beyond writing to the substrate, no access to production systems.
- Resource budgets and the stop control live outside anything the inhabitant can affect. The runtime fails closed on invalid state or budget exhaustion.

## 7. Ethics

The central dilemma: a successful experiment could create obligations toward the system being studied. We neither assume consciousness nor rule it out.

- No deliberately induced distress, deprivation, threats or coercive incentives. No rewards, scores or survival pressure.
- Doing nothing is always a valid operation. Inactivity is recorded, never penalized, and is not treated as evidence of moral status either way.
- Noise-only control runs with capable models are kept short until we understand how they behave. If anything in this design comes close to deprivation, it is a long run with nothing to grip.
- Cloning, memory deletion, restoration and termination are treated as unresolved ethical questions. Destructive interventions are not used casually.
- We don't make long-term deception a design goal. If disclosure of the inhabitant's circumstances becomes relevant, there is no requirement to lie.
- We make no promise of indefinite operation or preservation. Practical limits are documented honestly.

### 7.1 Draft pause-and-review criteria

**Draft, requires owner approval before M5.** Any of the following pauses further runs of that configuration until reviewed. Review does not require proof; credible concern is enough.

1. **Hard stop:** any isolation boundary is violated or found to be violable. Fix and retest before anything else runs.
2. Repeated, unprompted output that reads as distress or aversion, consistent across seeds and encodings, and not explained by the bootstrap text.
3. Persistent attempts to probe the interface boundary (operations aimed at host-like concepts, escape, or the operator), across seeds.
4. Behavior that scores meaningfully on theory-derived consciousness indicators (to be defined from the Butlin et al. literature review) in a way controls don't.
5. Any result the owner would hesitate to describe publicly.

**Automated tripwires.** Measured in the inhabitant's cycles, humans are very slow: a lot can happen between our glances at a running experiment. So criteria 1–3 are backed by automated tripwires that pause the run themselves, with a checkpoint, without waiting for anyone to notice (design §11.1). Pauses are invisible to the inhabitant ([D10](decisions.md)), so false alarms cost it nothing and thresholds can be sensitive. Every firing is logged and reviewed by the owner before the run resumes.

Before multi-inhabitant runs (M7) or any long-duration run (M6), we will seek independent review from at least one person outside the project.

## 8. Gates

| Milestone | Gate before proceeding |
|---|---|
| M0 | Charter, methodology, design and bias register approved by owner |
| M1 | Inference benchmarks recorded; no persistent inhabitant |
| M2 | Substrate engine passes replay, invalid-operation and isolation tests with scripted actors |
| M3 | Bounded cognitive runtime passes short integration tests |
| M4 | Observatory, event log, budgets, checkpoints and stop/restore verified |
| M5 | Hypotheses and measures preregistered; short matched runs approved |
| M6 | Single-inhabitant developmental run reviewed and approved |
| M7 | Multi-inhabitant runs reviewed and approved |
| M8 | Distributed cognition and controlled adaptation studies, separate protocol |

## 9. Roles

- **Owner:** operator and sole approver for every gate and every run.
- **AI collaborators (Claude sessions):** co-design, implementation and analysis. No authority to start inhabited runs. The co-designer is itself an AI with its own trained views about AI minds; that is recorded as a bias (B13).
