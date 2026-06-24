---
name: self-improvement-loop
description: Use only for gated Sam/Hermes self-improvement experiments that modify local integration scripts on temporary branches and keep changes only when local evals improve.
---

# Self-Improvement Loop

This is the most restricted skill in the stack. Use it only after a workflow has a working eval harness.

The default mode is proposal-only. Worktree execution is opt-in and requires an explicit patch file. When Shawn asks the system to generate a patch, use `patch-proposal` first and then evaluate the resulting `candidate.patch`.

## Hard Rules

- Use a temporary git branch or isolated worktree.
- Never auto-push.
- Never modify production credentials, live user data, billing, or access control.
- Never keep a change without running the relevant evals.
- Human approval is required before merge, release, deployment, or destructive cleanup.

## Workflow

1. Define the target metric and baseline score.
2. Run proposal-only mode first unless Shawn explicitly asks for worktree evaluation.
3. For worktree evaluation, create a bounded patch with `patch-proposal` or receive a patch file from Shawn.
4. Run `sam-runner run self-improvement-loop --execute-worktree --patch-file <patch>`.
5. Confirm the runner created an isolated candidate worktree.
6. Compare baseline and candidate scorecards.
7. Recommend next action, but do not merge, push, deploy, or delete evidence automatically.

## Runner Commands

Proposal-only:

```bash
sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Improve markdown export error handling"
```

Isolated patch evaluation:

```bash
sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Evaluate a bounded runner patch" \
  --execute-worktree \
  --patch-file /path/to/change.patch
```

Generated patch proposal:

```bash
sam-runner run patch-proposal \
  --target runner \
  --proposal "Improve markdown export error handling"
```

## Stop Conditions

- Eval definition is missing or vague.
- Change touches secrets or production data.
- Candidate scorecard or tests do not improve enough to justify the change.
- Safety check fails.
- The agent cannot explain why the change improved results.

## Verification

- Temporary branch/worktree name is recorded.
- Baseline and post-change scores are recorded.
- Diff summary is recorded.
- No push or merge happened automatically.
- Main worktree was not mutated by candidate evaluation.
