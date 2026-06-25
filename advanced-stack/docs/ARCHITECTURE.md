# Sam/Hermes Sovereign Agent Architecture

Last updated: 2026-06-23

## Product Boundary

ModernClaw remains the beginner local AI app.

Sam/Hermes is the advanced sovereign agent lab for local automation, durable memory, reusable procedures, evals, and self-improvement experiments.

## Four-Layer Stack

The current design is documented in more detail in `FOUR_LAYER_STACK.md`.

### 1. Memory Layer: GBrain

GBrain stores durable reusable knowledge:

- project facts
- architecture decisions
- setup notes
- reusable procedures
- research summaries
- lessons learned

Sam should query GBrain before recreating prior research or writing overlapping notes.

### 2. Execution Layer: Hermes Skills

Hermes skills define reusable procedures. The first Sam-specific category is:

```text
~/.hermes/profiles/sam/skills/sam-sovereign-agent-stack/
```

Initial skills:

- `gbrain-curator`
- `folder-analysis`
- `document-review`
- `markdown-pdf-export`
- `evaluation-harness`
- `self-improvement-loop`
- `release-approval`

### 3. Validation Layer: Eureka-Inspired Scorecards

Eval definitions live under:

```text
~/.hermes/profiles/sam/advanced-stack/evals/
```

Evals score concrete outcomes:

- artifact exists
- output includes required sections
- forbidden paths were rejected
- GBrain duplicate checks happened
- commands succeeded
- logs were written

The implementation now reports scorecard fields in `eval-result.json`: score, max score, score percent, pass threshold, per-criterion evidence, and per-criterion weight.

### 4. Optimization Layer: Karpathy-Style Worktree Loop

The self-improvement loop is last and gated.

It may only run when:

- an eval exists
- baseline score is recorded
- work happens on a temporary branch or worktree
- no auto-push or auto-merge occurs
- safety checks pass
- Shawn approves merge/release decisions

Approval is recorded through the `release-approval` workflow before merge, push, deploy, or release. That workflow creates evidence and a risk review, but it does not perform the follow-on action.

## Supporting Guardrails

### Permission Policy

The permission policy starts as a profile-owned JSON file:

```text
~/.hermes/profiles/sam/advanced-stack/permissions/policy.json
```

The policy is intentionally conservative. It defines allowed roots, write targets, disallowed path patterns, and high-risk actions requiring approval.

The runner enforces it at runtime: reads are gated by `allowed_read_roots`, every run folder and durable `--out-dir` export is gated by `allowed_write_roots` plus `disallowed_path_patterns`, and commands matching `requires_human_approval` are blocked during worktree evaluation unless `--approve` is passed. The `check-policy` subcommand evaluates a path or command against the policy without running a workflow.

### Run Logging

Every important run should create a folder under:

```text
~/.hermes/profiles/sam/advanced-stack/runs/<run-id>/
```

Recommended files:

- `request.md`
- `plan.md`
- `actions.jsonl`
- `artifacts.md`
- `eval-result.json`
- `summary.md`

## Near-Term Implementation

The current scaffold includes working runner slices for `folder-analysis`, `markdown-pdf-export`, `gbrain-curator`, `self-improvement-loop`, `patch-proposal`, `release-approval`, `research-brief`, `literature-scan`, and `research-packet`.

Use:

```bash
~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run folder-analysis \
  --path ~/.hermes/profiles/sam/advanced-stack \
  --eval folder-analysis

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run markdown-pdf-export \
  --title "Runner PDF Test" \
  --content "# Runner PDF Test" \
  --eval markdown-export \
  --pdf

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run gbrain-curator \
  --title "Sam Runner GBrain Note" \
  --slug sam-runner-gbrain-note \
  --tags sam,hermes,gbrain \
  --content "# Sam Runner GBrain Note" \
  --eval gbrain-curation

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Improve markdown export error handling"

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run patch-proposal \
  --target runner \
  --proposal "Improve markdown export error handling"

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run release-approval \
  --approval-scope merge \
  --target main \
  --proposal "Approve merge after regression tests pass" \
  --eval release-approval \
  --approve

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run research-brief \
  --topic "GBrain, OpenSkills, Eureka, and Karpathy-style self-improvement loops" \
  --audience "Shawn" \
  --eval research-brief

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run literature-scan \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --eval literature-scan
```

