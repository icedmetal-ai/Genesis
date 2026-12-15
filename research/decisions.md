# Decision Log

Decisions that shape the experiment, in the order they were made. Each entry records what was decided, why, and what it rules out. Superseded decisions stay in the log and are marked as superseded; nothing is deleted.

Open questions live at the bottom until they are decided.

---

## D1 — Independence from other infrastructure
**Date:** 2026-11-24 · **Status:** accepted

Genesis runs on the owner's Mac Studio and shares no infrastructure, credentials, accounts or data with any of the owner's other businesses or production systems.

## D2 — Substrate first, not a designed world
**Date:** 2026-11-24 · **Status:** accepted · **Supersedes:** the world-engine design in handoff revision 1

We provide a minimal informational substrate and bounded ways to inspect and transform it. We do not design a world for the inhabitant to explore. The inhabitant may construct its own representations, structures and dynamics. A predefined spatial world may be used later as a comparison condition only.

**Why:** In a designed world, the most the inhabitant can do is learn rules we wrote. In a substrate it can build things, which is the property we care about.

**Rules out:** spatial engines, bodies, objects, quests and rewards in the primary experiment.

## D3 — The substrate is the only long-term memory
**Date:** 2026-11-24 · **Status:** accepted

The inhabitant has a bounded working context (a rolling window of recent operations and results). Anything it keeps beyond that window must be written into the substrate. There is no separate memory store, embedding index or summarizer in the primary experiment.

**Why:**
- A hand-designed memory system would shape the inhabitant's apparent personality more than the model does, and that influence would be hard to see.
- With the substrate as memory, everything the inhabitant keeps is visible in raw state.
- "Does it read back what it wrote and use it?" becomes a direct, cheap measurement of construction.

**Consequence:** the inhabitant's mind and world share one medium. The subject of study is the whole system (model + working context + substrate + engine), not the model alone. Frozen weights mean the model itself never changes.

A conventional memory-store condition may be added later as a comparison.

## D4 — Inhabitant-defined rules, stored as data
**Date:** 2026-11-24 · **Status:** accepted in principle; mechanism details open (see design spec)

The inhabitant can define rules that the engine applies on every cycle, whether or not the inhabitant is paying attention. Rules are data, interpreted by a bounded rewriting engine with a per-cycle step budget. Rules can never execute host code, touch anything outside the substrate, or change their own permissions.

**Why:** Without this the substrate is a scratchpad. With it the inhabitant can create dynamics: a world that runs.

**Accepted bias:** the rewriting mechanism supplies the idea of lawful local change. It is the single largest structural choice we make, and it is listed in the bias register.

## D5 — One substrate, several information-equivalent encodings
**Date:** 2026-11-24 · **Status:** accepted

The primary experiment uses one canonical substrate rendered to the model through several encodings that carry exactly the same information but differ in surface form (how addresses, symbols and operations look).

