# Four-Layer Sam/Hermes Stack

This stack is the advanced local-agent track for Sam/Hermes. ModernClaw remains beginner-facing; Sam/Hermes is where Shawn can safely develop stronger local agent behavior.

## 1. Memory Layer: GBrain

GBrain stores durable project and user knowledge outside a single chat session.

Purpose:

- remember stable system facts
- preserve architecture decisions
- retrieve prior notes before creating new ones
- keep private operational knowledge local

Current implementation:

- `gbrain-curator` searches first, proposes structured notes, scans for sensitive text, and writes only when `--write` is explicitly supplied.
- Durable stack status is stored in the GBrain page `sam-hermes-sovereign-agent-stack`.

## 2. Execution Layer: Hermes Skills

Hermes skills define reusable procedures for Sam.

Purpose:

- turn useful workflows into repeatable runbooks
- keep operational habits portable
- separate task procedures from one-off prompts

Current implementation:

- Skills live at `skills/sam-sovereign-agent-stack/`.
- Hermes points to those skills through `~/.hermes/profiles/sam/skills/sam-sovereign-agent-stack`.
- Current skills cover folder analysis, Markdown/PDF export, GBrain curation, document review, evaluation harness behavior, research packets, release approval, and self-improvement proposals.

## 3. Validation Layer: Eureka-Inspired Scorecards

The validation layer scores concrete run outcomes.

This is inspired by Eureka-style reward design, but the current implementation is deliberately simpler: fixed local scorecards instead of automatically generated reward functions.

Purpose:

- make success measurable
- capture evidence for each criterion
- compare baseline and candidate runs
- avoid relying on subjective text

Current implementation:

- Eval definitions live in `advanced-stack/evals/`.
- Runner output writes `eval-result.json` with pass/fail, score, max score, and per-criterion evidence.
- The next maturity step is dynamic scorecard generation, where Sam proposes new criteria from observed failures and humans approve them.

## 4. Optimization Layer: Karpathy-Style Worktree Loop

The optimization layer evaluates proposed changes in isolation.

This follows the spirit of a Karpathy-style small-loop workflow: make a bounded change, run tests, compare results, and keep the change only if the evidence supports it.

Current implementation:

- `self-improvement-loop` defaults to proposal-only mode.
- With explicit worktree execution options, it can create a temporary git worktree, apply a patch file, run regression tests there, and report baseline vs candidate results.
- It does not merge, push, deploy, delete, or modify the main working tree.

Example:

```bash
sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Evaluate a bounded runner patch" \
  --execute-worktree \
  --patch-file /path/to/change.patch
```

Required guardrails:

- human approval before execution mode
- temporary worktree for all candidate changes
- baseline result recorded first
- candidate result recorded separately
- no automatic merge or push
- no destructive cleanup without approval

## Supporting Guardrails

Permissions and logs are not separate product layers; they are the safety rails around every layer.

- `permissions/policy.json` defines allowed read roots, write targets, disallowed patterns, and approval-required actions.
- Every run writes an auditable run folder under `advanced-stack/runs/`.

## Current Maturity

The stack is at the safe local prototype stage.

It can:

- analyze approved folders
- create Markdown and PDF files
- create structured research briefs
- create tiered scholarly literature scans
- create research packets with review gates and print-friendly exports
- curate proposed GBrain notes
- score outputs against local evals
- check stack health with `sam-runner doctor`
- create self-improvement proposals
- create deterministic patch proposals for supported narrow changes
- evaluate patch files in an isolated worktree when explicitly requested

It should not yet:

- auto-generate patches from vague goals
- generate arbitrary code patches without a known patch family
- merge its own changes
- push to remotes
- rewrite memory without review
- treat scorecards as perfect truth

## Next Maturity Step

The next useful step is to make the validation layer more expressive:

- add more meaningful weights
- track before/after deltas
- store scorecard history
- allow Sam to propose new eval criteria after failed runs
- require human approval before those criteria become active
