---
name: folder-analysis
description: Use when Sam/Hermes needs to inspect a local folder, summarize its structure, identify project state, or produce a shareable status report without reading unsafe or irrelevant paths.
---

# Folder Analysis

Use this skill for scoped review of project folders and local workspaces.

## Allowed Roots

Default allowed roots for Sam:

- `~/Desktop/projects`
- `~/gbrain`
- `~/.hermes/profiles/sam`
- `~/.hermes/hermes-agent`

Do not analyze unrelated system folders unless Shawn explicitly authorizes that path for the current task.

## Workflow

1. Confirm the requested folder is inside an allowed root.
2. List the top-level structure.
3. Identify project type, entrypoints, docs, config, tests, and build artifacts.
4. Skip high-noise folders: `.git`, `node_modules`, `dist`, `build`, `target`, `venv`, `.pytest_cache`, caches, and logs unless they are directly relevant.
5. Read key docs and config before drawing conclusions.
6. Produce a concise status summary with evidence and next actions.

## Output

Include:

- path reviewed
- likely purpose
- important files
- completed work
- gaps or risks
- recommended next steps

## Verification

- The folder path stayed inside an allowed root.
- Ignored folders did not dominate the review.
- Findings cite concrete files or directories.
- The output distinguishes observed facts from inferences.

