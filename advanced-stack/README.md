# Sam Advanced Agent Stack

Last updated: 2026-06-23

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
  permissions/
    policy.json
  evals/
    folder-analysis.json
    gbrain-curation.json
    markdown-export.json
    permission-denial.json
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

This is a working first runner slice, not a full automation runtime.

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
```

The runner can:

- load `permissions/policy.json`
- write a run folder under `runs/`
- execute the `folder-analysis` workflow
- execute the `markdown-pdf-export` workflow
- execute the `gbrain-curator` workflow
- execute the `self-improvement-loop` workflow in proposal-only mode
- evaluate the result against `evals/folder-analysis.json`
- evaluate Markdown/PDF artifacts against `evals/markdown-export.json`
- evaluate GBrain note proposals against `evals/gbrain-curation.json`
- evaluate self-improvement proposals against `evals/self-improvement.json`

`gbrain-curator` defaults to dry-run. It only writes to GBrain when `--write` is explicitly supplied.

The next implementation step is to add opt-in GBrain write tests or expand the gated self-improvement design beyond proposal-only mode.
