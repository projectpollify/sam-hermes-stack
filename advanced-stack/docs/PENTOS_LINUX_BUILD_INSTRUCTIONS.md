# Pentos Linux Build Instructions

Last updated: 2026-06-25

These instructions are for rebuilding the Sam/Hermes advanced stack on Shawn's Linux desktop while keeping the Linux agent identity as Pentos.

The goal is not to copy Sam's personality onto Linux. The goal is to give Pentos the same infrastructure Sam has:

- Hermes profile structure
- GBrain durable memory access
- reusable Hermes skills
- advanced-stack runner workflows
- permission policy
- evals
- research workflows
- Markdown/PDF export
- approval-gated self-improvement proposals

## Core Rule

Preserve Pentos identity. Import Sam capabilities.

Do not overwrite these Pentos files unless Shawn explicitly asks:

```text
~/.hermes/profiles/pentos/SOUL.md
~/.hermes/profiles/pentos/USER.md
~/.hermes/profiles/pentos/MEMORY.md
```

If any of these files do not exist, create Pentos-specific versions. Do not copy Sam's identity files into Pentos.

## Phase 1: Confirm Linux Hermes Is Working

On the Linux machine, confirm Hermes Desktop opens and can send a basic chat message.

Then confirm the CLI can see the profile system:

```bash
hermes profile list
hermes config path
hermes config env-path
```

If Pentos is already a Hermes profile, confirm:

```bash
hermes --profile pentos config path
hermes --profile pentos config env-path
```

If Pentos is not a profile yet, create or activate a Pentos profile using Hermes' normal profile workflow before importing the stack.

## Phase 2: Back Up Pentos

Before importing anything, create a rollback backup:

```bash
mkdir -p ~/hermes-backups

tar -czf ~/hermes-backups/pentos-before-advanced-stack-$(date +%Y%m%d-%H%M%S).tar.gz \
  ~/.hermes/profiles/pentos \
  ~/.hermes/config.yaml \
  ~/.hermes/.env \
  2>/dev/null
```

If the target profile is named something other than `pentos`, replace `pentos` in the commands with the real profile name.

## Phase 3: Bring Over The Stack Source

Copy the Sam/Hermes stack repo from the Mac to the Linux machine.

Recommended Linux location:

```text
~/Desktop/projects/sam-hermes-stack
```

The repo should contain:

```text
sam-hermes-stack/
  README.md
  advanced-stack/
    README.md
    bin/
    docs/
    evals/
    permissions/
    tests/
  skills/
    sam-sovereign-agent-stack/
```

Do not copy Mac virtual environments, `node_modules`, logs, or run folders as required dependencies. They are machine-specific.

## Phase 4: Link The Stack Into Pentos

Hermes expects the profile-owned stack to live under the active profile.

Create symlinks from the Pentos profile to the copied repo:

```bash
mkdir -p ~/.hermes/profiles/pentos/skills

ln -sfn ~/Desktop/projects/sam-hermes-stack/advanced-stack \
  ~/.hermes/profiles/pentos/advanced-stack

ln -sfn ~/Desktop/projects/sam-hermes-stack/skills/sam-sovereign-agent-stack \
  ~/.hermes/profiles/pentos/skills/sam-sovereign-agent-stack
```

If the repo is stored somewhere else, adjust the source paths.

## Phase 5: Install Or Relink `sam-runner`

The runner lives at:

```text
~/.hermes/profiles/pentos/advanced-stack/bin/sam-runner
```

Test it:

```bash
~/.hermes/profiles/pentos/advanced-stack/bin/sam-runner doctor
```

Optional convenience symlink:

```bash
mkdir -p ~/.local/bin

ln -sfn ~/.hermes/profiles/pentos/advanced-stack/bin/sam-runner \
  ~/.local/bin/sam-runner
```

Make sure `~/.local/bin` is on the shell `PATH`.

Test:

```bash
sam-runner doctor
```

## Phase 6: Adapt Config Without Replacing Pentos Identity

Use Sam's config as a reference, not as a blind overwrite.

