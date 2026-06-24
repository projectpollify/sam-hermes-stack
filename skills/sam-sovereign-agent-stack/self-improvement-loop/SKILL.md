---
name: self-improvement-loop
description: Use only for gated Sam/Hermes self-improvement experiments that modify local integration scripts on temporary branches and keep changes only when local evals improve.
---

# Self-Improvement Loop

This is the most restricted skill in the stack. Use it only after a workflow has a working eval harness.

## Hard Rules

- Use a temporary git branch or isolated worktree.
- Never auto-push.
- Never modify production credentials, live user data, billing, or access control.
- Never keep a change without running the relevant evals.
- Human approval is required before merge, release, deployment, or destructive cleanup.

## Workflow

1. Define the target metric and baseline score.
2. Create a temporary branch or worktree.
3. Make the smallest plausible change.
4. Run the eval suite.
5. Compare against baseline.
6. Keep the change only if it improves the score without breaking safety checks.
7. Write a run report with diff summary, eval output, and recommendation.

## Stop Conditions

- Eval definition is missing or vague.
- Change touches secrets or production data.
- Score does not improve.
- Safety check fails.
- The agent cannot explain why the change improved results.

## Verification

- Temporary branch/worktree name is recorded.
- Baseline and post-change scores are recorded.
- Diff summary is recorded.
- No push or merge happened automatically.

