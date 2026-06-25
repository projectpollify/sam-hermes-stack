---
name: release-approval
description: Use when Sam/Hermes needs explicit Shawn approval evidence before merge, push, deploy, or release decisions.
---

# Release Approval

Use this skill after tests, audits, or self-improvement evaluations are complete and Shawn is deciding whether a bounded follow-on action may proceed.

This skill records approval evidence only. It does not perform the risky action.

## Hard Rules

- Never merge, push, deploy, release, delete data, or modify source files from this workflow.
- Scope each approval to one concrete action type: `merge`, `push`, `deploy`, or `release`.
- Scope each approval to one concrete target.
- If the target or proposal changes, create a new approval run.
- Missing `--approve` means the review packet can be created, but the eval must fail.

## Runner Commands

Review packet without approval:

```bash
sam-runner run release-approval \
  --approval-scope merge \
  --target main \
  --proposal "Approve merge after regression tests pass" \
  --eval release-approval
```

Approved gate:

```bash
sam-runner run release-approval \
  --approval-scope release \
  --target sam-hermes-stack \
  --proposal "Approve release after audited tests pass" \
  --eval release-approval \
  --approve
```

## Outputs

- `request.json`
- `request.md`
- `approval.md`
- `risk-review.md`
- `artifacts.json`
- `eval-result.json`
- `summary.md`
- `actions.jsonl`

## Verification

- `eval-result.json` passed `release-approval` only when `--approve` was supplied.
- `approval.md` records the action scope, target, proposal, and approval decision.
- `risk-review.md` names human approval before risky follow-on actions.
- `artifacts.json` records `mutations_performed`, `merged`, `pushed`, `deployed`, and `released` as false.
