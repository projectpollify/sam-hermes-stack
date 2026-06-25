# Sam/Hermes Remaining Work Plan

Last updated: 2026-06-25

## Purpose

This document records the remaining Sam/Hermes work after the core stack build.

The main runner, evals, research workflows, GBrain gates, approval gate, PDF export polish, cleanup command, doctor command, and Shawn training plan are now in place. The remaining work is about making the system easier to use, easier to trust, and easier to maintain over time.

## Current State

Sam/Hermes currently has:

- durable GBrain memory support
- Sam-specific Hermes skills
- `sam-runner` workflows
- permission policy enforcement
- run folders and audit artifacts
- local eval scorecards
- folder analysis
- Markdown/PDF export
- GBrain curation
- literature scan
- research brief
- research packet
- patch proposal
- self-improvement worktree evaluation
- Shawn approval gate
- run cleanup
- stack health checks through `sam-runner doctor`
- a hands-on Shawn training plan

The remaining work should not change the core safety philosophy:

- dry-run first for risky actions
- write durable memory only after review
- never auto-merge or auto-push self-improvement changes
- keep ModernClaw beginner-focused
- keep advanced automation inside Sam/Hermes

## 1. Walk Through Shawn's Training Plan

### Why This Matters

The stack is now capable, but Shawn still needs hands-on fluency with it.

The training plan exists at:

```text
advanced-stack/docs/SHAWN_TRAINING_PLAN.md
```

The next step is to run through that plan with real commands and real run folders. This will reveal which parts are clear, which parts are awkward, and which parts need better docs or command ergonomics.

### Work To Do

- Run Lesson 1 through Lesson 10 from `SHAWN_TRAINING_PLAN.md`.
- Use fixture-backed commands first so training is deterministic.
- Open the generated run folders and inspect the key files.
- Capture any confusing command names, missing explanations, or awkward workflows.
- Update docs immediately when a confusing point is discovered.

### Expected Outputs

- A completed training walkthrough.
- A short list of Shawn's questions.
- Follow-up documentation patches based on those questions.
- Possible small runner improvements if training exposes friction.

### Definition Of Done

This item is done when Shawn can explain and run the following without guessing:

- `sam-runner doctor`
- `folder-analysis`
- `markdown-pdf-export`
- `gbrain-curator`
- `literature-scan`
- `research-packet`
- `check-policy`
- `patch-proposal`
- `self-improvement-loop`
- `release-approval`
- `cleanup-runs`

## 2. Add Recent Run Visibility

### Why This Matters

Run folders are useful, but they are not easy to browse manually once there are many of them.

Right now, Shawn has to open Finder or use shell commands to figure out what just happened. A simple recent-runs view would make the system feel much more usable.

### Proposed Feature

Add a command such as:

```bash
sam-runner recent
```

or:

```bash
sam-runner list-runs
```

### Work To Do

- List the newest run folders.
- Show workflow name.
- Show pass/fail status when `eval-result.json` exists.
- Show score when available.
- Show run timestamp.
- Show run directory path.
- Include a `--limit` option.
- Optionally include a `--workflow` filter.

### Expected Output Shape

The command should emit JSON first, matching the runner's current machine-readable style:

```json
{
  "runs_dir": "...",
  "count": 10,
  "runs": [
    {
      "name": "20260625-...",
      "workflow": "research-packet",
      "passed": true,
      "score": 12,
      "max_score": 12,
      "path": "..."
    }
  ]
}
```

### Tests To Add

- Recent-runs command returns newest runs first.
- Missing `eval-result.json` is handled gracefully.
- `--limit` works.
- `--workflow` filter works if implemented.

### Definition Of Done

This item is done when Shawn can quickly answer:

- What did Sam just run?
- Did it pass?
- Where is the run folder?
- What was the latest research packet/folder analysis/export?

## 3. Improve Live Scholarly API Reliability

### Why This Matters

Fixture-backed tests are strong, but real research depends on live services:

- OpenAlex
- PubMed
- arXiv
- Crossref
- Semantic Scholar

Live APIs can rate-limit, time out, return partial results, or change behavior. The runner already handles some failures, but it should become more resilient before Shawn relies on live research packets heavily.

### Work To Do

