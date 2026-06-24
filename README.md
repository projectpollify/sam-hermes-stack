# Sam/Hermes Stack

This repo contains Shawn's advanced local-agent stack for the Sam Hermes profile.

ModernClaw remains the beginner-facing app. This stack is for Sam/Hermes: local memory, reusable skills, permission policy, evals, audited runner workflows, and gated self-improvement proposals.

## Layout

- `advanced-stack/` - runner, permissions, evals, docs, tests, and runtime folders.
- `skills/sam-sovereign-agent-stack/` - Hermes profile skills for the stack.

The full design is documented in `advanced-stack/docs/FOUR_LAYER_STACK.md`.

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

sam-runner run patch-proposal \
  --target runner \
  --proposal "Improve markdown export error handling"

sam-runner run research-brief \
  --topic "GBrain, OpenSkills, Eureka, and Karpathy-style self-improvement loops" \
  --audience "Shawn" \
  --eval research-brief

sam-runner run literature-scan \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --eval literature-scan
```

To evaluate a specific patch in an isolated worktree:

```bash
sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Evaluate a bounded runner patch" \
  --execute-worktree \
  --patch-file /path/to/change.patch
```

This records baseline and candidate results, but it does not merge or push.

`patch-proposal` writes a run folder with `proposal.md`, `risk-review.md`, `recommended-test-command.md`, and `candidate.patch` when the proposal matches a supported deterministic patch generator.

`research-brief` is the first non-code workflow. It writes `brief.md`, `source-notes.md`, and `open-questions.md`, then scores the brief against `research-brief.json`.

`literature-scan` is the first source-discovery workflow. It uses OpenAlex or a local fixture to create `source-table.md`, `papers.json`, `search-strategy.md`, `evidence-map.md`, and `excluded-sources.md`. With `--enrich-crossref`, DOI-bearing sources also get Crossref metadata in `crossref-enrichment.json`.

## Regression Tests

```bash
advanced-stack/bin/test-runner
advanced-stack/bin/test-runner-baseline
```

`test-runner` is the full suite. `test-runner-baseline` is the non-recursive suite used inside proposal-only self-improvement runs.