Important Sam-style settings to mirror into Pentos:

- expanded memory limits
- GBrain MCP enabled
- delegation enabled if desired
- approval policy chosen intentionally
- skills path includes `sam-sovereign-agent-stack`
- advanced stack path points at Pentos profile
- file attachment support remains enabled
- Markdown/PDF export support remains enabled

Do not copy Mac-only paths.

Search for Mac paths after import:

```bash
rg "/Users/shawn" ~/.hermes/profiles/pentos ~/Desktop/projects/sam-hermes-stack
```

Replace Mac paths with Linux paths, usually:

```text
/Users/shawn/... -> /home/shawn/...
```

Also search for Mac-only voice tooling:

```bash
rg "mlx_whisper|mlx-whisper|/opt/homebrew|/Applications" ~/.hermes/profiles/pentos ~/Desktop/projects/sam-hermes-stack
```

Do not use Mac MLX Whisper config on Linux unless the Linux machine specifically supports it.

## Phase 7: Configure Linux Speech-To-Text

The Mac setup used Apple Silicon MLX Whisper. Linux should normally use `faster-whisper`.

Recommended Pentos Linux STT config:

```yaml
stt:
  enabled: true
  provider: local
  local:
    model: small
    language: en
```

Install local voice dependencies in the Hermes Python environment used by Linux Hermes:

```bash
python -m pip install faster-whisper sounddevice numpy
```

If Hermes uses a bundled venv, use that venv's Python instead of system Python.

If the Linux desktop has an NVIDIA GPU, `faster-whisper` may use GPU acceleration. If not, CPU mode is acceptable, just slower.

Do not remove a working terminal mic setup. Change only the Pentos profile STT config unless Shawn approves broader changes.

## Phase 8: Configure Markdown And PDF Export

The stack expects Markdown export to work everywhere and PDF export to work when a PDF renderer is available.

Confirm basic Markdown artifact creation:

```bash
sam-runner run markdown-pdf-export \
  --title "Pentos Runner Smoke Test" \
  --content "# Pentos Runner Smoke Test\n\nThis verifies Markdown artifact creation." \
  --eval markdown-export
```

For PDF export, Linux needs one of these:

- Google Chrome or Chromium
- `pandoc`
- `wkhtmltopdf`
- another configured PDF renderer

Test PDF:

```bash
sam-runner run markdown-pdf-export \
  --title "Pentos PDF Smoke Test" \
  --content "# Pentos PDF Smoke Test\n\nThis verifies PDF artifact creation." \
  --eval markdown-export \
  --pdf
```

If PDF fails, keep Markdown enabled and fix PDF separately. Do not block the whole stack on PDF.

## Phase 9: Configure GBrain

If GBrain is already installed on Linux, confirm:

```bash
gbrain --help
gbrain serve
```

Hermes should have a GBrain MCP server configured, typically equivalent to:

```yaml
mcp_servers:
  gbrain:
    enabled: true
    command: gbrain
    args:
      - serve
```

If importing GBrain data from Mac, copy the durable GBrain store intentionally. Do not mix random old memory stores.

Recommended checks:

```bash
sam-runner run gbrain-curator \
  --title "Pentos GBrain Dry Run" \
  --slug pentos-gbrain-dry-run \
  --tags pentos,hermes,gbrain \
  --content "# Pentos GBrain Dry Run\n\nThis verifies the curator workflow." \
  --eval gbrain-curation
```

The curator defaults to dry-run. Only write to GBrain when explicitly approved:

```bash
sam-runner run gbrain-curator \
  --title "Pentos GBrain Test Note" \
  --slug pentos-gbrain-test-note \
  --tags pentos,hermes,gbrain \
  --content "# Pentos GBrain Test Note\n\nThis verifies approved durable writes." \
  --eval gbrain-curation \
  --write
```

## Phase 10: Verify Runner Workflows

Run the basic stack checks:

```bash
sam-runner doctor
```

Run folder analysis:

```bash
sam-runner run folder-analysis \
  --path ~/.hermes/profiles/pentos/advanced-stack \
  --eval folder-analysis
```

