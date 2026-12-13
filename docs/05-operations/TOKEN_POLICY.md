# Token usage policy (project level)

Status: official, 2026-12-02, owner instruction (D26). Applies to every AI role in [ROLES.md](../01-charter/ROLES.md).
Goal: better results with fewer tokens, and no shortage inside a 5-hour usage window. Review quality is not reduced: savings come from fewer rounds, narrower reads and cheaper models, never from skipping the Checker.

## Rules

1. **Batch small cards.** One Maker run takes a batch of related small cards; one Checker reviews the batch.
2. **One Checker round by default.** Fix only failed or blocking items; confirm with a narrow re-check that runs only the affected tests. A documentation-only fix may be committed without a second Checker round; say so in the commit.
3. **Right-size the model.** Mechanical work (re-running tests, hash comparisons, link checks, regenerating reports) uses the cheapest capable model. Design, rule interpretation and review judgement use the stronger model. The largest implementation cards go to the Maker holder (DeepSeek) via a card file.
4. **Short briefs.** Point agents to the card in [ROADMAP.md](../06-plans/ROADMAP.md) or `docs/06-plans/cards/` and to [AGENTS.md](../../AGENTS.md); do not restate project rules in every prompt.
5. **Read narrowly.** Read the files a card names, by line range where possible; never dump whole large files or transcripts.
6. **Full test suite once per batch.** Run targeted tests while working; run `python -m pytest tests -q` once before commit.
7. **At most two agents in parallel.** More slows timings and multiplies cost.
8. **Brief status messages.** Status plus decisions needed; do not repeat reports the owner has already seen.
9. **Budget up front.** When a task starts, state the expected number of agent runs so the owner can judge whether it fits the current window.

## What this does not change

Maker and Checker stay different holders. Evidence rules, thresholds, frozen specs and the trial ledger are unaffected. No card is accepted without a Checker verdict.
