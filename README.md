# Sam/Hermes Stack

This repo contains Shawn's advanced local-agent stack for the Sam Hermes profile.

ModernClaw remains the beginner-facing app. This stack is for Sam/Hermes: local memory, reusable skills, permission policy, evals, audited runner workflows, and gated self-improvement proposals.

## Layout

- `advanced-stack/` - runner, permissions, evals, docs, tests, and runtime folders.
- `skills/sam-sovereign-agent-stack/` - Hermes profile skills for the stack.

The full design is documented in `advanced-stack/docs/FOUR_LAYER_STACK.md`.

Shawn's learning path is documented in `advanced-stack/docs/SHAWN_TRAINING_PLAN.md`.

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

sam-runner run release-approval \
  --approval-scope merge \
  --target main \
  --proposal "Approve merge after regression tests pass" \
  --eval release-approval \
  --approve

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

sam-runner doctor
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

Before a merge, push, deploy, or release, record explicit approval:

```bash
sam-runner run release-approval \
  --approval-scope release \
  --target sam-hermes-stack \
  --proposal "Approve release after audited tests pass" \
  --eval release-approval \
  --approve
```

`release-approval` writes an approval packet and risk review. It does not perform the follow-on action itself.

`patch-proposal` writes a run folder with `proposal.md`, `risk-review.md`, `recommended-test-command.md`, and `candidate.patch` when the proposal matches a supported deterministic patch family. The matched family is recorded as `patch_family` in `artifacts.json`. Current families:

- `markdown-export-error-reporting` — structured error details for `markdown-pdf-export` (keywords: markdown/md/pdf + error).
- `gbrain-curator-error-reporting` — structured error list for `gbrain-curator` writes (keywords: gbrain/curator + error).
- `roadmap-progress-note` — appends a maintenance note to `docs/ROADMAP.md` (keywords: roadmap/docs + note/maintenance).

Each family scopes its edits to a single target (function body or doc) so an anchor cannot accidentally match the generator's own templates, and unmatched proposals produce no patch rather than a guessed change.

`research-brief` is the first non-code workflow. It writes `brief.md`, `source-notes.md`, and `open-questions.md`, then scores the brief against `research-brief.json`.

`literature-scan` is the first source-discovery workflow. It uses OpenAlex or a local fixture to create `source-table.md`, `papers.json`, `search-strategy.md`, `evidence-map.md`, and `excluded-sources.md`. With `--enrich-crossref`, DOI-bearing sources also get Crossref metadata in `crossref-enrichment.json`.

`research-packet` creates a scan-backed brief, synthesis, review checklist, compact print-friendly source highlights, Markdown export, optional PDF, and optional GBrain write gate.

## Policy Enforcement

`permissions/policy.json` is enforced by the runner, not just documented:

- `allowed_read_roots` + `disallowed_path_patterns` gate folder-analysis and Markdown source reads.
- `allowed_write_roots` + `disallowed_path_patterns` gate every run folder and the optional durable export below.
- `requires_human_approval` blocks any matching command during worktree evaluation unless `--approve` is passed.

Export Markdown/PDF artifacts to a durable location (denied and exit 2 if the destination is outside the allowed write roots):

```bash
sam-runner run markdown-pdf-export \
  --title "Shareable Note" \
  --content "# Shareable Note" \
  --out-dir ~/.hermes/profiles/sam/notes
```

Check a path or command against the policy without running a workflow:

```bash
sam-runner check-policy --command "git push origin main"   # exit 2: requires approval
sam-runner check-policy --write-path ~/Desktop/projects/out # exit 0: allowed write root
sam-runner check-policy --read-path ~/.ssh/id_rsa           # exit 2: disallowed pattern
```

Check stack health:

```bash
sam-runner doctor
```

## Regression Tests

```bash
advanced-stack/bin/test-runner
advanced-stack/bin/test-runner-baseline
```

`test-runner` is the full suite. `test-runner-baseline` is the non-recursive suite used inside proposal-only self-improvement runs.

The default suite is hermetic. Opt-in tests touch real external tools and live services and stay skipped unless explicitly enabled:

```bash
SAM_RUNNER_RUN_OPTIN_TESTS=1 advanced-stack/bin/test-runner
```

These exercise:

- the real PDF exporter when `~/.codex/skills/document-exporter/scripts/md_to_pdf.py` exists
- a real `gbrain put`/`get`/`delete` round-trip when `gbrain` and `~/gbrain` are present
- a real approved `research-packet` durable write to GBrain using fixture-backed research inputs
- live OpenAlex, PubMed, and arXiv scholarly lookups
- live Semantic Scholar enrichment when `SEMANTIC_SCHOLAR_API_KEY` is configured

Each skips gracefully when its required tool or credential is missing. Durable GBrain tests write to unique throwaway slugs and delete them afterward.
