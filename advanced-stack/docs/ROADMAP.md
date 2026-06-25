# Sam Advanced Stack Roadmap

Last updated: 2026-06-24

## Phase 1: Scaffold

- [x] Keep ModernClaw beginner-focused.
- [x] Keep Sam/Hermes as the advanced stack home.
- [x] Add Sam-specific Hermes skills.
- [x] Add Sam profile control-plane folders.
- [x] Add initial permission policy.
- [x] Add initial eval definitions.

## Phase 2: Manual Operating Discipline

- [ ] Use `gbrain-curator` for durable notes.
- [ ] Use `folder-analysis` for project reviews.
- [ ] Use `document-review` for PDFs, Markdown, transcripts, and notes.
- [ ] Use `markdown-pdf-export` for shareable artifacts.
- [ ] Write run summaries into `runs/` for important tasks.

## Phase 3: Runner

- [x] Build a small local runner for Sam profile workflows.
- [x] Load `permissions/policy.json`.
- [x] Create one run folder per workflow.
- [x] Record commands and artifacts.
- [x] Execute one eval definition.
- [x] Print a concise pass/fail summary.
- [x] Add `markdown-pdf-export` workflow support.
- [x] Add `gbrain-curator` workflow support.
- [x] Add `research-brief` workflow support.
- [x] Add `literature-scan` workflow support with OpenAlex, PubMed, arXiv, Crossref enrichment, and Semantic Scholar citation context.
- [x] Add scan-backed `research-brief` workflow support.
- [x] Add `research-packet` workflow support.
- [x] Add `patch-proposal` workflow support.
- [x] Add guarded self-improvement worktree evaluation.
- [x] Add dry-run-first run folder cleanup.
- [x] Add `doctor` stack health checks.
- [x] Add a reusable test suite for runner behavior.
- [x] Enforce `permissions/policy.json` write roots, disallowed patterns, and human-approval commands at runtime.
- [x] Add `check-policy` subcommand to test paths and commands against the policy.
- [x] Add policy-enforced durable artifact export (`--out-dir`).

## Phase 4: Evals

- [x] Add folder-analysis regression tests with local fixtures.
- [x] Add GBrain dry-run and sensitive-write-block tests.
- [x] Add markdown artifact regression tests.
- [x] Add permission-denial regression tests.
- [x] Add safety checks for secrets and forbidden paths.
- [x] Add research brief regression tests.
- [x] Add literature scan and Crossref fixture regression tests.
- [x] Add Semantic Scholar citation-context fixture regression tests.
- [x] Add research packet regression tests.
- [x] Add self-improvement worktree regression tests.
- [x] Add run-retention cleanup regression tests.
- [x] Add opt-in GBrain write regression test.
- [x] Add PDF export regression test to default suite or opt-in suite.
- [x] Add opt-in live scholarly API regression coverage for OpenAlex, PubMed, arXiv, and Semantic Scholar when configured.
- [x] Add opt-in approved durable `research-packet` to GBrain regression coverage.

## Phase 5: Gated Self-Improvement

- [x] Create temporary branch/worktree workflow.
- [x] Record baseline score.
- [x] Run eval suite after each change.
- [x] Keep only changes that improve score and pass safety checks.
- [x] Block `requires_human_approval` commands during worktree evaluation unless `--approve` is supplied.
- [x] Require Shawn approval before merge or release.
- [x] Add richer proposal families beyond Markdown export error handling (gbrain-curator error reporting, roadmap maintenance note) via a patch-family registry.

## Phase 6: Research Helper

- [x] Create structured research brief workflow.
- [x] Create scholarly literature scan workflow.
- [x] Prefer peer-reviewed source tiers where available.
- [x] Record search strategy, source table, evidence map, limitations, and follow-up questions.
- [x] Add optional Crossref DOI metadata enrichment.
- [x] Add PubMed/NCBI connector for biomedical topics.
- [x] Add Semantic Scholar connector for citation context.
- [x] Connect literature-scan output directly into research-brief.
- [x] Add research-packet workflow that runs scan to brief to optional GBrain note.
- [x] Add research-packet Markdown/PDF export.
- [x] Add arXiv connector for preprints.
- [x] Add richer source-quality scoring.
- [x] Add stronger research packet synthesis.
- [x] Add explicit human review before durable research-packet GBrain writes.
- [x] Add deeper PDF layout polish for long research packet exports.

## Phase 7: Shawn Training

- [x] Create a hands-on training plan for Shawn.
- [ ] Walk through the training plan with real runs.
- [ ] Capture Shawn's questions as future docs improvements.

## Phase 8: Usability And Reliability

- [ ] Add recent-run visibility.
- [ ] Improve live scholarly API retry/backoff.
- [ ] Smooth the GBrain review-to-write flow if training shows the current rerun flow is too awkward.
- [ ] Create a short operator playbook.

Detailed remaining work is tracked in `REMAINING_WORK_PLAN.md`.

## Decisions

- ModernClaw should not absorb this stack as default product behavior.
- GBrain remains core for Sam/Hermes, optional or absent for beginner ModernClaw.
- Self-improvement must wait until evals are real enough to catch regressions.
