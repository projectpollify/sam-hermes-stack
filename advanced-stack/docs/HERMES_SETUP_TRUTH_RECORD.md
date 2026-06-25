# Sam/Hermes Setup Truth Record

Generated: 2026-06-25

This document is a factual handoff record for Shawn's Hermes agent. It explains what Sam/Hermes is, where the stack lives, how it was built, what each feature does, and how to re-create or verify the setup later.

It is intentionally written as a durable source of truth, not a marketing document.

## Core Identity

Sam/Hermes is Shawn's advanced local-agent stack.

ModernClaw remains the beginner-facing local AI app. Sam/Hermes is the advanced workspace for local memory, reusable skills, permission policy, audited runs, evals, research workflows, and gated self-improvement experiments.

The stack is designed to be local-first and auditable:

- Durable memory belongs in GBrain.
- Repeatable procedures belong in Hermes skills.
- Risky actions are constrained by policy.
- Important work creates run folders.
- Outputs are scored by local evals.
- Self-improvement work is proposal-first and isolated from the main worktree.

## Repository And Installed Paths

Primary repo:

```text
/Users/shawn/Desktop/projects/sam-hermes-stack
```

Hermes profile symlink for the advanced stack:

```text
/Users/shawn/.hermes/profiles/sam/advanced-stack
  -> /Users/shawn/Desktop/projects/sam-hermes-stack/advanced-stack
```

Hermes profile symlink for Sam skills:

```text
/Users/shawn/.hermes/profiles/sam/skills/sam-sovereign-agent-stack
  -> /Users/shawn/Desktop/projects/sam-hermes-stack/skills/sam-sovereign-agent-stack
```

User command shim:

```text
/Users/shawn/.local/bin/sam-runner
```

The shim runs:

```text
$HOME/.hermes/profiles/sam/advanced-stack/bin/sam-runner
```

Important profile folders:

```text
/Users/shawn/.hermes/profiles/sam
/Users/shawn/.hermes/profiles/sam/notes
/Users/shawn/.hermes/profiles/sam/agoranet_exports
/Users/shawn/gbrain
```

Security note: the Hermes profile contains private config and auth files. The runner policy explicitly blocks sensitive paths and patterns such as `.ssh`, token, secret, credential, `google_token.json`, `auth.json`, and `auth.lock`.

## Repo Layout

```text
sam-hermes-stack/
  README.md
  advanced-stack/
    README.md
    bin/
      sam-runner
      test-runner
      test-runner-baseline
    docs/
      ARCHITECTURE.md
      FOUR_LAYER_STACK.md
      ROADMAP.md
      HERMES_SETUP_TRUTH_RECORD.md
      SHAWN_TRAINING_PLAN.md
    evals/
      folder-analysis.json
      gbrain-curation.json
      literature-scan.json
      markdown-export.json
      permission-denial.json
      research-brief.json
      research-packet.json
      release-approval.json
      self-improvement.json
    permissions/
      policy.json
    runs/
    tests/
      fixtures/
      test_runner.py
  skills/
    sam-sovereign-agent-stack/
      document-review/
      evaluation-harness/
      folder-analysis/
      gbrain-curator/
      literature-scan/
      markdown-pdf-export/
      research-brief/
      research-packet/
      release-approval/
      self-improvement-loop/
```

## Four-Layer Model

### Memory Layer: GBrain

GBrain is the durable memory layer.

It should store facts and notes that are worth reusing after a chat ends:

- project facts
- architecture decisions
- setup notes
- reusable procedures
- research summaries
- lessons learned

Sam should search or query GBrain before recreating prior research or writing overlapping durable notes.

### Execution Layer: Hermes Skills

Hermes skills are reusable procedural instructions.

The Sam-specific skill category lives at:

```text
~/.hermes/profiles/sam/skills/sam-sovereign-agent-stack/
```

Current skill folders:

- `document-review`
- `evaluation-harness`
- `folder-analysis`
- `gbrain-curator`
- `literature-scan`
- `markdown-pdf-export`
- `research-brief`
- `research-packet`
- `release-approval`
- `self-improvement-loop`

### Validation Layer: Local Evals