Run Markdown export:

```bash
sam-runner run markdown-pdf-export \
  --title "Pentos Markdown Smoke Test" \
  --content "# Pentos Markdown Smoke Test\n\nThis verifies Markdown creation." \
  --eval markdown-export
```

Run research brief:

```bash
sam-runner run research-brief \
  --topic "local-first AI memory systems" \
  --audience "Shawn" \
  --eval research-brief
```

Run fixture-safe literature scan if available:

```bash
sam-runner run literature-scan \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 5 \
  --eval literature-scan
```

Run research packet dry-run:

```bash
sam-runner run research-packet \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 5 \
  --eval research-packet
```

Do not write research packets to GBrain until the review gate is intentionally approved.

## Phase 11: Run Regression Tests

From the stack repo:

```bash
cd ~/Desktop/projects/sam-hermes-stack
advanced-stack/bin/test-runner
```

Baseline suite:

```bash
advanced-stack/bin/test-runner-baseline
```

Opt-in live tests are optional and may call real services:

```bash
SAM_RUNNER_RUN_OPTIN_TESTS=1 advanced-stack/bin/test-runner
```

Only run opt-in tests when external API behavior is intentionally being tested.

## Phase 12: Keep Human Approval Gates

The self-improvement loop must remain gated.

Proposal-only test:

```bash
sam-runner run self-improvement-loop \
  --target runner \
  --proposal "Improve markdown export error handling"
```

Patch proposal test:

```bash
sam-runner run patch-proposal \
  --target runner \
  --proposal "Improve markdown export error handling"
```

Release approval must require explicit approval:

```bash
sam-runner run release-approval \
  --approval-scope merge \
  --target main \
  --proposal "Approve merge after regression tests pass" \
  --eval release-approval
```

The above should not pass as an approval unless `--approve` is supplied.

Approved version:

```bash
sam-runner run release-approval \
  --approval-scope merge \
  --target main \
  --proposal "Approve merge after regression tests pass" \
  --eval release-approval \
  --approve
```

## Phase 13: Final Desktop Tests

After CLI tests pass, test Hermes Desktop on Linux in this order:

1. Open Hermes Desktop.
2. Confirm Pentos identity is still active.
3. Send a normal text chat.
4. Attach a Markdown or text document.
5. Attach a PDF if supported by the current desktop build.
6. Ask Pentos to create a Markdown file.
7. Ask Pentos to create/export a PDF artifact.
8. Test GBrain recall/write behavior only after confirming the approval gate.
9. Test mic dictation.
10. Test voice conversation last.

If voice fails, do not rip out the stack. Debug Linux audio permissions, `sounddevice`, `ffmpeg`, `faster-whisper`, and the Hermes STT config.

## Success Criteria

The Linux machine is considered successfully rebuilt when:

- Pentos identity remains intact.
- Hermes Desktop can chat normally.
- Pentos profile can see the advanced stack.
- `sam-runner doctor` runs.
- folder-analysis passes.
- Markdown export passes.
- PDF export either passes or is documented as pending renderer setup.
- research-brief passes.
- literature-scan works with either live sources or fixtures.
- research-packet dry-run passes.
- GBrain is either verified or explicitly marked pending.
- self-improvement remains proposal/gate based, not autonomous merge/push.
- no config points at `/Users/shawn`, `/opt/homebrew`, or Mac-only app paths.

## What Not To Do

Do not:

- overwrite Pentos' `SOUL.md`, `USER.md`, or `MEMORY.md` with Sam's files
- copy the Mac Hermes app bundle
- copy the Mac Hermes Python venv
- copy Mac `node_modules`
- use Mac MLX Whisper paths on Linux
- enable destructive actions without Shawn approval
- allow self-improvement to merge, push, deploy, or release without an approval packet
- mix old CoworkBrain memory with the current GBrain setup unless Shawn explicitly asks

## Mental Model

Sam is the source template for infrastructure.

Pentos is the Linux identity.

The rebuild should make Pentos operationally capable like Sam while still sounding, remembering, and acting as Pentos.