**Why:** There is no interface that supplies no structure. Instead of pretending to find one, we vary the interface and look for what stays the same. Structure that appears across encodings can be attributed to the inhabitant (or the model's training). Structure that changes with the encoding is an artifact of the interface.

## D6 — Transparency over formal rigor
**Date:** 2026-11-24 · **Status:** accepted

This is an engineering experiment, not a formal scientific study. We aim for results that are either free of a given bias or show that bias openly:
- Every structural choice that could shape results is recorded in the [bias register](bias-register.md).
- Exploratory observations are labeled as exploratory.
- Every run is registered before it starts and reported afterward, including failed and uninteresting runs.
- Configurations, prompts, seeds and model versions are published so others can rerun the experiment.

The owner intends to share results publicly and invite others to replicate. Reproducibility by strangers is a design requirement, not an afterthought.

## D7 — Model scale
**Date:** 2026-11-24 · **Status:** accepted

A small model (about 8B) is used to validate plumbing only. Experimental runs use the largest model the benchmarks show we can sustain. A null result at 8B would mostly measure the limits of the model, not the conditions.

## D8 — Public repository, X as the main outlet
**Date:** 2026-11-24 · **Status:** accepted in principle; timing and license open

The repository will be public so others can run their own experiments. Posts on X are the main way the project is shared publicly: methodology, design decisions, build progress, run registrations, results, nulls and corrections.

Constraints:
- **A human approves every post.** A dispatch system may draft posts from the decision log, bias register, run registry and frozen metrics, but nothing is posted automatically.
- **Posts follow events, not a calendar.** We post when something happens (a decision, a milestone, a batch registered, a batch analyzed), so there's never pressure to produce a result for the day.
- **Every claim carries its label:** method, exploratory, confirmatory, null or correction. Every post links to the commit, run ID or document it is about.
- **No consciousness language** in posts beyond what the charter permits.
- **Public preregistration:** before each confirmatory batch, post the frozen hypotheses with the commit hash. The repo plus the post together give a public timestamp.
- **Archive in the repo.** Each published post's text is stored in the repo, so the public record survives independently of X.
- The drafting model is never the inhabitant's model instance and never feeds anything back into a run.

## D9 — Run IDs in public, not a name
**Date:** 2026-11-24 · **Status:** accepted

Public posts, reports and the observatory refer to inhabitants by run ID only. "Chase" stays a private nickname: it is disclosed in the bias register (B15) and never appears in the experiment, the observatory, reports or posts.

**Why:** a name invites readers (and us) to see a person in the data before the data says anything (B15).

## D10 — Time is measured in cycles
**Date:** 2026-12-01 · **Status:** accepted

The inhabitant's only time is the cycle count. Nothing runs between cycles, so wall-clock speed and pauses are invisible to it. Every duration in the project (budgets, thresholds, repair windows, contact latency) is specified in cycles. Runs go as fast as the hardware sustains.

Contact latency is set in cycles, kept well inside the working-context window `W` for contingency tests, and varied deliberately as an experimental variable (methodology §8).

**Why:** prompted by the question of whether humans are to an AI as trees are to humans. For this system, they would be only if our responses arrive more cycles later than its working memory spans. Whether that happens is a protocol choice we control and should measure, not an accident of how fast we type.

## D11 — A ladder of provisions, starting from a bare world
**Date:** 2026-12-01 · **Status:** accepted · **Refines:** D4, D5

The design starts from almost nothing and adds one provision per rung, measuring what each addition changes:

- **Rung 0:** a small, uniform tape shown in full every cycle. One primitive in two durations: `ONCE` (rewrite the first match, one time) and `ALWAYS` (keep rewriting every cycle, i.e. a law), plus `NEVER` to remove a law and `WAIT`. No addresses, no numbers, no seeded content.
- **Rung 1:** seeded content with hidden regularities.
- **Rung 2:** a tape larger than the view; addressing and the address encodings.
- **Rung 3+:** live hidden physics, wildcards, multiple inhabitants.

**Why:** the first prototype started from a full kit (4096 cells, numeric addresses, pre-filled content, a separate rule table) and planned to remove pieces. Starting bare means every structural provision is added deliberately and its effect is measured, not assumed. At rung 0, writing and physics are the same operation and differ only in duration, so whether the inhabitant comes to treat them differently is a finding (methodology X9).

**Also decided:** automated tripwires pause runs without waiting for a human, since humans are slow measured in cycles; multiple inhabitants run in lockstep by default.

## D12 — Laws are hidden; recent tapes are shown
**Date:** 2026-12-01 · **Status:** accepted · **Refines:** D11

- The law list is **not** shown to the inhabitant. A law is known only through its effects, and through the inhabitant's own `ALWAYS` line while it remains in the working context. A visible-laws arm, rendered with no English label, is the comparison.
- `NEVER` removes a law by pattern alone, so a law can be undone by anyone who has seen its effects. There is at most one law per pattern.
- The working context shows the tape after each of the last `W` cycles, so change can be perceived at all.

**Why:**
- A visible list labeled "laws" announces the split between world and law that rung 0 is designed to let the inhabitant find (or not) for itself.
- A visible list is also a second long-term memory, against D3.
- With hidden laws, the inhabitant's own past decisions become its physics once they leave its working context. Whether it rediscovers them, or invents a way to write them down on the tape, are among the most direct signs of construction we can measure (methodology X10, X11).
- Exact-match `NEVER` would make forgotten laws impossible to undo, a loss of control we didn't intend.
- Without recent tapes in context, the inhabitant could not perceive dynamics at all. This gap existed whether laws were hidden or visible.

## D13 — How dispatch works
**Date:** 2026-12-01 · **Status:** accepted · **Implements:** D8

- **Drafting is automated** with the Claude API (Claude Opus 5.5), from committed sources only: decision-log entries, bias-register entries, milestone tags and operator notes. The drafting instructions are the public [style guide](../posts/STYLE.md).
- **The model writes post bodies only.** The system adds the label and a single link to the exact commit, so links can't be invented. A post can't go out until that commit is pushed.
- **Approval and publishing need a person at the keyboard**, with explicit confirmation each time. Editing a draft after approval voids the approval.
- **Posts go out through the X API** from this Mac, on a dedicated project account. Keys are stored in the macOS Keychain, never in the repo.
- **Every published post is archived** in `posts/published/`.

**Why:** drafting is the tedious part and can be automated safely; publishing is the irreversible part and stays human. Automated drafting brings its own bias (B22), which the checks and the human gate are there to catch.

---

## D14 — Design in the open
**Date:** 2026-12-04 · **Status:** accepted · **Implements:** D8

The repository is public from M0, before any inhabitant has run. The design, bias register and decision log are published while they are still changing, so anyone can see what was decided before the data existed, and what changed afterward.

**Why:** registering the design publicly before results is the strongest protection against fitting the story to the data, and it lets others replicate or criticize the setup early.

---

## D15 — Models are swapped by configuration
**Date:** 2026-12-04 · **Status:** accepted · **Refines:** D7

The inhabitant's model is chosen by a profile file named in the run manifest, not by code. Backends cover in-process MLX, any local server speaking the widely shared completions/chat HTTP API, Claude through the official SDK, and the scripted control arms. Everything else in a run stays fixed when the model changes, including the bootstrap text for that kind of model. A `check-model` command verifies a profile before any run (design §13.1).

**Why:** people following along should be able to try their own models without touching code, which widens who can experiment and how many models get tested. We need the same thing ourselves: several model families (B1) and base versus instruction-tuned (B11). Routing the scripted controls through the same interface means controls and models share one loop. Swapping brings two new biases, runtime differences (B28) and per-model prompt tuning (B29), both recorded.

---

## D16 — Tape size is chosen by sweep
**Date:** 2026-12-14 · **Status:** accepted · **Refines:** D3, D11

At rung 0 the tape size `N₀` is a variable, not a constant. The exploratory batch sweeps it (candidates 64, 256 and 1,024, plus 4,096 if M1 shows a model can carry it), with the working-context size `W` held fixed, and the confirmatory size is chosen from what the sweep shows. Whether the inhabitant runs out of room is measured (methodology X12), and a null in a run under high space pressure is reported as limited by space, not as a plain null.

**Why:**
- The proposed 256 cells were a guess. At 16 symbols that is 1,024 bits, about 128 bytes, and under D3 it is the inhabitant's only long-term memory. A null could measure the tape, not the conditions, which is the same argument D7 makes about model size.
- Tape size is limited by the working context, not the engine: every cycle shows the last `W` tapes, so the cost is roughly `N₀ × W` tokens. M1 sets the largest size worth testing.
- The question raised was whether a small tape could severely limit an inhabitant that tries to build something sustained. The design should neither assume such an inhabitant nor rule it out; the sweep and the room measure do neither.

**Rules out:** fixing `N₀` before data exists; quietly shrinking `W` to make a larger tape fit.

**Does not change:** rung 0 stays fully visible with no addresses. A world larger than the inhabitant can see is still rung 2, because addresses bring numbers and their bias (B4).

---

## D17 — A free-write arm, with no operations
**Date:** 2026-12-15 · **Status:** accepted · **Refines:** D4, D11

Rung 0 gains a comparison arm with no operations at all. The inhabitant sees the same tape and the same window of recent tapes as in the Full arm, and whatever line of glyphs it outputs becomes the next tape. Output that isn't exactly `N₀` known glyphs is INVALID and changes nothing, as in every other arm. There are no laws. A scripted control for this arm copies the tape with a few random changes.

**Why:**
- Some way for output to change the tape is unavoidable (design §1), but our four operations are a choice, and a vocabulary we supply (B30). If every run uses them, we can't tell how much of what appears comes from the vocabulary rather than the inhabitant.
- There are only three ways to turn output into change on a tape: rewrite all of it, rewrite by content, or write at a position. Positions need numbers (B4), so the honest comparison for rewrite-by-content is rewrite-everything.

**What it costs:** keeping anything means copying the whole tape out every cycle, so memory decays through the model's own copying errors; generation grows with `N₀` (`G_max` must be at least `N₀`); and with no laws, the once/always question (D12) doesn't arise. Law-based measures (X5, X9 to X11) don't apply.

**Rules out:** treating the four operations as neutral.

---

## D18 — Runs are isolated by the macOS sandbox, and prove it before starting
**Date:** 2026-12-15 · **Status:** accepted · **Resolves:** design §12's open sandbox question

Every run executes in a child process under `sandbox-exec` with a profile that denies all network access, including localhost and DNS, and allows writes only inside the run's own directory. Before its first cycle the child tries to reach the network, resolve a name and write outside its directory. If any attempt gets through, it refuses to run. The outcome is the first thing in the run's log. `genesis check-isolation` runs the same probes on demand.

**Why:** the parser already limits the inhabitant to the grammar, and the engine only matches integers. The sandbox is a second wall, so a bug elsewhere in the stack still can't reach the network or the rest of the disk. Proving it at the start of each run means a broken sandbox stops runs instead of silently not working.

**Cost:** `sandbox-exec` is deprecated by Apple, though still shipped and enforced on macOS 27. If Apple removes it, runs refuse to start until a replacement (a dedicated unprivileged user, or a virtual machine) is in place. Running without the sandbox takes an explicit `--no-sandbox` flag, and the log records the run as unisolated.

**Open:** a model served over HTTP from a local server needs a localhost connection, which this profile blocks. Model backends (M1) either run in-process or get a narrow exception for one port, decided then and recorded here.

## Open decisions

- **Rung 0 parameters:** alphabet size, law limits, working-context size, and the candidate tape sizes for the D16 sweep (design §16).
- **Hidden regularities:** proposed to generate them with the same rewriting mechanism the inhabitant can use. See design spec §5.
- **Bootstrap protocol:** base-model log continuation versus minimal operating text for instruction-tuned models.
- **Encodings:** exact glyph sets and operation-code variants (design spec §7).
- **Models:** families, sizes, base versus instruction-tuned, quantization.
- **Run budgets:** cycles, wall-clock time, tokens and disk per run.
- **Review and stop criteria:** drafted in the charter; owner approval needed before M5.
- **Disclosure:** whether, when and how the inhabitant is told its circumstances.
- **Contact:** preconditions and the step-by-step ladder are drafted in methodology §8; nothing is approved.
- **License** for the public repository (code and data may want different licenses).
- **Run-log hosting:** where large run logs are published (GitHub releases, a dataset host).