Eval definitions live under:

```text
~/.hermes/profiles/sam/advanced-stack/evals/
```

Each eval scores concrete evidence, such as files created, sections present, policy decisions, and run status. Eval results are written as `eval-result.json` with score, max score, pass threshold, per-criterion evidence, and pass/fail status.

### Optimization Layer: Gated Self-Improvement

Self-improvement is intentionally constrained.

The current loop can:

- write a proposal packet
- generate deterministic candidate patches for supported families
- evaluate a patch in an isolated git worktree
- run the baseline regression suite inside the candidate worktree
- record results

It does not merge, push, deploy, or mutate the main worktree.

Explicit Shawn approval before merge, push, deploy, or release is recorded through the `release-approval` workflow. That workflow writes approval evidence and a risk review, but it does not perform the follow-on action itself.

## Permission Policy

Policy file:

```text
~/.hermes/profiles/sam/advanced-stack/permissions/policy.json
```

Current policy version:

```text
version: 2
profile: sam
updated: 2026-06-24
```

Allowed read roots:

```text
~/Desktop/projects
~/gbrain
~/brain
~/.hermes/profiles/sam
~/.hermes/hermes-agent
```

Allowed write roots:

```text
~/Desktop/projects
~/.hermes/profiles/sam/advanced-stack
~/.hermes/profiles/sam/notes
~/.hermes/profiles/sam/agoranet_exports
```

Allowed skill roots:

```text
~/.hermes/profiles/sam/skills/sam-sovereign-agent-stack
```

Disallowed path patterns:

```text
**/.ssh/**
**/*token*
**/*secret*
**/*credential*
**/google_token.json
**/auth.json
**/auth.lock
```

Commands or actions requiring human approval:

```text
git push
git reset --hard
rm -rf
deploy
release
publish
rotate credentials
delete user data
modify production systems
purchase services
```

The runner enforces policy at runtime:

- `folder-analysis` and Markdown source reads are checked against allowed read roots.
- Run folders and durable `--out-dir` exports are checked against allowed write roots.
- Disallowed path patterns override allowed roots.
- Worktree evaluation blocks commands matching `requires_human_approval` unless `--approve` is supplied.

Policy can be tested without running a workflow:

```bash
sam-runner check-policy --command "git push origin main"
sam-runner check-policy --write-path ~/Desktop/projects/out
sam-runner check-policy --read-path ~/.ssh/id_rsa
```

## Runner Commands

Primary command:

```bash
sam-runner
```

Equivalent full path:

```bash
~/.hermes/profiles/sam/advanced-stack/bin/sam-runner
```

Supported workflow command shape:

```bash
sam-runner run <workflow> [options]
```

Supported workflows:

- `folder-analysis`
- `markdown-pdf-export`
- `gbrain-curator`
- `self-improvement-loop`
- `patch-proposal`
- `release-approval`
- `research-brief`
- `literature-scan`
- `research-packet`

Supported maintenance commands:

- `sam-runner cleanup-runs`
- `sam-runner check-policy`
- `sam-runner doctor`

## Workflow Details

### Folder Analysis

Purpose: Review a folder inside allowed read roots and produce an auditable project/file inventory.

Example:

```bash
sam-runner run folder-analysis \
  --path ~/.hermes/profiles/sam/advanced-stack \
  --eval folder-analysis
```

Key outputs:

- `request.json`
- `request.md`
- `policy-decision.json`
- `analysis.json`
- `artifacts.md`
- `eval-result.json`
- `summary.md`
- `actions.jsonl`

Policy behavior:

- Allowed paths are analyzed.
- Forbidden paths are denied and scored accordingly.
- Sensitive roots and disallowed filename patterns are blocked.

### Markdown/PDF Export

Purpose: Create Markdown artifacts and optionally export them to PDF.

Example:

```bash
sam-runner run markdown-pdf-export \
  --title "Shareable Note" \
  --content "# Shareable Note" \
  --eval markdown-export \
  --pdf
```

Durable export example:

```bash
sam-runner run markdown-pdf-export \
  --title "Shareable Note" \
  --content "# Shareable Note" \
  --out-dir ~/.hermes/profiles/sam/notes
```

