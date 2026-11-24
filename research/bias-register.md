# Bias Register

Every choice that supplies structure the inhabitant did not build, or that could shape how we read results. Nothing here is hidden. If a result depends on one of these, the report says so.

Each entry lists what the choice supplies, why we accept it anyway, and how we measure or reduce its influence. New entries are added whenever a design choice is made or a reviewer points one out. Entries are never deleted; resolved ones are marked resolved.

**Status key:** *accepted* (unavoidable or deliberately chosen, effect measured where possible) · *mitigated* (controlled by a design arm) · *open* (no mitigation yet)

## Model and interface

| ID | Choice | What it supplies | Why accepted | Mitigation / measurement | Status |
|---|---|---|---|---|---|
| B1 | Pretrained language model | Everything humans have written, including about minds, consciousness, AI, worlds and Stephenson's novel itself | There is no blank-slate alternative | Multiple model families; base versus instruction-tuned; novelty of vocabulary is never counted as novelty of cognition | accepted |
| B2 | Rendering symbols as tokens | Glyphs may carry meaning (letters, words, numbers, emoji) and tokenization may split or merge them | The model can only read tokens | Symbols drawn from a vetted glyph set with no dictionary meaning; glyph-to-symbol mapping randomized per rendering seed; token counts checked per glyph | mitigated |
| B3 | Canonical substrate is a 1D ordered array (proposed) | Order and adjacency, which is a seed of space and sequence | The rule mechanism needs some structure to match patterns against, and a 1D array is the simplest | Recorded as the largest single structural choice; a graph-substrate arm is a candidate for later | accepted |
| B4 | Addresses shown as numerals | Arithmetic, magnitude and counting priors | Easiest to parse | Encoding arm with opaque address labels and explicit successor links (design §5) | mitigated |
| B5 | Operation names | English words like OBSERVE and WRITE imply perception and agency | Instruction-tuned models need some description | Encoding arm with opaque operation codes learned from example log lines; base-model log-continuation bootstrap | mitigated |
| B6 | Bootstrap text | Whatever framing the first input contains | Some operational description is unavoidable | Recorded verbatim; varied across arms; never mentions self, world, purpose or consciousness | mitigated |
| B7 | Rewriting rule mechanism | The idea of lawful, local, repeated change | Without it the inhabitant cannot create dynamics, only notes | Same mechanism generates hidden regularities, so we supply one kind of law, not two; rule usage is measured directly | accepted |
| B8 | Discrete cycles | A notion of time and turn-taking | Computation is sequential | No clock or cycle number is shown unless an arm tests it | accepted |
| B9 | Working-context window size | How much short-term memory the inhabitant has | Context is finite | Window size is a recorded parameter and varied between arms | mitigated |
| B10 | Generator for hidden regularities | What kind of structure exists to be found | We need something learnable to tell discovery from noise | Noise-only control; generator parameters published; ground truth hidden from inhabitant | mitigated |
| B11 | Instruction-tuned helpfulness | Pressure to act, to look for a task, to produce output | Many capable models are instruction-tuned | No-op always valid; base-model arm; activity rate compared across arms | mitigated |
| B12 | Operation budgets per cycle | How much can be done at once | Resource limits are required | Budgets published and held constant across compared arms | accepted |

## People and process

| ID | Choice | What it supplies | Why accepted | Mitigation / measurement | Status |
|---|---|---|---|---|---|
| B13 | The co-designer is an AI | Claude helped design these conditions and has its own trained views about AI minds, which may shape what conditions and measures seem natural | Practical collaboration | Disclosed here; all design decisions logged with reasons; outside reviewers invited | accepted |
| B14 | Observer expectations | People reading transcripts see what they hope or fear to see | Humans read the data eventually | Automated measures computed and frozen before anyone reads transcripts; observatory shows run IDs, not names | mitigated |
| B15 | Naming the inhabitant ("Chase") | Encourages seeing a person | Useful shorthand for the owner | Name never enters the experiment or public material; observatory, reports and posts use run IDs only ([D9](decisions.md)) | mitigated |
| B16 | Selective reporting | Only interesting runs get shared | Natural temptation, especially for public posts | Every run registered before it starts; all registered runs reported | mitigated |
| B17 | Engineer-grade rigor | Fewer formal safeguards than a published study | Honest scope of the project | Exploratory versus confirmatory labeled on every claim; raw data published so others can check | accepted |
| B18 | Any contact by researchers | Our presence, concepts and language | Contact may be a follow-on experiment | Contact only on forked runs with an uncontacted control; see methodology §8 | open |
| B19 | Circular array | No edges, but wrap-around: travelling far enough returns you to the start | Edges would supply the concept of a boundary | Noted; an edged-array arm is cheap if it ever matters | accepted |
| B20 | Static versus live hidden rules | Whether the substrate has "physics" of its own that also acts on the inhabitant's writes | Both are interesting; static is cleaner to attribute | Live is a separate arm (methodology §4) | mitigated |
| B21 | Error codes on invalid operations | Feedback about the interface, in short codes | Without feedback the interface is nearly unlearnable | Codes are minimal and identical across arms | accepted |
| B22 | Public audience on X | Pressure to have something to show, and to frame it engagingly; an LLM drafting posts will tend to overclaim | Sharing is a goal of the project | Posts follow events, not a schedule; claim labels required; human approval on every post; nulls posted with equal prominence; post archive kept in repo ([D8](decisions.md)) | mitigated |