- Add retry/backoff around live API calls.
- Treat temporary HTTP failures differently from bad requests.
- Record retry attempts in artifacts or logs.
- Preserve partial results when enrichment fails.
- Add clearer user-facing failure messages.
- Keep fixture-backed behavior deterministic.

### Suggested Retry Policy

- Retry transient failures only.
- Use short exponential backoff.
- Cap retries to avoid long hangs.
- Do not retry permanent errors such as malformed requests.

Transient examples:

- HTTP 429
- HTTP 500
- HTTP 502
- HTTP 503
- HTTP 504
- timeout
- connection reset

### Tests To Add

- Fixture or mocked transient failure succeeds after retry.
- Permanent failure does not retry forever.
- Enrichment failure does not destroy the whole packet when base scan succeeded.
- Retry metadata is recorded.

### Definition Of Done

This item is done when live research runs are less fragile and failures tell Shawn what happened clearly.

## 4. Smooth The GBrain Review-To-Write Flow

### Why This Matters

The current GBrain gate is safe, but the workflow is still a little awkward.

For research packets, durable GBrain writes require:

```text
--write --approve-gbrain-write
```

That is intentionally explicit, but it means Shawn may need to rerun a packet after reviewing it. A smoother review-to-write flow would keep the safety gate while reducing friction.

### Possible Approaches

Option A: Keep Current Flow And Improve Docs

- Leave the command behavior unchanged.
- Add clearer review instructions.
- Add examples in the training plan.

Option B: Add A Follow-Up Write Command

Create a command that writes an already-reviewed packet:

```bash
sam-runner approve-gbrain-packet --run-dir <research-packet-run>
```

or:

```bash
sam-runner write-reviewed-packet --run-dir <research-packet-run>
```

Option C: Add A Review Status Artifact

- Keep `gbrain-review.md`.
- Add a small approval artifact.
- Require that approval artifact before writing.

### Work To Do

- Decide whether rerunning is acceptable or too clunky.
- If adding a follow-up command, define exactly what it reads and writes.
- Make sure sensitive text checks still run before durable storage.
- Make sure duplicate GBrain search still happens before writing.
- Add tests for approved and unapproved paths.

### Definition Of Done

This item is done when Shawn can review a research packet, approve it, and write it to GBrain without confusion while preserving the human approval gate.

## 5. Create A Short Operator Playbook

### Why This Matters

The training plan teaches Shawn how the system works. An operator playbook should be shorter and more practical.

It should answer:

```text
When Shawn asks for X, run Y.
```

This helps both Shawn and Hermes choose the right workflow quickly.

### Proposed Document

Create:

```text
advanced-stack/docs/OPERATOR_PLAYBOOK.md
```

### Suggested Sections

- Project audit
- Folder analysis
- Markdown/PDF export
- GBrain note proposal
- Research brief
- Research packet
- Durable research packet write
- Patch proposal
- Self-improvement evaluation
- Approval before merge/release
- Cleanup
- Doctor check

### Example Entry

```text
Need: Research a topic with scholarly sources.
Run: sam-runner run research-packet ...
Review: packet-summary.md, packet-synthesis.md, packet-export.md, gbrain-review.md
Do not: write to GBrain unless Shawn explicitly approves.
```

### Definition Of Done

This item is done when a future agent can read the playbook and pick the right workflow without needing the whole architecture doc.

## Recommended Order

Recommended next build order:

1. Add `sam-runner recent` or `sam-runner list-runs`.
2. Walk through Shawn's training plan using real runs.
3. Create `OPERATOR_PLAYBOOK.md` from the training lessons.
4. Improve live scholarly API retry/backoff.
5. Smooth the GBrain review-to-write flow if training shows the current flow is too awkward.

This order gives Shawn better visibility first, then turns real training friction into better documentation and features.

## Parking Lot

Useful but lower-priority ideas:

- `sam-runner status` as a more human-readable version of `doctor`.
- Better Finder-friendly shortcuts to latest run folders.
- Optional PDF export for status/training docs.
- More patch proposal families.
- More domain-specific research connectors.
- A profile-level daily or weekly maintenance reminder.

## Tomorrow Start Point

Start with:

```bash
cd /Users/shawn/Desktop/projects/sam-hermes-stack
sam-runner doctor
sam-runner cleanup-runs --keep 100
```

Then build:

```text
sam-runner recent
```

After that, begin Lesson 1 of `SHAWN_TRAINING_PLAN.md`.