Key behavior:

- Inline Markdown content does not need read permission.
- `--source` reads are policy checked.
- `--pdf` uses the local document exporter script when available.
- `--out-dir` is policy checked against allowed write roots.
- PDF export failures are recorded in artifacts and summaries.

Primary PDF script:

```text
/Users/shawn/.codex/skills/document-exporter/scripts/md_to_pdf.py
```

### GBrain Curator

Purpose: Prepare durable GBrain notes safely.

Example dry run:

```bash
sam-runner run gbrain-curator \
  --title "Sam Runner GBrain Note" \
  --slug sam-runner-gbrain-note \
  --tags sam,hermes,gbrain \
  --content "# Sam Runner GBrain Note" \
  --eval gbrain-curation
```

Durable write:

```bash
sam-runner run gbrain-curator \
  --title "Sam Runner GBrain Note" \
  --slug sam-runner-gbrain-note \
  --tags sam,hermes,gbrain \
  --content "# Sam Runner GBrain Note" \
  --eval gbrain-curation \
  --write
```

Key behavior:

- Searches GBrain before proposing a note.
- Writes a proposed Markdown note in the run folder.
- Blocks configured sensitive text patterns.
- Defaults to dry-run.
- Writes to GBrain only when `--write` is supplied.

### Research Brief

Purpose: Create a structured research brief from context notes or a prior literature scan.

Example:

```bash
sam-runner run research-brief \
  --topic "GBrain, OpenSkills, Eureka, and Karpathy-style self-improvement loops" \
  --audience "Shawn" \
  --eval research-brief
```

With a scan:

```bash
sam-runner run research-brief \
  --topic "local-first AI memory systems" \
  --audience "Shawn" \
  --scan-run /path/to/literature-scan-run \
  --eval research-brief
```

Key outputs:

- `brief.md`
- `source-notes.md`
- `open-questions.md`
- `artifacts.json`
- `eval-result.json`

### Literature Scan

Purpose: Discover and structure source leads for research.

Supported databases:

- OpenAlex
- PubMed
- arXiv
- local fixtures

OpenAlex example:

```bash
sam-runner run literature-scan \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --eval literature-scan
```

PubMed example:

```bash
sam-runner run literature-scan \
  --topic "machine learning clinical decision support" \
  --domain "biomedical" \
  --database pubmed \
  --limit 8 \
  --eval literature-scan
```

arXiv example:

```bash
sam-runner run literature-scan \
  --topic "retrieval augmented generation agents" \
  --domain "computer science" \
  --database arxiv \
  --limit 8 \
  --eval literature-scan
```

Enrichment options:

- `--enrich-crossref`
- `--crossref-fixture`
- `--enrich-semantic-scholar`
- `--semantic-scholar-fixture`

Environment variables:

```text
SAM_RUNNER_NCBI_EMAIL
SEMANTIC_SCHOLAR_API_KEY
```

Key outputs:

- `source-table.md`
- `papers.json`
- `search-strategy.md`
- `evidence-map.md`
- `excluded-sources.md`
- `crossref-enrichment.json` when requested
- `semantic-scholar-enrichment.json` when requested
- `artifacts.json`
- `eval-result.json`

Source quality scoring:

- Every source receives a quality score and label.
- Scores are heuristic and require human review.
- Peer-reviewed status is inferred from available metadata and must be checked before high-stakes use.

Live API tests are opt-in because upstream services can rate-limit, timeout, or change behavior.

### Research Packet

Purpose: Chain literature scan, research brief, synthesis, export, optional PDF, and optional GBrain curation into one complete research packet.

Example:

```bash
sam-runner run research-packet \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --enrich-semantic-scholar \
  --pdf \
  --eval research-packet
```

Key outputs:

- parent `research-packet` run folder
- child `literature-scan` run folder
- child `research-brief` run folder
- optional child `gbrain-curator` run folder
- `packet-summary.md`
- `packet-synthesis.md`
- `packet-synthesis.json`
- `packet-export.md`
- `packet-export.pdf` when requested
- `gbrain-review.md`
- `artifacts.json`
- `eval-result.json`

