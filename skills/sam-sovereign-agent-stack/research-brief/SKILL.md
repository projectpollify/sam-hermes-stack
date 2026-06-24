---
name: research-brief
description: Use when Sam/Hermes needs to turn a topic, question, or supplied context into a structured research brief with assumptions, source limits, open questions, and next actions.
---

# Research Brief

Use this skill for non-code thinking tasks where Shawn wants structure, not just a conversational answer.

## Runner Command

```bash
sam-runner run research-brief \
  --topic "GBrain, OpenSkills, Eureka, and Karpathy-style self-improvement loops" \
  --audience "Shawn" \
  --eval research-brief
```

Optional context notes:

```bash
sam-runner run research-brief \
  --topic "Local agent memory systems" \
  --audience "Shawn" \
  --context "GBrain is already installed for Hermes\nModernClaw should stay beginner-facing"
```

From a literature scan:

```bash
sam-runner run research-brief \
  --topic "Local agent memory systems" \
  --audience "Shawn" \
  --scan-run /path/to/literature-scan-run \
  --eval research-brief
```

## Outputs

- `brief.md`
- `source-notes.md`
- `open-questions.md`
- `artifacts.json`
- `eval-result.json`
- `summary.md`

## Rules

- Name assumptions directly.
- Do not imply external verification if the runner did not browse or inspect sources.
- Use `--scan-run` when a literature-scan run already exists.
- Separate context, analysis, open questions, and next actions.
- Prefer primary sources in later follow-up research.

## Verification

- `eval-result.json` passed `research-brief`.
- `brief.md` includes thesis, context, analysis, assumptions, source limits, open questions, and next actions.
- `source-notes.md` states verification limits.
- `open-questions.md` contains follow-up questions.
