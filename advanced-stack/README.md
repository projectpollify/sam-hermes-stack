# Sam Advanced Agent Stack

Last updated: 2026-06-24

This profile-owned workspace is the control plane for Sam's advanced local-agent infrastructure.

ModernClaw stays beginner-focused. Sam/Hermes carries the advanced stack:

- GBrain as durable memory
- Hermes skills as reusable execution procedures
- scoped permission policy
- run logs and artifacts
- local evals
- gated self-improvement experiments

## Layout

```text
advanced-stack/
  README.md
  docs/
    ROADMAP.md
    ARCHITECTURE.md
    SHAWN_TRAINING_PLAN.md
  permissions/
    policy.json
  evals/
    folder-analysis.json
    gbrain-curation.json
    literature-scan.json
    markdown-export.json
    permission-denial.json
    research-brief.json
    release-approval.json
    self-improvement.json
  runs/
  logs/
```

## Operating Order

1. Use GBrain for durable knowledge.
2. Use Hermes skills for repeatable procedures.
3. Enforce path and command permissions before action.
4. Log important runs.
5. Run evals before self-improvement.
6. Require human approval before merge, push, deploy, or destructive actions.

## Skill Category

The matching Hermes skills live at:

```text
~/.hermes/profiles/sam/skills/sam-sovereign-agent-stack/
```

## Current Status

This is a working local runner stack, not a full autonomous runtime.

The runner lives at:

```text
~/.hermes/profiles/sam/advanced-stack/bin/sam-runner
```

Regression tests live at:

```text
~/.hermes/profiles/sam/advanced-stack/bin/test-runner
~/.hermes/profiles/sam/advanced-stack/bin/test-runner-baseline
```

Run the full suite with:

```bash
~/.hermes/profiles/sam/advanced-stack/bin/test-runner
```

`test-runner-baseline` is the non-recursive suite used by the self-improvement proposal workflow to record a baseline without invoking itself again.

Current supported workflows:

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

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run research-brief \
  --topic "GBrain, OpenSkills, Eureka, and Karpathy-style self-improvement loops" \
  --audience "Shawn" \
  --eval research-brief

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run literature-scan \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --enrich-semantic-scholar \
  --eval literature-scan

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run literature-scan \
  --topic "machine learning clinical decision support" \
  --domain "biomedical" \
  --database pubmed \
  --limit 8 \
  --eval literature-scan

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run literature-scan \
  --topic "retrieval augmented generation agents" \
  --domain "computer science" \
  --database arxiv \
  --limit 8 \
  --eval literature-scan

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run patch-proposal \
  --target runner \
  --proposal "Improve markdown export error handling"

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Improve markdown export error handling"

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run release-approval \
  --approval-scope merge \
  --target main \
  --proposal "Approve merge after regression tests pass" \
  --eval release-approval \
  --approve

~/.hermes/profiles/sam/advanced-stack/bin/sam-runner run research-packet \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --enrich-semantic-scholar \
  --pdf \
  --eval research-packet
```

Maintenance commands:

```bash
~/.hermes/profiles/sam/advanced-stack/bin/sam-runner cleanup-runs --keep 100
~/.hermes/profiles/sam/advanced-stack/bin/sam-runner cleanup-runs --keep 100 --delete
~/.hermes/profiles/sam/advanced-stack/bin/sam-runner doctor
```

`cleanup-runs` is dry-run by default. It only deletes old run folders when `--delete` is supplied.

`doctor` checks policy, run-folder write access, required evals, required skills, PDF exporter availability, GBrain availability, run-folder count, and git status.

The runner can:

- load `permissions/policy.json`
- write a run folder under `runs/`
- execute the `folder-analysis` workflow
- execute the `markdown-pdf-export` workflow
- execute the `gbrain-curator` workflow
- execute the `research-brief` workflow
- execute the `literature-scan` workflow with OpenAlex, PubMed, arXiv, optional Crossref enrichment, and optional Semantic Scholar citation context
- execute the `research-packet` workflow to chain literature scan to research brief to optional GBrain curation and packet export
- execute the `patch-proposal` workflow for supported deterministic patch families
- execute the `self-improvement-loop` workflow in proposal-only or isolated worktree-evaluation mode
- execute the `release-approval` workflow to record explicit Shawn approval before merge, push, deploy, or release
- list or delete old run folders with `cleanup-runs`
- check stack health with `doctor`
- evaluate the result against `evals/folder-analysis.json`
- evaluate Markdown/PDF artifacts against `evals/markdown-export.json`
- evaluate GBrain note proposals against `evals/gbrain-curation.json`
- evaluate research briefs against `evals/research-brief.json`
- evaluate literature scans against `evals/literature-scan.json`
- evaluate research packets against `evals/research-packet.json`
- evaluate self-improvement proposals against `evals/self-improvement.json`
- evaluate explicit approval gates against `evals/release-approval.json`

`gbrain-curator` defaults to dry-run. It only writes to GBrain when `--write` is explicitly supplied.

`literature-scan` can run from live OpenAlex, PubMed, or arXiv data, or from local fixtures. It gives each source a transparent quality score with reasons and cautions. With `--enrich-crossref`, DOI-bearing sources are enriched with Crossref metadata while failures are logged without failing the whole scan. With `--enrich-semantic-scholar`, DOI/PMID/URL-backed sources get citation-context metadata when Semantic Scholar is available.

`research-packet` now writes `packet-synthesis.md` with an executive summary, read-first recommendations, claims/evidence table, and evidence gaps. The packet export includes that synthesis, a human review checklist, compact print-friendly source highlights, citation context, a compact source table with a link to the full source table, evidence map, and brief.

Durable research-packet writes to GBrain require two explicit choices: `--write` and `--approve-gbrain-write`. Supplying `--write` by itself creates `gbrain-review.md`, records the skipped write, and leaves GBrain unchanged.

`release-approval` creates an approval packet for merge, push, deploy, or release decisions. It passes only when `--approve` is supplied, and it does not perform the follow-on action itself.

For PubMed/NCBI usage, set `SAM_RUNNER_NCBI_EMAIL` in the shell environment when running frequent scans.
For frequent Semantic Scholar usage, set `SEMANTIC_SCHOLAR_API_KEY` in the shell environment.

Shawn's hands-on learning path lives in `docs/SHAWN_TRAINING_PLAN.md`.