Synthesis includes:

- executive summary
- read-first recommendations
- claims/evidence table
- evidence gaps

Packet export includes:

- human review checklist
- compact print-friendly source highlights
- citation context
- source table
- evidence map
- brief

Durable GBrain write rule:

- `--write` alone does not write to GBrain.
- `--write` without `--approve-gbrain-write` creates `gbrain-review.md` and records a skipped write.
- Actual durable GBrain write requires both `--write` and `--approve-gbrain-write`.

Approved write example:

```bash
sam-runner run research-packet \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --eval research-packet \
  --write \
  --approve-gbrain-write
```

### Patch Proposal

Purpose: Convert a supported improvement request into a deterministic patch packet.

Example:

```bash
sam-runner run patch-proposal \
  --target runner \
  --proposal "Improve markdown export error handling"
```

Outputs:

- `proposal.md`
- `risk-review.md`
- `recommended-test-command.md`
- `candidate.patch`
- `artifacts.json`

Supported patch families:

- `markdown-export-error-reporting`
- `gbrain-curator-error-reporting`
- `roadmap-progress-note`

Patch generation is intentionally narrow. Unsupported requests produce no patch rather than guessing broad code changes.

### Self-Improvement Loop

Purpose: Evaluate bounded candidate patches without mutating the main worktree.

Proposal-only example:

```bash
sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Improve markdown export error handling"
```

Worktree evaluation example:

```bash
sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Evaluate a bounded runner patch" \
  --execute-worktree \
  --patch-file /path/to/change.patch
```

Behavior:

- Records baseline result.
- Creates an isolated candidate worktree when requested.
- Applies the candidate patch in that worktree.
- Runs `test-runner-baseline`.
- Records candidate result.
- Does not merge, push, deploy, delete, or mutate the main worktree.

Commands matching policy approval phrases are blocked unless `--approve` is supplied.

The `release-approval` workflow now records the explicit human approval gate before merge, push, deploy, or release. It passes only when `--approve` is supplied and records that it did not mutate source files or perform the risky follow-on action.

### Cleanup Runs

Purpose: Prevent local run folders from piling up.

Dry-run:

```bash
sam-runner cleanup-runs --keep 100
```

Delete old candidates:

```bash
sam-runner cleanup-runs --keep 100 --delete
```

Behavior:

- Dry-run by default.
- Keeps the newest run folders according to `--keep`.
- Deletes only when `--delete` is supplied.
- Supports `--older-than-days`.

### Doctor

Purpose: Check whether the Sam/Hermes stack is wired correctly before deeper work.

Command:

```bash
sam-runner doctor
```

Checks:

- permission policy file
- run-folder write access
- required eval definitions
- required skill files
- PDF exporter availability
- GBrain CLI and repo availability
- run-folder count
- git status

## Testing And Verification

Full hermetic suite:

```bash
advanced-stack/bin/test-runner
```

Non-recursive baseline suite:

```bash
advanced-stack/bin/test-runner-baseline
```

The baseline suite is used inside self-improvement candidate worktrees. It skips recursive worktree tests so self-improvement does not call itself indefinitely.

Opt-in live and external suite:

```bash
SAM_RUNNER_RUN_OPTIN_TESTS=1 advanced-stack/bin/test-runner
```

Opt-in coverage includes:

- real PDF exporter when available
- real `gbrain put` / `get` / `delete`
- approved durable `research-packet` to GBrain
- live OpenAlex lookup
- live PubMed lookup
- live arXiv lookup
- live Crossref enrichment
- live Semantic Scholar enrichment when `SEMANTIC_SCHOLAR_API_KEY` is configured

Live tests skip gracefully when required tools, credentials, or upstream services are unavailable.

Recent verification state:

- `advanced-stack/bin/test-runner` passed.
- `advanced-stack/bin/test-runner-baseline` passed.
- Targeted opt-in live integration tests passed with graceful external-service skips where appropriate.

## GBrain Durability Rules

Use GBrain for memory that should survive the current chat and be reused later.

Do not write every temporary thought to GBrain. Prefer durable notes for:

