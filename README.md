# Sam/Hermes Stack

This repo contains Shawn's advanced local-agent stack for the Sam Hermes profile.

ModernClaw remains the beginner-facing app. This stack is for Sam/Hermes: local memory, reusable skills, permission policy, evals, audited runner workflows, and gated self-improvement proposals.

## Layout

- `advanced-stack/` - runner, permissions, evals, docs, tests, and runtime folders.
- `skills/sam-sovereign-agent-stack/` - Hermes profile skills for the stack.

Hermes uses symlinks from:

- `~/.hermes/profiles/sam/advanced-stack`
- `~/.hermes/profiles/sam/skills/sam-sovereign-agent-stack`

to the matching folders in this repo.

## Smoke Tests

```bash
sam-runner run folder-analysis \
  --path ~/.hermes/profiles/sam/advanced-stack \
  --eval folder-analysis

sam-runner run markdown-pdf-export \
  --title "Sam Runner Smoke Test" \
  --content "# Sam Runner Smoke Test\n\nThis verifies Markdown artifact creation." \
  --eval markdown-export

sam-runner run markdown-pdf-export \
  --title "Sam Runner PDF Smoke Test" \
  --content "# Sam Runner PDF Smoke Test\n\nThis verifies PDF artifact creation." \
  --eval markdown-export \
  --pdf

sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Improve markdown export error handling"
```

## Regression Tests

```bash
advanced-stack/bin/test-runner
advanced-stack/bin/test-runner-baseline
```

`test-runner` is the full suite. `test-runner-baseline` is the non-recursive suite used inside proposal-only self-improvement runs.
