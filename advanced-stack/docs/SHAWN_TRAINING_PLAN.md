# Shawn Training Plan For Sam/Hermes

Last updated: 2026-06-24

## Purpose

This plan teaches Shawn how to understand and use the Sam/Hermes advanced stack without needing to learn everything at once.

The goal is practical fluency:

- know what each layer is for
- run common workflows safely
- read run folders and eval results
- decide when to write to GBrain
- use research packets
- understand self-improvement and approval gates
- keep the system healthy

## Mental Model

Sam/Hermes is not the beginner ModernClaw app.

It is the advanced local-agent workspace:

- GBrain is durable memory.
- Hermes skills are reusable procedures.
- `sam-runner` turns procedures into repeatable workflows.
- Evals score whether a workflow did what it was supposed to do.
- Permissions and approval gates stop risky actions from happening casually.

## Week 1: Basic Orientation

### Lesson 1: Find The Stack

Read:

- `README.md`
- `advanced-stack/README.md`
- `advanced-stack/docs/ARCHITECTURE.md`

Run:

```bash
cd /Users/shawn/Desktop/projects/sam-hermes-stack
sam-runner doctor
```

You should understand:

- where the repo lives
- where run folders are created
- why ModernClaw and Sam/Hermes are separate
- what `sam-runner doctor` checks

### Lesson 2: Read A Run Folder

Run:

```bash
sam-runner run folder-analysis \
  --path ~/.hermes/profiles/sam/advanced-stack \
  --eval folder-analysis
```

Open the returned run folder and inspect:

- `request.md`
- `actions.jsonl`
- `artifacts.md`
- `eval-result.json`
- `summary.md`

You should understand:

- what was requested
- what the runner did
- what artifact was created
- why the eval passed or failed

### Lesson 3: Create Markdown And PDF Artifacts

Run:

```bash
sam-runner run markdown-pdf-export \
  --title "Training Export Test" \
  --content "# Training Export Test\n\nThis verifies artifact creation." \
  --eval markdown-export \
  --pdf
```

You should understand:

- Markdown is the source of truth
- PDF is generated from Markdown
- failures are recorded in `artifacts.json` and `summary.md`

## Week 2: Memory And Research

### Lesson 4: GBrain Dry Run

Run:

```bash
sam-runner run gbrain-curator \
  --title "Training GBrain Dry Run" \
  --slug training-gbrain-dry-run \
  --tags sam,training,gbrain \
  --content "# Training GBrain Dry Run\n\nThis is a dry run note." \
  --eval gbrain-curation
```

You should understand:

- dry run is the default
- GBrain writes require `--write`
- sensitive text can block writes
- search happens before proposed durable memory

### Lesson 5: Literature Scan

Run fixture-backed first:

```bash
sam-runner run literature-scan \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --fixture advanced-stack/tests/fixtures/openalex-literature-scan.json \
  --limit 3 \
  --eval literature-scan
```

Then inspect:

- `source-table.md`
- `papers.json`
- `search-strategy.md`
- `evidence-map.md`
- `eval-result.json`

You should understand:

- source-quality scores help prioritize reading
- scores are not proof
- live scholarly APIs are useful but not comprehensive

### Lesson 6: Research Packet

Run:

```bash
sam-runner run research-packet \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --fixture advanced-stack/tests/fixtures/openalex-literature-scan.json \
  --enrich-semantic-scholar \
  --semantic-scholar-fixture advanced-stack/tests/fixtures/semantic-scholar-literature-scan.json \
  --limit 3 \
  --pdf \
  --eval research-packet
```

Inspect:

- `packet-summary.md`
- `packet-synthesis.md`
- `packet-export.md`
- `packet-export.pdf`
- `gbrain-review.md`

You should understand:

- the packet chains scan to brief to export
- `packet-export.md` is the shareable source
- PDF is generated from the packet export
- GBrain write is separate from packet generation
- durable GBrain write requires `--write --approve-gbrain-write`

## Week 3: Safety And Self-Improvement

### Lesson 7: Policy Checks

Run:

```bash
sam-runner check-policy --command "git push origin main"
sam-runner check-policy --read-path ~/.ssh/id_rsa
sam-runner check-policy --write-path ~/.hermes/profiles/sam/notes
```

You should understand:

- policy checks can be run without performing the action
- risky commands require approval
- secret-like paths are blocked

### Lesson 8: Patch Proposal

Run:

```bash
sam-runner run patch-proposal \
  --target runner \
  --proposal "Improve markdown export error handling"
```

Inspect:

- `proposal.md`
- `risk-review.md`
- `candidate.patch`
- `recommended-test-command.md`

You should understand:

- patch proposals are deterministic for supported families
- unmatched proposals do not guess
- generated patches are evidence, not permission to merge

### Lesson 9: Self-Improvement Loop

Run proposal-only:

```bash
sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Improve markdown export error handling" \
  --eval self-improvement
```

You should understand:

- proposal-only mode records baseline tests
- worktree evaluation is separate and explicit
- the main worktree is not mutated
- no push or merge happens automatically

### Lesson 10: Shawn Approval Gate

Run without approval:

```bash
sam-runner run release-approval \
  --approval-scope merge \
  --target main \
  --proposal "Approve merge after tests pass" \
  --eval release-approval
```

Then run with approval:

```bash
sam-runner run release-approval \
  --approval-scope merge \
  --target main \
  --proposal "Approve merge after tests pass" \
  --eval release-approval \
  --approve
```

You should understand:

- missing approval creates a packet but fails the eval
- `--approve` records explicit approval
- the workflow still does not merge, push, deploy, or release

## Maintenance Routine

Weekly:

```bash
sam-runner doctor
sam-runner cleanup-runs --keep 100
```

When the dry-run cleanup looks reasonable:

```bash
sam-runner cleanup-runs --keep 100 --delete
```

Before committing stack changes:

```bash
advanced-stack/bin/test-runner
advanced-stack/bin/test-runner-baseline
git status --short
```

## Completion Checklist

You are comfortable with the stack when you can:

- explain what GBrain, skills, runner workflows, evals, and approval gates do
- run `sam-runner doctor`
- create and read a run folder
- generate a Markdown/PDF export
- create a research packet
- explain why GBrain writes require approval
- explain why self-improvement does not merge automatically
- clean old run folders
- know when to stop and ask for a human decision