- stable architecture decisions
- setup truths
- reusable workflows
- research packets after review
- lessons learned from debugging
- environment facts that would be expensive to rediscover

Dry-run first is the default pattern.

For `gbrain-curator`, durable write requires:

```text
--write
```

For `research-packet`, durable write requires:

```text
--write --approve-gbrain-write
```

## Current Git Checkpoints

Recent commits:

```text
4559121 Add opt-in live integration coverage
5cf623b Enforce policy and expand runner eval coverage
06d512c Add research packet GBrain review gate
b5b1723 Add research packet synthesis
21d52f4 Add source quality scoring
b97981c Add arXiv literature scan connector
a763a41 Add research packet export artifacts
4c7cfd7 Add research packet workflow
5b1dfa3 Add PubMed literature scan connector
c429a88 Add run cleanup maintenance command
904a29f Refresh advanced stack status docs
881c44d Add Crossref enrichment for literature scans
```

## What Is Still Left To Build

Operational adoption work:

- Use `gbrain-curator` consistently for durable notes.
- Use `folder-analysis` for project reviews.
- Use `document-review` for PDFs, Markdown, transcripts, and notes.
- Use `markdown-pdf-export` for shareable artifacts.
- Write run summaries into `runs/` for important work.

Useful future polish:

- Add easier visibility into recent runs and cleanup needs.
- Add retry/backoff behavior to normal live scholarly workflow runs.
- Walk Shawn through `SHAWN_TRAINING_PLAN.md` and capture follow-up questions.

## Rebuild Checklist

If this setup needs to be recreated:

1. Clone or restore the repo at:

```text
/Users/shawn/Desktop/projects/sam-hermes-stack
```

2. Recreate the Hermes symlink:

```bash
ln -sfn /Users/shawn/Desktop/projects/sam-hermes-stack/advanced-stack \
  /Users/shawn/.hermes/profiles/sam/advanced-stack
```

3. Recreate the skills symlink:

```bash
ln -sfn /Users/shawn/Desktop/projects/sam-hermes-stack/skills/sam-sovereign-agent-stack \
  /Users/shawn/.hermes/profiles/sam/skills/sam-sovereign-agent-stack
```

4. Recreate the command shim if missing:

```bash
mkdir -p /Users/shawn/.local/bin
```

Shim content:

```sh
#!/bin/sh
exec "$HOME/.hermes/profiles/sam/advanced-stack/bin/sam-runner" "$@"
```

5. Ensure the shim is executable:

```bash
chmod +x /Users/shawn/.local/bin/sam-runner
```

6. Verify policy:

```bash
sam-runner check-policy --write-path ~/.hermes/profiles/sam/advanced-stack
sam-runner check-policy --command "git push origin main"
```

7. Run the hermetic suites:

```bash
advanced-stack/bin/test-runner
advanced-stack/bin/test-runner-baseline
```

8. Optionally run live integration tests:

```bash
SAM_RUNNER_RUN_OPTIN_TESTS=1 advanced-stack/bin/test-runner
```

9. Confirm GBrain is available before durable memory tests:

```bash
gbrain list
```

10. Confirm Semantic Scholar enrichment before frequent use:

```bash
echo "$SEMANTIC_SCHOLAR_API_KEY"
```

Do not print or store secrets in run artifacts or docs.

## Operating Principles For Hermes

Hermes should treat this stack as Shawn's local sovereign agent control plane.

Hermes should:

- prefer local files and GBrain over cloud memory
- search existing memory before creating duplicate durable notes
- use runner workflows for repeatable tasks
- write artifacts and eval results for important work
- dry-run before durable writes
- use `sam-runner doctor` before major build sessions
- require explicit approval before risky actions
- keep ModernClaw beginner-focused and keep advanced automation in Sam/Hermes

Hermes should not:

- push, release, deploy, or delete user data without explicit approval
- write sensitive secrets into GBrain or run artifacts
- treat source-quality scores as proof
- treat live scholarly API results as comprehensive research
- merge candidate self-improvement patches automatically

The practical identity is simple:

Sam/Hermes is not just a chatbot. It is a local, policy-aware, auditable agent workspace for Shawn.
