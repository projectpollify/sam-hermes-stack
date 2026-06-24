---
name: gbrain-curator
description: Use when Sam/Hermes needs to search, organize, write, or update durable GBrain knowledge while avoiding duplicate or low-value memory entries.
---

# GBrain Curator

Use this skill when a task depends on durable prior context or creates knowledge worth preserving.

## Workflow

1. Search GBrain before creating a new note.
2. Decide whether the material is durable enough to store.
3. Prefer updating an existing page over creating a duplicate.
4. Write cleaned, structured Markdown with frontmatter.
5. Record the destination slug in the task output or run log.

## Store In GBrain

- project architecture and setup notes
- decisions that should survive sessions
- reusable procedures
- research summaries
- relationship maps between projects, people, systems, and concepts
- lessons learned from failures

## Do Not Store

- secrets, tokens, credentials, private keys, or session cookies
- noisy scratch notes
- unverified claims presented as fact
- temporary task chatter
- duplicate notes that should update an existing page

## Suggested Frontmatter

```markdown
---
type: architecture-note
title: Example Title
updated: '2026-06-23'
tags:
  - hermes
  - sam
---
```

## Verification

- Existing pages were checked first.
- The saved page has a stable slug.
- Sensitive data was excluded.
- The final answer names whether GBrain was searched, updated, or left unchanged.

