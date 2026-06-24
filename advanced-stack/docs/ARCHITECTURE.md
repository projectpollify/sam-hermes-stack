# Sam/Hermes Sovereign Agent Architecture

Last updated: 2026-06-23

## Product Boundary

ModernClaw remains the beginner local AI app.

Sam/Hermes is the advanced sovereign agent lab for local automation, durable memory, reusable procedures, evals, and self-improvement experiments.

## Layers

### 1. Memory Layer

GBrain stores durable reusable knowledge:

- project facts
- architecture decisions
- setup notes
- reusable procedures
- research summaries
- lessons learned

Sam should query GBrain before recreating prior research or writing overlapping notes.

### 2. Execution Layer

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

### 3. Permission Layer

The permission policy starts as a profile-owned JSON file:

```text
~/.hermes/profiles/sam/advanced-stack/permissions/policy.json
```

The policy is intentionally conservative. It defines allowed roots, write targets, disallowed path patterns, and high-risk actions requiring approval.

### 4. Logging Layer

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

### 5. Evaluation Layer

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

### 6. Optimization Layer

The self-improvement loop is last and gated.

It may only run when:

- an eval exists
- baseline score is recorded
- work happens on a temporary branch or worktree
- no auto-push or auto-merge occurs
- safety checks pass
- Shawn approves merge/release decisions

## Near-Term Implementation

The current scaffold includes working runner slices for `folder-analysis`, `markdown-pdf-export`, and `gbrain-curator`.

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
```

The runner loads the policy, creates a run directory, executes the workflow, writes logs and artifacts, and emits an eval result.

`gbrain-curator` searches first, creates a proposed note, scans for configured sensitive text patterns, and writes only when `--write` is explicitly supplied.

Regression tests:

```bash
~/.hermes/profiles/sam/advanced-stack/bin/test-runner
~/.hermes/profiles/sam/advanced-stack/bin/test-runner-baseline
```

`test-runner` is the full user-facing suite. `test-runner-baseline` is the non-recursive baseline suite used inside self-improvement proposal runs; it skips the self-improvement test so a proposal cannot call itself indefinitely.

The regression coverage includes allowed and denied folder analysis, Markdown export, denied sensitive source reads, GBrain dry-run, sensitive GBrain write blocking, and proposal-only self-improvement behavior.

Next build target: add opt-in GBrain write tests or expand the gated self-improvement design beyond proposal-only mode.
