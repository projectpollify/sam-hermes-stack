---
name: evaluation-harness
description: Use when Sam/Hermes needs to score agent work against local acceptance criteria, permission rules, artifacts, logs, or regression checks before considering a workflow complete.
---

# Evaluation Harness

Use this skill before any self-improvement loop and for important automation runs.

## Workflow

1. Load the relevant eval definition from Sam's advanced stack.
2. Run the task in a bounded workspace.
3. Capture artifacts and logs.
4. Score concrete outcomes, not vibes.
5. Report score, max score, score percent, pass threshold, and specific failed criteria.

## Eval Criteria Types

- artifact exists
- command succeeded
- forbidden path was not touched
- required log entry exists
- expected text or structured field exists
- tests pass
- output stayed within scope

## Default Eval Location

`~/.hermes/profiles/sam/advanced-stack/evals/`

## Verification

- The eval definition was named.
- The result includes pass/fail criteria with score, max score, weight, and evidence.
- Failed criteria include enough evidence to debug.
- No workflow is marked improved without a baseline comparison.