To evaluate a bounded patch in an isolated candidate worktree:

```bash
~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Evaluate a bounded runner patch" \
  --execute-worktree \
  --patch-file /path/to/change.patch
```

The worktree mode records baseline and candidate test results, but it does not merge, push, deploy, delete, or mutate the main worktree.

`patch-proposal` is the bridge between a human-readable improvement request and worktree evaluation. It creates a patch packet with `candidate.patch`, `proposal.md`, `risk-review.md`, and `recommended-test-command.md`. The first supported deterministic patch family is Markdown export error reporting.

`release-approval` is the human approval evidence gate. It creates `approval.md`, `risk-review.md`, `artifacts.json`, and an eval result. It passes only when `--approve` is supplied, and it records that no merge, push, deploy, release, or source mutation occurred.

`research-brief` creates `brief.md`, `source-notes.md`, `open-questions.md`, and a scorecard. It can run from plain context notes or consume a previous `literature-scan` run through `--scan-run`.

`literature-scan` is the source-discovery workflow. It creates a source table, papers JSON, search strategy, evidence map, excluded-source notes, and a scorecard. Live lookup supports OpenAlex for broad scholarly search, PubMed for biomedical/health topics, and arXiv for fast-moving preprints in computer science, math, physics, and related fields. Each source receives a transparent quality score with reasons and cautions. Optional Crossref enrichment validates DOI metadata and adds publisher, container title, published date, and reference count when available. Optional Semantic Scholar enrichment adds citation counts, influential citation counts, sampled references, and sampled citing papers when available.

`research-packet` chains the research path: literature scan, source-linked research brief, packet synthesis, consolidated Markdown export, optional PDF export, and optional GBrain curation. The synthesis includes an executive summary, read-first recommendations, claims/evidence table, and evidence gaps. GBrain writes remain gated behind `--write` plus `--approve-gbrain-write`; `--write` alone creates `gbrain-review.md` and records a skipped durable write.

The runner loads the policy, creates a run directory, executes the workflow, writes logs and artifacts, and emits an eval result.

`gbrain-curator` searches first, creates a proposed note, scans for configured sensitive text patterns, and writes only when `--write` is explicitly supplied.

Run retention is handled by `cleanup-runs`. It is dry-run by default, keeps the newest run folders according to `--keep`, and only deletes selected folders when `--delete` is explicitly supplied.

Stack health is checked by `doctor`. It reports policy availability, write-root access, required eval and skill files, PDF exporter availability, GBrain availability, run-folder count, and git status.

Regression tests:

```bash
~/.hermes/profiles/sam/advanced-stack/bin/test-runner
~/.hermes/profiles/sam/advanced-stack/bin/test-runner-baseline
```

`test-runner` is the full user-facing suite. `test-runner-baseline` is the non-recursive baseline suite used inside self-improvement proposal runs; it skips the self-improvement test so a proposal cannot call itself indefinitely.

The regression coverage includes allowed and denied folder analysis, Markdown export, denied sensitive source reads, GBrain dry-run, sensitive GBrain write blocking, proposal-only self-improvement behavior, scorecard fields, guarded worktree patch evaluation, generated patch proposal evaluation, explicit release approval gating, research brief generation, scan-backed research briefs, research packets, packet synthesis, print-friendly packet export sections, research-packet GBrain review gating, fixture-backed literature scanning, source-quality scoring, Crossref enrichment from fixtures, Semantic Scholar enrichment from fixtures, run-retention cleanup behavior, and stack health checks.

Shawn's learning path is documented in `SHAWN_TRAINING_PLAN.md`.
