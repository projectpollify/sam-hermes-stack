---
name: markdown-pdf-export
description: Use when Sam/Hermes needs to create clean Markdown reports, handoff documents, project summaries, or PDF exports from Markdown.
---

# Markdown PDF Export

Use this skill to create shareable project artifacts.

## Workflow

1. Write Markdown first.
2. Keep headings, tables, and lists readable in plain text.
3. Save artifacts under the current project or Sam advanced-stack docs unless Shawn chooses another location.
4. Export PDF from the Markdown source only when requested.
5. Verify created files exist and are nonempty.

## Default Output Locations

- Project reports: inside the relevant project repo.
- Sam stack docs: `~/.hermes/profiles/sam/advanced-stack/docs/`
- Run outputs: `~/.hermes/profiles/sam/advanced-stack/runs/<run-id>/`

## Verification

- Markdown file exists.
- PDF file exists and has nonzero size when requested.
- The final answer includes exact paths.

