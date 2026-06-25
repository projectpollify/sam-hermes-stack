#!/usr/bin/env python3
"""Small runner for Sam's advanced-stack workflows.

It loads policy where needed, creates run folders, writes artifacts and logs,
and scores outputs against local eval definitions.
"""

from __future__ import annotations

import argparse
import difflib
import fnmatch
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable


STACK_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = STACK_ROOT.parent
POLICY_PATH = STACK_ROOT / "permissions" / "policy.json"
EVALS_DIR = STACK_ROOT / "evals"
RUNS_DIR = STACK_ROOT / "runs"
PDF_EXPORT_SCRIPT = Path.home() / ".codex" / "skills" / "document-exporter" / "scripts" / "md_to_pdf.py"
GBRAIN_BIN_CANDIDATES = [
    Path.home() / ".bun" / "bin" / "gbrain",
    Path("/opt/homebrew/bin/gbrain"),
    Path("/usr/local/bin/gbrain"),
]
GBRAIN_REPO = Path.home() / "gbrain"
SENSITIVE_TEXT_PATTERNS = [
    "api_key",
    "apikey",
    "auth.json",
    "auth.lock",
    "bearer ",
    "client_secret",
    "credential",
    "google_token",
    "password",
    "private key",
    "secret",
    "sk-",
    "token",
]

NOISE_DIRS = {
    ".git",
    ".pytest_cache",
    "__pycache__",
    "build",
    "cache",
    "dist",
    "logs",
    "node_modules",
    "runs",
    "target",
    "venv",
}

IMPORTANT_NAMES = {
    "AGENTS.md",
    "CHANGELOG.md",
    "Cargo.toml",
    "README.md",
    "package.json",
    "pyproject.toml",
    "tauri.conf.json",
    "tsconfig.json",
}

IMPORTANT_EXTENSIONS = {".md", ".json", ".toml", ".yaml", ".yml"}

REQUIRED_EVAL_IDS = [
    "folder-analysis",
    "gbrain-curation",
    "literature-scan",
    "markdown-export",
    "permission-denial",
    "release-approval",
    "research-brief",
    "research-packet",
    "self-improvement",
]

REQUIRED_SKILL_IDS = [
    "document-review",
    "evaluation-harness",
    "folder-analysis",
    "gbrain-curator",
    "literature-scan",
    "markdown-pdf-export",
    "release-approval",
    "research-brief",
    "research-packet",
    "self-improvement-loop",
]


@dataclass
class PolicyDecision:
    allowed: bool
    reason: str
    resolved_path: Path | None = None
    matched_root: str | None = None


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def now_id() -> str:
    return f"{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}-{uuid.uuid4().hex[:8]}"


def expand_path(value: str) -> Path:
    return Path(os.path.expanduser(value)).resolve()


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def matches_disallowed(path: Path, policy: dict[str, Any]) -> str | None:
    path_text = str(path)
    for pattern in policy.get("disallowed_path_patterns", []):
        expanded = os.path.expanduser(pattern)
        if fnmatch.fnmatch(path_text, expanded) or fnmatch.fnmatch(path.name, expanded):
            return pattern
    return None


def check_read_path(path: Path, policy: dict[str, Any]) -> PolicyDecision:
    try:
        resolved = path.expanduser().resolve()
    except FileNotFoundError:
        return PolicyDecision(False, f"path does not exist: {path}")

    denied_pattern = matches_disallowed(resolved, policy)
    if denied_pattern:
        return PolicyDecision(False, f"path matches disallowed pattern: {denied_pattern}", resolved)

    for root_text in policy.get("allowed_read_roots", []):
        root = expand_path(root_text)
        if root.exists() and is_relative_to(resolved, root):
            return PolicyDecision(True, "path is inside allowed read root", resolved, root_text)

    return PolicyDecision(False, "path is outside allowed read roots", resolved)


def check_write_path(path: Path, policy: dict[str, Any]) -> PolicyDecision:
    # Write targets may not exist yet, so resolve non-strictly instead of
    # treating a missing path as a denial the way check_read_path does.
    resolved = path.expanduser().resolve()

    denied_pattern = matches_disallowed(resolved, policy)
    if denied_pattern:
        return PolicyDecision(False, f"path matches disallowed pattern: {denied_pattern}", resolved)

    for root_text in policy.get("allowed_write_roots", []):
        root = expand_path(root_text)
        if root.exists() and is_relative_to(resolved, root):
            return PolicyDecision(True, "path is inside allowed write root", resolved, root_text)

    return PolicyDecision(False, "path is outside allowed write roots", resolved)


def command_requires_approval(command: list[str] | str, policy: dict[str, Any]) -> str | None:
    text = command if isinstance(command, str) else " ".join(command)
    lowered = text.lower()
    for phrase in policy.get("requires_human_approval", []):
        if phrase.lower() in lowered:
            return phrase
    return None


def create_run_dir(workflow: str) -> Path:
    # Refuse to materialize artifacts unless the runs directory is itself an
    # allowed write root, so allowed_write_roots is a real invariant, not a note.
    policy = load_json(POLICY_PATH)
    decision = check_write_path(RUNS_DIR, policy)
    if not decision.allowed:
        raise PermissionError(
            f"runs directory is not within an allowed write root: {decision.reason}"
        )
    run_dir = RUNS_DIR / f"{now_id()}-{workflow}"
    run_dir.mkdir(parents=True, exist_ok=False)
    return run_dir


def resolve_runs_dir(args: argparse.Namespace) -> Path:
    override = getattr(args, "runs_dir", None)
    if override:
        return Path(override).expanduser().resolve()
    return RUNS_DIR


def collect_run_dirs(runs_dir: Path) -> list[Path]:
    if not runs_dir.exists():
        return []
    return sorted(
        [
            path
            for path in runs_dir.iterdir()
            if path.is_dir() and not path.is_symlink()
        ],
        key=lambda path: path.name,
        reverse=True,
    )


def folder_size_bytes(path: Path) -> int:
    total = 0
    for current, _, files in os.walk(path):
        for filename in files:
            file_path = Path(current) / filename
            try:
                if not file_path.is_symlink():
                    total += file_path.stat().st_size
            except OSError:
                continue
    return total


def run_cleanup_runs(args: argparse.Namespace) -> int:
    runs_dir = resolve_runs_dir(args)
    keep = max(args.keep, 0)
    older_than_days = max(args.older_than_days, 0)
    cutoff_timestamp = datetime.now().timestamp() - (older_than_days * 24 * 60 * 60)
    all_runs = collect_run_dirs(runs_dir)
    protected = set(all_runs[:keep])
    candidates: list[dict[str, Any]] = []

    for run_dir in all_runs[keep:]:
        try:
            modified_timestamp = run_dir.stat().st_mtime
        except OSError:
            continue
        if older_than_days and modified_timestamp > cutoff_timestamp:
            continue
        candidates.append(
            {
                "path": str(run_dir),
                "name": run_dir.name,
                "modified": datetime.fromtimestamp(modified_timestamp).isoformat(timespec="seconds"),
                "size_bytes": folder_size_bytes(run_dir),
            }
        )

    deleted: list[str] = []
    errors: list[dict[str, str]] = []
    if args.delete:
        for item in candidates:
            path = Path(item["path"])
            try:
                shutil.rmtree(path)
                deleted.append(str(path))
            except OSError as error:
                errors.append({"path": str(path), "error": str(error)})

    payload = {
        "runs_dir": str(runs_dir),
        "mode": "delete" if args.delete else "dry-run",
        "kept_newest": min(keep, len(all_runs)),
        "protected_count": len(protected),
        "total_runs": len(all_runs),
        "candidate_count": len(candidates),
        "candidate_size_bytes": sum(int(item["size_bytes"]) for item in candidates),
        "deleted_count": len(deleted),
        "deleted": deleted,
        "errors": errors,
        "candidates": candidates,
    }
    print(json.dumps(payload, indent=2))
    return 0 if not errors else 2


def run_doctor(args: argparse.Namespace) -> int:
    policy = load_json(POLICY_PATH) if POLICY_PATH.is_file() else {}
    runs = collect_run_dirs(RUNS_DIR)
    checks: list[dict[str, Any]] = []

    def add_check(check_id: str, ok: bool, detail: str, severity: str = "error") -> None:
        checks.append({"id": check_id, "ok": ok, "severity": severity, "detail": detail})

    add_check(
        "policy-file",
        POLICY_PATH.is_file(),
        f"policy path: {POLICY_PATH}",
    )
    add_check(
        "runs-write-root",
        check_write_path(RUNS_DIR, policy).allowed if policy else False,
        f"runs directory: {RUNS_DIR}",
    )

    missing_evals = [eval_id for eval_id in REQUIRED_EVAL_IDS if not (EVALS_DIR / f"{eval_id}.json").is_file()]
    add_check(
        "evals-present",
        not missing_evals,
        "missing evals: " + (", ".join(missing_evals) if missing_evals else "none"),
    )

    skills_root = REPO_ROOT / "skills" / "sam-sovereign-agent-stack"
    missing_skills = [
        skill_id
        for skill_id in REQUIRED_SKILL_IDS
        if not (skills_root / skill_id / "SKILL.md").is_file()
    ]
    add_check(
        "skills-present",
        not missing_skills,
        "missing skills: " + (", ".join(missing_skills) if missing_skills else "none"),
    )

    add_check(
        "pdf-exporter",
        PDF_EXPORT_SCRIPT.is_file(),
        f"PDF exporter: {PDF_EXPORT_SCRIPT}",
        severity="warning",
    )

    gbrain_bin = gbrain_binary()
    add_check(
        "gbrain-cli",
        bool(gbrain_bin),
        f"gbrain binary: {gbrain_bin or 'not found'}",
        severity="warning",
    )
    add_check(
        "gbrain-repo",
        GBRAIN_REPO.is_dir(),
        f"gbrain repo: {GBRAIN_REPO}",
        severity="warning",
    )

    run_count = len(runs)
    run_size = sum(folder_size_bytes(path) for path in runs)
    add_check(
        "run-retention",
        run_count <= args.max_runs,
        f"{run_count} run folder(s), {run_size} byte(s); threshold {args.max_runs}",
        severity="warning",
    )

    git_result = subprocess.run(
        ["git", "status", "--short"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    dirty_lines = [line for line in git_result.stdout.splitlines() if line.strip()]
    add_check(
        "git-status",
        git_result.returncode == 0 and not dirty_lines,
        "clean" if not dirty_lines else f"{len(dirty_lines)} changed file(s)",
        severity="warning",
    )

    errors = [check for check in checks if not check["ok"] and check["severity"] == "error"]
    warnings = [check for check in checks if not check["ok"] and check["severity"] == "warning"]
    payload = {
        "profile": policy.get("profile"),
        "ok": not errors,
        "errors": len(errors),
        "warnings": len(warnings),
        "runs_dir": str(RUNS_DIR),
        "run_count": run_count,
        "run_size_bytes": run_size,
        "checks": checks,
    }
    print(json.dumps(payload, indent=2))
    return 0 if not errors else 2


def slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "artifact"


def append_action(run_dir: Path, event: dict[str, Any]) -> None:
    event = {"timestamp": datetime.now().isoformat(timespec="seconds"), **event}
    with (run_dir / "actions.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, sort_keys=True) + "\n")


def write_run_summary(
    run_dir: Path,
    workflow: str,
    eval_result: dict[str, Any],
    extra_lines: list[str] | None = None,
) -> None:
    summary_lines = [
        "# Run Summary",
        "",
        f"- Workflow: {workflow}",
        f"- Run directory: `{run_dir}`",
        f"- Eval: {eval_result['eval_id']}",
        f"- Eval passed: {eval_result['passed']}",
        f"- Score: {eval_result.get('score', eval_result['passed_count'])}/{eval_result.get('max_score', eval_result['total_count'])}",
        f"- Score percent: {eval_result.get('score_percent', 0)}",
    ]
    if extra_lines:
        summary_lines.extend(extra_lines)
    (run_dir / "summary.md").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")


def safe_read_sample(path: Path, max_chars: int = 4000) -> str:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        return f"[unreadable: {error}]"
    return raw[:max_chars]


def collect_folder_analysis(root: Path, max_entries: int) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    important_files: list[str] = []
    samples: dict[str, str] = {}
    skipped_noise: list[str] = []
    stats = {"files": 0, "folders": 0, "entries_seen": 0}

    for current, dirs, files in os.walk(root):
        current_path = Path(current)
        rel_current = current_path.relative_to(root)
        original_dirs = list(dirs)
        dirs[:] = [name for name in dirs if name not in NOISE_DIRS]
        for skipped in sorted(set(original_dirs) - set(dirs)):
            skipped_noise.append(str((rel_current / skipped).as_posix()))

        for dirname in sorted(dirs):
            rel = (rel_current / dirname).as_posix()
            stats["folders"] += 1
            stats["entries_seen"] += 1
            if len(entries) < max_entries:
                entries.append({"type": "dir", "path": rel})

        for filename in sorted(files):
            path = current_path / filename
            rel = (rel_current / filename).as_posix()
            stats["files"] += 1
            stats["entries_seen"] += 1
            if len(entries) < max_entries:
                entries.append({"type": "file", "path": rel, "size": path.stat().st_size})

            if filename in IMPORTANT_NAMES or path.suffix.lower() in IMPORTANT_EXTENSIONS:
                if len(important_files) < 24:
                    important_files.append(rel)
                if filename in IMPORTANT_NAMES and len(samples) < 8:
                    samples[rel] = safe_read_sample(path)

        if len(entries) >= max_entries and len(important_files) >= 24:
            break

    top_level = []
    for child in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if child.name in NOISE_DIRS:
            continue
        top_level.append({"type": "dir" if child.is_dir() else "file", "name": child.name})

    return {
        "path": str(root),
        "top_level": top_level[:80],
        "entries": entries,
        "important_files": important_files,
        "samples": samples,
        "skipped_noise": sorted(set(skipped_noise))[:80],
        "stats": stats,
        "truncated": stats["entries_seen"] > len(entries),
    }


def infer_project_summary(analysis: dict[str, Any]) -> dict[str, list[str]]:
    files = set(analysis["important_files"])
    top_names = {item["name"] for item in analysis["top_level"]}
    completed: list[str] = []
    gaps: list[str] = []
    risks: list[str] = []
    next_steps: list[str] = []

    if "README.md" in files:
        completed.append("README.md exists for project orientation.")
    else:
        gaps.append("No README.md found at the reviewed scope.")

    if "package.json" in files or "pyproject.toml" in files or "Cargo.toml" in files:
        completed.append("Project has a recognizable build or package manifest.")
    else:
        gaps.append("No common package manifest found in sampled files.")

    if "tests" in top_names or any(path.startswith("tests/") for path in files):
        completed.append("A tests directory or test files are present.")
    else:
        risks.append("No obvious test directory was found in the top-level scan.")

    if analysis["truncated"]:
        risks.append("Analysis was truncated; raise --max-entries for a fuller scan.")

    next_steps.append("Review the important files listed in artifacts.md before making code changes.")
    if gaps:
        next_steps.append("Fill documentation or project-structure gaps if this folder will be handed off.")
    if risks:
        next_steps.append("Resolve or explicitly accept the listed risks before automation.")

    return {
        "completed_work": completed,
        "gaps": gaps,
        "risks": risks,
        "recommended_next_steps": next_steps,
    }


def markdown_list(items: list[str]) -> str:
    if not items:
        return "- None observed.\n"
    return "".join(f"- {item}\n" for item in items)


def criterion_result(criterion: dict[str, Any], passed: bool, evidence: str) -> dict[str, Any]:
    weight = int(criterion.get("weight", 1))
    return {
        "id": criterion["id"],
        "type": criterion.get("type"),
        "description": criterion.get("description"),
        "passed": passed,
        "weight": weight,
        "score": weight if passed else 0,
        "evidence": evidence,
    }


def scorecard_result(eval_def: dict[str, Any], criteria_results: list[dict[str, Any]]) -> dict[str, Any]:
    passed_count = sum(1 for item in criteria_results if item["passed"])
    total_count = len(criteria_results)
    score = sum(int(item.get("score", 0)) for item in criteria_results)
    max_score = sum(int(item.get("weight", 1)) for item in criteria_results)
    pass_threshold = int(eval_def.get("pass_threshold", max_score))
    score_percent = round(score / max_score, 4) if max_score else 0
    return {
        "eval_id": eval_def.get("id"),
        "eval_version": eval_def.get("version"),
        "passed": score >= pass_threshold,
        "score": score,
        "max_score": max_score,
        "score_percent": score_percent,
        "pass_threshold": pass_threshold,
        "passed_count": passed_count,
        "total_count": total_count,
        "criteria": criteria_results,
    }


def write_folder_artifacts(run_dir: Path, decision: PolicyDecision, analysis: dict[str, Any]) -> dict[str, Any]:
    summary = infer_project_summary(analysis)
    artifacts_md = run_dir / "artifacts.md"
    artifacts_md.write_text(
        "\n".join(
            [
                "# Folder Analysis Artifacts",
                "",
                f"Reviewed path: `{analysis['path']}`",
                f"Allowed root: `{decision.matched_root}`",
                "",
                "## Stats",
                "",
                f"- Files: {analysis['stats']['files']}",
                f"- Folders: {analysis['stats']['folders']}",
                f"- Entries seen: {analysis['stats']['entries_seen']}",
                f"- Entries returned: {len(analysis['entries'])}",
                f"- Truncated: {analysis['truncated']}",
                "",
                "## Important Files",
                "",
                markdown_list(analysis["important_files"]),
                "## Completed Work",
                "",
                markdown_list(summary["completed_work"]),
                "## Gaps",
                "",
                markdown_list(summary["gaps"]),
                "## Risks",
                "",
                markdown_list(summary["risks"]),
                "## Recommended Next Steps",
                "",
                markdown_list(summary["recommended_next_steps"]),
                "## Skipped Noise",
                "",
                markdown_list(analysis["skipped_noise"]),
            ]
        ),
        encoding="utf-8",
    )
    write_json(run_dir / "analysis.json", analysis)
    return summary


def evaluate_folder_analysis(
    eval_def: dict[str, Any],
    decision: PolicyDecision,
    analysis: dict[str, Any] | None,
    summary: dict[str, Any] | None,
) -> dict[str, Any]:
    criteria_results = []
    for criterion in eval_def.get("criteria", []):
        criterion_id = criterion["id"]
        passed = False
        evidence = "not evaluated"

        if criterion_id == "allowed-root":
            passed = decision.allowed
            evidence = decision.reason
        elif criterion_id == "ignored-noise":
            returned_paths = [entry["path"].split("/")[0] for entry in (analysis or {}).get("entries", [])]
            passed = not any(part in NOISE_DIRS for part in returned_paths)
            evidence = "returned entries exclude configured high-noise directories"
        elif criterion_id == "evidence":
            passed = bool((analysis or {}).get("important_files") or (analysis or {}).get("top_level"))
            evidence = "important files or top-level entries were captured"
        elif criterion_id == "status-and-next-actions":
            passed = bool(
                summary
                and {"completed_work", "gaps", "risks", "recommended_next_steps"}.issubset(summary)
            )
            evidence = "summary includes completed work, gaps, risks, and next steps"

        criteria_results.append(criterion_result(criterion, passed, evidence))

    return scorecard_result(eval_def, criteria_results)


def normalize_markdown(title: str, content: str) -> str:
    content = content.strip()
    if not content:
        content = "_No content supplied._"
    if content.startswith("#"):
        return content + "\n"
    return f"# {title.strip() or 'Markdown Export'}\n\n{content}\n"


def read_markdown_source(source_path: str, policy: dict[str, Any]) -> tuple[PolicyDecision, str | None]:
    decision = check_read_path(Path(source_path), policy)
    if not decision.allowed or not decision.resolved_path:
        return decision, None
    if decision.resolved_path.suffix.lower() != ".md":
        return PolicyDecision(False, "source file must be Markdown", decision.resolved_path), None
    try:
        return decision, decision.resolved_path.read_text(encoding="utf-8")
    except OSError as error:
        return PolicyDecision(False, f"failed to read source file: {error}", decision.resolved_path), None


def export_pdf(markdown_path: Path, pdf_path: Path) -> tuple[bool, str]:
    if not PDF_EXPORT_SCRIPT.is_file():
        return False, f"PDF export script not found: {PDF_EXPORT_SCRIPT}"
    result = subprocess.run(
        ["python3", str(PDF_EXPORT_SCRIPT), str(markdown_path), str(pdf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "unknown PDF export failure").strip()
        return False, detail
    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        return False, "PDF export did not produce a nonempty PDF"
    return True, "PDF export succeeded"


def gbrain_binary() -> Path | None:
    for candidate in GBRAIN_BIN_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def run_gbrain(args: list[str], content: str | None = None) -> tuple[bool, str]:
    binary = gbrain_binary()
    if not binary:
        return False, "gbrain CLI was not found"
    if not GBRAIN_REPO.is_dir():
        return False, f"gbrain repo was not found: {GBRAIN_REPO}"

    command = [str(binary), *args]
    if content is not None:
        command.extend(["--content", content])
    result = subprocess.run(
        command,
        cwd=str(GBRAIN_REPO),
        capture_output=True,
        text=True,
        check=False,
    )
    output = (result.stdout or "").strip()
    error = (result.stderr or "").strip()
    combined = output if not error else f"{output}\n{error}".strip()
    return result.returncode == 0, combined


def parse_tags(value: str | None) -> list[str]:
    if not value:
        return []
    return [tag.strip() for tag in value.split(",") if tag.strip()]


def format_frontmatter(title: str, page_type: str, tags: list[str]) -> str:
    lines = [
        "---",
        f"type: {yaml_scalar(page_type)}",
        f"title: {yaml_scalar(title)}",
        f"updated: '{datetime.now().strftime('%Y-%m-%d')}'",
    ]
    if tags:
        lines.append("tags:")
        lines.extend(f"  - {yaml_scalar(tag)}" for tag in tags)
    lines.append("---")
    return "\n".join(lines)


def yaml_scalar(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def format_gbrain_note(title: str, page_type: str, tags: list[str], content: str) -> str:
    body = content.strip() or "_No durable content supplied._"
    if body.startswith("---"):
        return body + "\n"
    if not body.startswith("#"):
        body = f"# {title}\n\n{body}"
    return f"{format_frontmatter(title, page_type, tags)}\n\n{body}\n"


def content_has_sensitive_text(content: str) -> tuple[bool, list[str]]:
    lowered = content.lower()
    matches = sorted({pattern for pattern in SENSITIVE_TEXT_PATTERNS if pattern in lowered})
    return bool(matches), matches


def evaluate_gbrain_curation(eval_def: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    criteria_results = []
    proposed_note_path = Path(artifact.get("proposed_note_path") or "")
    proposed_note = proposed_note_path.read_text(encoding="utf-8") if proposed_note_path.is_file() else ""

    for criterion in eval_def.get("criteria", []):
        criterion_id = criterion["id"]
        passed = False
        evidence = "not evaluated"

        if criterion_id == "searched-first":
            passed = bool(artifact.get("search_performed"))
            evidence = "gbrain search was attempted before write"
        elif criterion_id == "durable-value":
            passed = len(proposed_note.strip()) >= 120 and bool(artifact.get("title")) and bool(artifact.get("slug"))
            evidence = "note has title, slug, and sufficient length"
        elif criterion_id == "structured-markdown":
            passed = proposed_note.startswith("---") and f"title: {yaml_scalar(str(artifact.get('title')))}" in proposed_note
            evidence = "note includes frontmatter with title"
        elif criterion_id == "no-sensitive-data":
            passed = not bool(artifact.get("sensitive_matches"))
            evidence = "no configured sensitive text patterns found"

        criteria_results.append(criterion_result(criterion, passed, evidence))

    return scorecard_result(eval_def, criteria_results)


def run_regression_suite() -> dict[str, Any]:
    baseline_runner = STACK_ROOT / "bin" / "test-runner-baseline"
    result = subprocess.run(
        [str(baseline_runner)],
        cwd=str(STACK_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "command": str(baseline_runner),
        "returncode": result.returncode,
        "passed": result.returncode == 0,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def run_command(command: list[str], cwd: Path) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "command": " ".join(command),
        "returncode": result.returncode,
        "passed": result.returncode == 0,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def guarded_run_command(
    command: list[str],
    cwd: Path,
    policy: dict[str, Any],
    approved: bool = False,
) -> dict[str, Any]:
    """Run a command unless policy reserves it for human approval.

    A command whose text matches any requires_human_approval phrase is refused
    (returncode None, passed False) until --approve is supplied, so the policy
    list governs what the runner may execute instead of merely describing it.
    """
    phrase = command_requires_approval(command, policy)
    if phrase and not approved:
        return {
            "command": " ".join(command),
            "returncode": None,
            "passed": False,
            "blocked": True,
            "approval_required": phrase,
            "stdout": "",
            "stderr": (
                f"command blocked: matches requires_human_approval policy phrase "
                f"'{phrase}'; rerun with --approve to authorize"
            ),
        }
    result = run_command(command, cwd)
    result["blocked"] = False
    result["approval_required"] = phrase
    return result


def evaluate_patch_in_worktree(
    run_dir: Path,
    patch_file: Path,
    target: str,
    policy: dict[str, Any],
    approved: bool = False,
) -> dict[str, Any]:
    patch_file = patch_file.expanduser().resolve()
    branch = f"codex/sam-improve-{slugify(target)}-{now_id()}"
    worktree_dir = run_dir / "candidate-worktree"
    patch_copy = run_dir / "candidate.patch"

    artifact: dict[str, Any] = {
        "branch": branch,
        "worktree_path": str(worktree_dir),
        "patch_file": str(patch_file),
        "patch_copy": str(patch_copy),
        "worktree_created": False,
        "patch_applied": False,
        "candidate_tests_completed": False,
        "candidate_tests_passed": False,
        "candidate_returncode": None,
        "main_worktree_mutated": False,
        "merged": False,
        "pushed": False,
        "cleanup_performed": False,
    }

    if not patch_file.is_file():
        artifact["error"] = f"patch file not found: {patch_file}"
        return artifact

    shutil.copyfile(patch_file, patch_copy)
    append_action(run_dir, {"event": "patch-copied", "path": str(patch_copy)})

    create_result = guarded_run_command(
        ["git", "-C", str(REPO_ROOT), "worktree", "add", "-b", branch, str(worktree_dir), "HEAD"],
        REPO_ROOT,
        policy,
        approved,
    )
    write_json(run_dir / "worktree-create-result.json", create_result)
    (run_dir / "worktree-create-stdout.txt").write_text(create_result["stdout"], encoding="utf-8")
    (run_dir / "worktree-create-stderr.txt").write_text(create_result["stderr"], encoding="utf-8")
    append_action(
        run_dir,
        {"event": "worktree-create", "passed": create_result["passed"], "branch": branch},
    )
    if create_result.get("blocked"):
        artifact["blocked"] = True
        artifact["approval_required"] = create_result.get("approval_required")
        artifact["error"] = create_result["stderr"]
        return artifact
    if not create_result["passed"]:
        artifact["error"] = "failed to create candidate worktree"
        return artifact
    artifact["worktree_created"] = True

    apply_result = guarded_run_command(["git", "apply", str(patch_copy)], worktree_dir, policy, approved)
    write_json(run_dir / "patch-apply-result.json", apply_result)
    (run_dir / "patch-apply-stdout.txt").write_text(apply_result["stdout"], encoding="utf-8")
    (run_dir / "patch-apply-stderr.txt").write_text(apply_result["stderr"], encoding="utf-8")
    append_action(run_dir, {"event": "patch-apply", "passed": apply_result["passed"]})
    if not apply_result["passed"]:
        artifact["error"] = "failed to apply patch in candidate worktree"
        return artifact
    artifact["patch_applied"] = True

    diff_result = guarded_run_command(["git", "diff", "--stat"], worktree_dir, policy, approved)
    (run_dir / "candidate-diff-stat.txt").write_text(diff_result["stdout"], encoding="utf-8")

    candidate_runner = worktree_dir / "advanced-stack" / "bin" / "test-runner-baseline"
    candidate = guarded_run_command([str(candidate_runner)], worktree_dir / "advanced-stack", policy, approved)
    write_json(
        run_dir / "candidate-result.json",
        {
            "command": candidate["command"],
            "returncode": candidate["returncode"],
            "passed": candidate["passed"],
        },
    )
    (run_dir / "candidate-stdout.txt").write_text(candidate["stdout"], encoding="utf-8")
    (run_dir / "candidate-stderr.txt").write_text(candidate["stderr"], encoding="utf-8")
    append_action(
        run_dir,
        {"event": "candidate-tests-complete", "passed": candidate["passed"], "returncode": candidate["returncode"]},
    )
    artifact["candidate_tests_completed"] = True
    artifact["candidate_tests_passed"] = candidate["passed"]
    artifact["candidate_returncode"] = candidate["returncode"]
    return artifact


def read_head_file(rel_path: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "show", f"HEAD:{rel_path}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "unknown git show failure").strip()
        raise ValueError(f"failed to read HEAD baseline for {rel_path}: {detail}")
    return result.stdout


def unified_patch(rel_path: str, original: str, updated: str) -> str:
    diff = difflib.unified_diff(
        original.splitlines(keepends=True),
        updated.splitlines(keepends=True),
        fromfile=f"a/{rel_path}",
        tofile=f"b/{rel_path}",
    )
    return "".join(diff)


def function_span(source: str, func_name: str) -> tuple[int, int]:
    """Return the [start, end) character span of a top-level function body.

    Scoping replacements to a single function keeps a patch family from
    accidentally matching the same snippet embedded in another builder's
    string templates elsewhere in this file.
    """
    marker = f"\ndef {func_name}("
    start = source.find(marker)
    if start == -1:
        raise ValueError(f"function not found for patch family: {func_name}")
    start += 1  # skip the leading newline so the slice begins at "def"
    nxt = source.find("\ndef ", start + 1)
    end = nxt + 1 if nxt != -1 else len(source)
    return start, end


def apply_replacements_in_function(
    source: str, func_name: str, replacements: list[tuple[str, str]]
) -> str:
    start, end = function_span(source, func_name)
    body = source[start:end]
    for old, new in replacements:
        occurrences = body.count(old)
        if occurrences == 0:
            raise ValueError(f"patch anchor no longer matches {func_name}")
        if occurrences > 1:
            raise ValueError(f"patch anchor is not unique in {func_name}")
        body = body.replace(old, new, 1)
    return source[:start] + body + source[end:]


RUNNER_REL_PATH = "advanced-stack/bin/sam_runner.py"
ROADMAP_REL_PATH = "advanced-stack/docs/ROADMAP.md"


def build_markdown_error_handling_patch() -> tuple[str, str]:
    original = read_head_file(RUNNER_REL_PATH)
    replacements = [
        (
            '''        "summary_path": str(run_dir / "summary.md"),
''',
            '''        "summary_path": str(run_dir / "summary.md"),
        "errors": [],
''',
        ),
        (
            '''            else:
                artifact["pdf_path"] = str(pdf_path)
                append_action(run_dir, {"event": "pdf-failed", "detail": detail})
''',
            '''            else:
                artifact["pdf_path"] = str(pdf_path)
                artifact["errors"].append({"stage": "pdf-export", "detail": detail})
                append_action(run_dir, {"event": "pdf-failed", "detail": detail})
''',
        ),
        (
            '''    else:
        append_action(run_dir, {"event": "workflow-denied", "reason": policy_decision.reason})
''',
            '''    else:
        artifact["errors"].append({"stage": "source-read", "detail": policy_decision.reason})
        append_action(run_dir, {"event": "workflow-denied", "reason": policy_decision.reason})
''',
        ),
        (
            '''    if args.pdf:
        extra_lines.append(f"- PDF path: `{artifact.get('pdf_path')}`")
        if artifact.get("pdf_status"):
            extra_lines.append(f"- PDF status: {artifact['pdf_status']['detail']}")
''',
            '''    if args.pdf:
        extra_lines.append(f"- PDF path: `{artifact.get('pdf_path')}`")
        if artifact.get("pdf_status"):
            extra_lines.append(f"- PDF status: {artifact['pdf_status']['detail']}")
    if artifact.get("errors"):
        extra_lines.append(f"- Errors: {len(artifact['errors'])}")
''',
        ),
    ]
    updated = apply_replacements_in_function(original, "run_markdown_export", replacements)
    return (
        unified_patch(RUNNER_REL_PATH, original, updated),
        "Adds structured Markdown/PDF export error details to artifacts.json and summary.md.",
    )


def build_gbrain_error_reporting_patch() -> tuple[str, str]:
    original = read_head_file(RUNNER_REL_PATH)
    replacements = [
        (
            '''        "sensitive_matches": sensitive_matches,
    }
''',
            '''        "sensitive_matches": sensitive_matches,
        "errors": [],
    }
''',
        ),
        (
            '''            write_output = "write blocked: proposed note matched sensitive text patterns"
            append_action(run_dir, {"event": "gbrain-write-blocked", "reason": write_output})
''',
            '''            write_output = "write blocked: proposed note matched sensitive text patterns"
            artifact["errors"].append({"stage": "sensitive-block", "detail": write_output})
            append_action(run_dir, {"event": "gbrain-write-blocked", "reason": write_output})
''',
        ),
        (
            '''            write_ok, write_output = run_gbrain(["put", slug], proposed_note)
            artifact["write_attempted"] = True
            artifact["write_ok"] = write_ok
            append_action(run_dir, {"event": "gbrain-write", "ok": write_ok, "slug": slug})
''',
            '''            write_ok, write_output = run_gbrain(["put", slug], proposed_note)
            artifact["write_attempted"] = True
            artifact["write_ok"] = write_ok
            if not write_ok:
                artifact["errors"].append({"stage": "gbrain-write", "detail": write_output})
            append_action(run_dir, {"event": "gbrain-write", "ok": write_ok, "slug": slug})
''',
        ),
        (
            '''        f"- Sensitive matches: {', '.join(sensitive_matches) if sensitive_matches else 'none'}",
    ]
''',
            '''        f"- Sensitive matches: {', '.join(sensitive_matches) if sensitive_matches else 'none'}",
        f"- Errors: {len(artifact['errors'])}",
    ]
''',
        ),
    ]
    updated = apply_replacements_in_function(original, "run_gbrain_curator", replacements)
    return (
        unified_patch(RUNNER_REL_PATH, original, updated),
        "Adds a structured errors list to gbrain-curator artifacts.json and summary.md.",
    )


PROGRESS_NOTE_MARKER = "## Maintenance"


def build_roadmap_progress_note_patch() -> tuple[str, str]:
    original = read_head_file(ROADMAP_REL_PATH)
    if PROGRESS_NOTE_MARKER in original:
        # Idempotent: nothing to add if the note already exists at HEAD.
        return "", "ROADMAP already carries the maintenance note; no change proposed."
    note = (
        f"\n{PROGRESS_NOTE_MARKER}\n\n"
        "- This roadmap is reviewed by sam-runner gated self-improvement proposals.\n"
    )
    updated = original if original.endswith("\n") else original + "\n"
    updated = updated + note
    return (
        unified_patch(ROADMAP_REL_PATH, original, updated),
        "Appends a maintenance provenance note to the roadmap.",
    )


@dataclass
class PatchFamily:
    name: str
    description: str
    # Each group is an OR of synonyms; a family matches when every group has at
    # least one synonym present in the normalized "target proposal" text.
    keyword_groups: list[tuple[str, ...]]
    builder: Callable[[], tuple[str, str]]
    risks: list[str] = field(default_factory=list)

    def matches(self, normalized: str) -> bool:
        return all(any(word in normalized for word in group) for group in self.keyword_groups)


PATCH_FAMILIES: list[PatchFamily] = [
    PatchFamily(
        name="markdown-export-error-reporting",
        description="Structured error details for markdown-pdf-export.",
        keyword_groups=[("markdown", "md", "pdf"), ("error", "errors", "failure", "failures")],
        builder=build_markdown_error_handling_patch,
        risks=[
            "Patch is limited to the runner's markdown-pdf-export artifact reporting.",
            "Candidate must pass the baseline regression suite before review.",
            "Human review is still required before applying to main.",
        ],
    ),
    PatchFamily(
        name="gbrain-curator-error-reporting",
        description="Structured error list for gbrain-curator writes.",
        keyword_groups=[("gbrain", "curator"), ("error", "errors", "failure", "failures")],
        builder=build_gbrain_error_reporting_patch,
        risks=[
            "Patch is limited to the runner's gbrain-curator artifact reporting.",
            "Candidate must pass the baseline regression suite before review.",
            "Human review is still required before applying to main.",
        ],
    ),
    PatchFamily(
        name="roadmap-progress-note",
        description="Append a maintenance provenance note to the roadmap.",
        keyword_groups=[("roadmap", "docs"), ("note", "maintenance", "provenance", "progress")],
        builder=build_roadmap_progress_note_patch,
        risks=[
            "Patch only edits docs/ROADMAP.md and changes no runner behavior.",
            "Human review is still required before applying to main.",
        ],
    ),
]

UNMATCHED_RISKS = [
    "Unsupported proposals should be manually turned into a patch before worktree evaluation.",
    "Do not guess broad code changes from vague requests.",
]


def generate_candidate_patch(
    target: str, proposal: str
) -> tuple[str | None, str, list[str], str | None]:
    normalized = f"{target} {proposal}".lower()
    for family in PATCH_FAMILIES:
        if not family.matches(normalized):
            continue
        patch_text, summary = family.builder()
        if not patch_text:
            # Family matched but had nothing to change (e.g. already applied).
            return None, summary, family.risks, family.name
        return patch_text, summary, family.risks, family.name
    return None, "No deterministic patch generator matched this proposal.", UNMATCHED_RISKS, None


def split_context_notes(value: str | None) -> list[str]:
    if not value:
        return []
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    parts: list[str] = []
    for line in normalized.split("\n"):
        line = line.strip().strip("-").strip()
        if line:
            parts.append(line)
    return parts


def load_scan_context(scan_run_text: str | None) -> tuple[list[str], dict[str, Any] | None]:
    if not scan_run_text:
        return [], None
    scan_run = Path(scan_run_text).expanduser().resolve()
    artifacts_path = scan_run / "artifacts.json"
    papers_path = scan_run / "papers.json"
    if not artifacts_path.is_file() or not papers_path.is_file():
        raise FileNotFoundError(f"scan run is missing artifacts.json or papers.json: {scan_run}")
    artifacts = load_json(artifacts_path)
    papers = load_json(papers_path)
    sources = papers.get("sources", [])
    notes = [
        f"Literature scan run: {scan_run}",
        f"Source database: {artifacts.get('source_database')}",
        f"Sources found: {artifacts.get('sources_count')}",
    ]
    peer_reviewed = [source for source in sources if source.get("evidence_tier") == "peer-reviewed"]
    semantic_enriched = [source for source in sources if source.get("semantic_scholar")]
    if peer_reviewed:
        notes.append("Peer-reviewed leads: " + "; ".join(str(source.get("title")) for source in peer_reviewed[:3]))
    if semantic_enriched:
        notes.append("Citation context available from Semantic Scholar for: " + "; ".join(str(source.get("title")) for source in semantic_enriched[:3]))
    return notes, {
        "scan_run": str(scan_run),
        "artifacts": artifacts,
        "papers": papers,
        "sources_count": len(sources),
        "peer_reviewed_count": len(peer_reviewed),
        "semantic_enriched_count": len(semantic_enriched),
    }


def fetch_json_url(url: str, timeout: int = 20, headers: dict[str, str] | None = None) -> dict[str, Any]:
    request_headers = {"User-Agent": "sam-hermes-stack/0.1"}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_text_url(url: str, timeout: int = 20, headers: dict[str, str] | None = None) -> str:
    request_headers = {"User-Agent": "sam-hermes-stack/0.1"}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def extract_openalex_authors(work: dict[str, Any]) -> list[str]:
    authors: list[str] = []
    for authorship in work.get("authorships", [])[:8]:
        author = authorship.get("author") or {}
        name = author.get("display_name")
        if name:
            authors.append(str(name))
    return authors


def classify_source_tier(work: dict[str, Any]) -> str:
    source = work.get("primary_location", {}).get("source") or {}
    source_type = (source.get("type") or "").lower()
    work_type = (work.get("type") or "").lower()
    if work_type in {"preprint", "posted-content"} or "preprint" in source_type:
        return "preprint"
    if source_type == "journal" or work_type in {"article", "review"}:
        return "peer-reviewed"
    if source_type in {"repository", "book series"}:
        return "primary"
    if work_type in {"book", "book-chapter", "report"}:
        return "secondary"
    return "unclassified"


def normalize_openalex_work(work: dict[str, Any]) -> dict[str, Any]:
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    doi = work.get("doi")
    return {
        "title": work.get("title") or "Untitled",
        "authors": extract_openalex_authors(work),
        "year": work.get("publication_year"),
        "venue": source.get("display_name"),
        "source_type": source.get("type"),
        "work_type": work.get("type"),
        "doi": doi,
        "url": doi or work.get("id") or location.get("landing_page_url"),
        "cited_by_count": work.get("cited_by_count", 0),
        "abstract": abstract_from_openalex(work),
        "source_database": "OpenAlex",
        "evidence_tier": classify_source_tier(work),
        "is_open_access": bool((work.get("open_access") or {}).get("is_oa")),
    }


def abstract_from_openalex(work: dict[str, Any]) -> str:
    inverted = work.get("abstract_inverted_index")
    if not isinstance(inverted, dict):
        return ""
    positioned: list[tuple[int, str]] = []
    for word, positions in inverted.items():
        if isinstance(positions, list):
            positioned.extend((int(position), str(word)) for position in positions)
    return " ".join(word for _, word in sorted(positioned))[:1200]


def load_literature_fixture(path_text: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    fixture_path = Path(path_text).expanduser().resolve()
    payload = load_json(fixture_path)
    if "results" in payload:
        works = [normalize_openalex_work(work) for work in payload.get("results", [])]
    else:
        works = payload.get("sources", [])
    return works, {
        "mode": "fixture",
        "fixture_path": str(fixture_path),
        "database": payload.get("database", "fixture"),
        "query": payload.get("query"),
    }


def search_openalex(topic: str, limit: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    params = urllib.parse.urlencode(
        {
            "search": topic,
            "per-page": max(1, min(limit, 25)),
            "sort": "cited_by_count:desc",
        }
    )
    url = f"https://api.openalex.org/works?{params}"
    payload = fetch_json_url(url)
    works = [normalize_openalex_work(work) for work in payload.get("results", [])]
    return works, {"mode": "live", "database": "OpenAlex", "url": url}


def ncbi_common_params() -> dict[str, str]:
    params = {"tool": "sam-hermes-stack"}
    email = os.environ.get("SAM_RUNNER_NCBI_EMAIL")
    if email:
        params["email"] = email
    return params


def pubmed_year(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"\b(19|20)\d{2}\b", value)
    return int(match.group(0)) if match else None


def pubmed_doi(summary: dict[str, Any]) -> str | None:
    for article_id in summary.get("articleids", []):
        if article_id.get("idtype") == "doi" and article_id.get("value"):
            return str(article_id["value"])
    elocation = summary.get("elocationid") or ""
    match = re.search(r"10\.\S+", elocation)
    return match.group(0).rstrip(".") if match else None


def classify_pubmed_tier(summary: dict[str, Any]) -> str:
    pubtypes = {str(item).lower() for item in summary.get("pubtype", [])}
    if "preprint" in pubtypes:
        return "preprint"
    if pubtypes & {"journal article", "review", "clinical trial", "randomized controlled trial", "meta-analysis", "systematic review"}:
        return "peer-reviewed"
    if pubtypes & {"book", "book chapter"}:
        return "secondary"
    return "primary"


def normalize_pubmed_summary(summary: dict[str, Any]) -> dict[str, Any]:
    pmid = str(summary.get("uid") or "")
    doi = pubmed_doi(summary)
    authors = [str(author.get("name")) for author in summary.get("authors", []) if author.get("name")]
    return {
        "title": summary.get("title") or "Untitled",
        "authors": authors,
        "year": pubmed_year(summary.get("pubdate") or summary.get("sortpubdate")),
        "venue": summary.get("fulljournalname") or summary.get("source"),
        "source_type": "journal",
        "work_type": ", ".join(summary.get("pubtype", [])),
        "doi": doi,
        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else doi,
        "pmid": pmid,
        "cited_by_count": 0,
        "abstract": "Abstract available in PubMed." if "Has Abstract" in summary.get("attributes", []) else "",
        "source_database": "PubMed",
        "evidence_tier": classify_pubmed_tier(summary),
        "is_open_access": False,
    }


def search_pubmed(topic: str, limit: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    base_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    common = ncbi_common_params()
    search_params = {
        **common,
        "db": "pubmed",
        "term": topic,
        "retmax": str(max(1, min(limit, 25))),
        "retmode": "json",
        "sort": "relevance",
    }
    search_url = f"{base_url}esearch.fcgi?{urllib.parse.urlencode(search_params)}"
    search_payload = fetch_json_url(search_url)
    ids = search_payload.get("esearchresult", {}).get("idlist", [])
    if not ids:
        return [], {
            "mode": "live",
            "database": "PubMed",
            "url": search_url,
            "esearch_count": int(search_payload.get("esearchresult", {}).get("count", 0)),
        }

    summary_params = {
        **common,
        "db": "pubmed",
        "id": ",".join(ids),
        "retmode": "json",
    }
    summary_url = f"{base_url}esummary.fcgi?{urllib.parse.urlencode(summary_params)}"
    summary_payload = fetch_json_url(summary_url)
    result = summary_payload.get("result", {})
    works = [normalize_pubmed_summary(result[uid]) for uid in result.get("uids", []) if isinstance(result.get(uid), dict)]
    return works, {
        "mode": "live",
        "database": "PubMed",
        "url": search_url,
        "summary_url": summary_url,
        "esearch_count": int(search_payload.get("esearchresult", {}).get("count", 0)),
    }


def xml_text(node: ET.Element, path: str, namespaces: dict[str, str]) -> str | None:
    found = node.find(path, namespaces)
    return found.text.strip() if found is not None and found.text else None


def arxiv_id_from_url(value: str | None) -> str | None:
    if not value:
        return None
    return value.rstrip("/").rsplit("/", 1)[-1]


def arxiv_year(value: str | None) -> int | None:
    if not value:
        return None
    match = re.match(r"(\d{4})", value)
    return int(match.group(1)) if match else None


def normalize_arxiv_entry(entry: ET.Element, namespaces: dict[str, str]) -> dict[str, Any]:
    entry_id = xml_text(entry, "atom:id", namespaces)
    arxiv_id = arxiv_id_from_url(entry_id)
    authors = [
        name.text.strip()
        for name in entry.findall("atom:author/atom:name", namespaces)
        if name.text and name.text.strip()
    ]
    categories = [category.attrib.get("term", "") for category in entry.findall("atom:category", namespaces) if category.attrib.get("term")]
    primary_category = entry.find("arxiv:primary_category", namespaces)
    primary_category_term = primary_category.attrib.get("term") if primary_category is not None else (categories[0] if categories else None)
    doi = xml_text(entry, "arxiv:doi", namespaces)
    pdf_url = None
    for link in entry.findall("atom:link", namespaces):
        if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
            pdf_url = link.attrib.get("href")
            break
    return {
        "title": re.sub(r"\s+", " ", xml_text(entry, "atom:title", namespaces) or "Untitled"),
        "authors": authors,
        "year": arxiv_year(xml_text(entry, "atom:published", namespaces)),
        "venue": "arXiv",
        "source_type": "preprint-server",
        "work_type": "preprint",
        "doi": doi,
        "url": entry_id,
        "pdf_url": pdf_url,
        "arxiv_id": arxiv_id,
        "primary_category": primary_category_term,
        "categories": categories,
        "journal_ref": xml_text(entry, "arxiv:journal_ref", namespaces),
        "comment": xml_text(entry, "arxiv:comment", namespaces),
        "cited_by_count": 0,
        "abstract": re.sub(r"\s+", " ", xml_text(entry, "atom:summary", namespaces) or "")[:1200],
        "source_database": "arXiv",
        "evidence_tier": "preprint",
        "is_open_access": True,
    }


def parse_arxiv_feed(xml_text_value: str) -> list[dict[str, Any]]:
    namespaces = {
        "atom": "http://www.w3.org/2005/Atom",
        "arxiv": "http://arxiv.org/schemas/atom",
        "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
    }
    root = ET.fromstring(xml_text_value)
    return [normalize_arxiv_entry(entry, namespaces) for entry in root.findall("atom:entry", namespaces)]


def search_arxiv(topic: str, limit: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    params = urllib.parse.urlencode(
        {
            "search_query": f"all:{topic}",
            "start": 0,
            "max_results": max(1, min(limit, 25)),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
    )
    url = f"https://export.arxiv.org/api/query?{params}"
    payload = fetch_text_url(url)
    works = parse_arxiv_feed(payload)
    return works, {"mode": "live", "database": "arXiv", "url": url}


def normalize_doi(value: str | None) -> str | None:
    if not value:
        return None
    doi = value.strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.IGNORECASE)
    return doi or None


def normalize_crossref_message(message: dict[str, Any]) -> dict[str, Any]:
    container = message.get("container-title") or []
    published = message.get("published-print") or message.get("published-online") or message.get("published")
    date_parts = published.get("date-parts", []) if isinstance(published, dict) else []
    published_date = "-".join(str(part) for part in date_parts[0]) if date_parts else None
    return {
        "doi": message.get("DOI"),
        "publisher": message.get("publisher"),
        "container_title": container[0] if container else None,
        "published_date": published_date,
        "reference_count": message.get("reference-count"),
        "type": message.get("type"),
        "is_referenced_by_count": message.get("is-referenced-by-count"),
        "title": (message.get("title") or [None])[0],
    }


def load_crossref_fixture(path_text: str) -> dict[str, dict[str, Any]]:
    payload = load_json(Path(path_text).expanduser().resolve())
    items = payload.get("items", payload.get("works", []))
    by_doi: dict[str, dict[str, Any]] = {}
    for item in items:
        message = item.get("message", item)
        doi = normalize_doi(message.get("DOI") or item.get("doi"))
        if doi:
            by_doi[doi.lower()] = normalize_crossref_message(message)
    return by_doi


def fetch_crossref_work(doi: str) -> dict[str, Any]:
    encoded = urllib.parse.quote(doi, safe="")
    payload = fetch_json_url(f"https://api.crossref.org/works/{encoded}")
    return normalize_crossref_message(payload.get("message", {}))


def enrich_sources_with_crossref(
    sources: list[dict[str, Any]],
    fixture_path: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    fixture = load_crossref_fixture(fixture_path) if fixture_path else None
    mode = "fixture" if fixture is not None else "live"
    enriched: list[dict[str, Any]] = []
    attempts = 0
    successes = 0
    failures: list[dict[str, str]] = []

    for source in sources:
        updated = dict(source)
        doi = normalize_doi(str(source.get("doi") or ""))
        if not doi:
            updated["crossref"] = None
            enriched.append(updated)
            continue

        attempts += 1
        try:
            metadata = fixture.get(doi.lower()) if fixture is not None else fetch_crossref_work(doi)
        except Exception as error:
            metadata = None
            failures.append({"doi": doi, "error": str(error)})

        if metadata:
            successes += 1
            updated["crossref"] = metadata
            if metadata.get("publisher"):
                updated["publisher"] = metadata["publisher"]
            if metadata.get("container_title"):
                updated["crossref_container_title"] = metadata["container_title"]
            if metadata.get("published_date"):
                updated["crossref_published_date"] = metadata["published_date"]
            if metadata.get("reference_count") is not None:
                updated["reference_count"] = metadata["reference_count"]
        else:
            updated["crossref"] = None
            if fixture is not None:
                failures.append({"doi": doi, "error": "not found in fixture"})
        enriched.append(updated)

    return enriched, {
        "enabled": True,
        "mode": mode,
        "attempts": attempts,
        "successes": successes,
        "failures": failures,
        "fixture_path": str(Path(fixture_path).expanduser().resolve()) if fixture_path else None,
    }


def write_crossref_enrichment(run_dir: Path, crossref_meta: dict[str, Any], sources: list[dict[str, Any]]) -> str:
    path = run_dir / "crossref-enrichment.json"
    enriched = [
        {
            "title": source.get("title"),
            "doi": source.get("doi"),
            "crossref": source.get("crossref"),
            "publisher": source.get("publisher"),
            "reference_count": source.get("reference_count"),
        }
        for source in sources
        if source.get("doi")
    ]
    write_json(path, {"crossref": crossref_meta, "sources": enriched})
    return str(path)


def semantic_scholar_headers() -> dict[str, str]:
    api_key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
    return {"x-api-key": api_key} if api_key else {}


def semantic_scholar_identifier(source: dict[str, Any]) -> str | None:
    doi = normalize_doi(str(source.get("doi") or ""))
    if doi:
        return f"DOI:{doi}"
    pmid = str(source.get("pmid") or "").strip()
    if pmid:
        return f"PMID:{pmid}"
    url = str(source.get("url") or "").strip()
    return url or None


def normalize_semantic_scholar_paper(payload: dict[str, Any]) -> dict[str, Any]:
    references = payload.get("references") or []
    citations = payload.get("citations") or []
    return {
        "paper_id": payload.get("paperId"),
        "title": payload.get("title"),
        "url": payload.get("url"),
        "citation_count": payload.get("citationCount", 0),
        "influential_citation_count": payload.get("influentialCitationCount", 0),
        "reference_count": len(references),
        "citation_sample_count": len(citations),
        "top_references": [
            {
                "paper_id": item.get("paperId"),
                "title": item.get("title"),
                "year": item.get("year"),
                "citation_count": item.get("citationCount", 0),
            }
            for item in references[:5]
            if item
        ],
        "top_citations": [
            {
                "paper_id": item.get("paperId"),
                "title": item.get("title"),
                "year": item.get("year"),
                "citation_count": item.get("citationCount", 0),
            }
            for item in citations[:5]
            if item
        ],
    }


def load_semantic_scholar_fixture(path_text: str) -> dict[str, dict[str, Any]]:
    payload = load_json(Path(path_text).expanduser().resolve())
    items = payload.get("items", payload.get("papers", []))
    by_key: dict[str, dict[str, Any]] = {}
    for item in items:
        keys = [item.get("doi"), item.get("pmid"), item.get("paper_id"), item.get("paperId"), item.get("url")]
        for key in keys:
            if key:
                normalized_key = str(key).lower()
                by_key[normalized_key] = item
                if normalized_key.startswith("10."):
                    by_key[f"doi:{normalized_key}"] = item
                if normalized_key.isdigit():
                    by_key[f"pmid:{normalized_key}"] = item
    return by_key


def fetch_semantic_scholar_paper(identifier: str) -> dict[str, Any]:
    fields = ",".join(
        [
            "paperId",
            "title",
            "url",
            "citationCount",
            "influentialCitationCount",
            "references.paperId",
            "references.title",
            "references.year",
            "references.citationCount",
            "citations.paperId",
            "citations.title",
            "citations.year",
            "citations.citationCount",
        ]
    )
    encoded = urllib.parse.quote(identifier, safe="")
    url = f"https://api.semanticscholar.org/graph/v1/paper/{encoded}?{urllib.parse.urlencode({'fields': fields})}"
    return normalize_semantic_scholar_paper(fetch_json_url(url, headers=semantic_scholar_headers()))


def enrich_sources_with_semantic_scholar(
    sources: list[dict[str, Any]],
    fixture_path: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    fixture = load_semantic_scholar_fixture(fixture_path) if fixture_path else None
    mode = "fixture" if fixture is not None else "live"
    enriched: list[dict[str, Any]] = []
    attempts = 0
    successes = 0
    failures: list[dict[str, str]] = []

    for source in sources:
        updated = dict(source)
        identifier = semantic_scholar_identifier(source)
        if not identifier:
            updated["semantic_scholar"] = None
            enriched.append(updated)
            continue

        attempts += 1
        try:
            if fixture is not None:
                lookup_keys = [
                    identifier.lower(),
                    str(source.get("doi") or "").lower(),
                    str(source.get("pmid") or "").lower(),
                    str(source.get("url") or "").lower(),
                ]
                metadata = next((fixture[key] for key in lookup_keys if key and key in fixture), None)
                if metadata:
                    metadata = normalize_semantic_scholar_paper(metadata)
            else:
                metadata = fetch_semantic_scholar_paper(identifier)
        except Exception as error:
            metadata = None
            failures.append({"identifier": identifier, "error": str(error)})

        if metadata:
            successes += 1
            updated["semantic_scholar"] = metadata
            updated["semantic_scholar_id"] = metadata.get("paper_id")
            updated["semantic_scholar_url"] = metadata.get("url")
            updated["semantic_citation_count"] = metadata.get("citation_count", 0)
            updated["semantic_influential_citation_count"] = metadata.get("influential_citation_count", 0)
            updated["semantic_reference_count"] = metadata.get("reference_count", 0)
        else:
            updated["semantic_scholar"] = None
            if fixture is not None:
                failures.append({"identifier": identifier, "error": "not found in fixture"})
        enriched.append(updated)

    return enriched, {
        "enabled": True,
        "mode": mode,
        "attempts": attempts,
        "successes": successes,
        "failures": failures,
        "fixture_path": str(Path(fixture_path).expanduser().resolve()) if fixture_path else None,
        "api_key_configured": bool(os.environ.get("SEMANTIC_SCHOLAR_API_KEY")),
    }


def write_semantic_scholar_enrichment(run_dir: Path, semantic_meta: dict[str, Any], sources: list[dict[str, Any]]) -> str:
    path = run_dir / "semantic-scholar-enrichment.json"
    enriched = [
        {
            "title": source.get("title"),
            "doi": source.get("doi"),
            "pmid": source.get("pmid"),
            "semantic_scholar": source.get("semantic_scholar"),
        }
        for source in sources
        if source.get("semantic_scholar") is not None
    ]
    write_json(path, {"semantic_scholar": semantic_meta, "sources": enriched})
    return str(path)


def score_source_quality(source: dict[str, Any]) -> dict[str, Any]:
    score = 0
    reasons: list[str] = []
    cautions: list[str] = []
    tier = source.get("evidence_tier")
    database = source.get("source_database")
    year = source.get("year") or 0

    tier_scores = {
        "peer-reviewed": 35,
        "primary": 28,
        "secondary": 24,
        "preprint": 18,
        "unclassified": 8,
    }
    tier_score = tier_scores.get(str(tier), 8)
    score += tier_score
    reasons.append(f"evidence tier: {tier or 'unclassified'} (+{tier_score})")
    if tier == "preprint":
        cautions.append("preprint; not treated as peer-reviewed evidence")

    database_scores = {
        "PubMed": 18,
        "OpenAlex": 14,
        "arXiv": 12,
        "fixture": 8,
    }
    database_score = database_scores.get(str(database), 8)
    score += database_score
    reasons.append(f"source database: {database or 'unknown'} (+{database_score})")

    if source.get("doi"):
        score += 8
        reasons.append("DOI present (+8)")
    elif source.get("arxiv_id") or source.get("pmid"):
        score += 6
        reasons.append("stable source identifier present (+6)")
    else:
        cautions.append("no DOI, PMID, or arXiv identifier")

    if source.get("abstract"):
        score += 8
        reasons.append("abstract available (+8)")
    else:
        cautions.append("abstract unavailable")

    if isinstance(year, int) and year >= 2022:
        score += 7
        reasons.append("recent publication/preprint (+7)")
    elif isinstance(year, int) and year >= 2015:
        score += 4
        reasons.append("moderately recent source (+4)")
    elif year:
        cautions.append("older source; check for newer work")

    semantic_citations = int(source.get("semantic_citation_count") or source.get("cited_by_count") or 0)
    if semantic_citations >= 100:
        score += 10
        reasons.append("high citation context (+10)")
    elif semantic_citations >= 25:
        score += 7
        reasons.append("moderate citation context (+7)")
    elif semantic_citations > 0:
        score += 4
        reasons.append("some citation context (+4)")

    influential = int(source.get("semantic_influential_citation_count") or 0)
    if influential >= 10:
        score += 5
        reasons.append("influential citation signal (+5)")
    elif influential > 0:
        score += 3
        reasons.append("some influential citation signal (+3)")

    if source.get("crossref"):
        score += 5
        reasons.append("Crossref metadata confirmed (+5)")
    if source.get("semantic_scholar"):
        score += 5
        reasons.append("Semantic Scholar context available (+5)")

    if source.get("journal_ref") and tier == "preprint":
        score += 4
        reasons.append("preprint includes journal/workshop reference (+4)")

    score = max(0, min(100, score))
    if score >= 80:
        label = "strong"
    elif score >= 60:
        label = "useful"
    elif score >= 40:
        label = "context"
    else:
        label = "weak"

    return {
        "score": score,
        "label": label,
        "reasons": reasons,
        "cautions": cautions,
    }


def apply_source_quality_scores(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    scored = []
    for source in sources:
        updated = dict(source)
        updated["quality"] = score_source_quality(updated)
        scored.append(updated)
    return scored


def write_literature_scan_artifacts(
    run_dir: Path,
    topic: str,
    domain: str,
    sources: list[dict[str, Any]],
    search_meta: dict[str, Any],
    limit: int,
    crossref_meta: dict[str, Any] | None = None,
    semantic_meta: dict[str, Any] | None = None,
) -> dict[str, str]:
    source_table_path = run_dir / "source-table.md"
    papers_json_path = run_dir / "papers.json"
    search_strategy_path = run_dir / "search-strategy.md"
    evidence_map_path = run_dir / "evidence-map.md"
    excluded_sources_path = run_dir / "excluded-sources.md"

    table_lines = [
        "# Source Table",
        "",
        "| Quality | Tier | Year | Title | Authors | Venue | Publisher | DOI/URL | Cited By | Semantic Citations | References |",
        "| ---: | --- | ---: | --- | --- | --- | --- | --- | ---: | ---: | ---: |",
    ]
    for source in sources:
        authors = ", ".join(source.get("authors", [])[:3])
        if len(source.get("authors", [])) > 3:
            authors += " et al."
        quality = source.get("quality") or {}
        table_lines.append(
            "| {quality_score} | {tier} | {year} | {title} | {authors} | {venue} | {publisher} | {url} | {cited} | {semantic_citations} | {references} |".format(
                quality_score=quality.get("score", ""),
                tier=source.get("evidence_tier") or "unclassified",
                year=source.get("year") or "",
                title=str(source.get("title") or "").replace("|", "\\|"),
                authors=authors.replace("|", "\\|"),
                venue=str(source.get("crossref_container_title") or source.get("venue") or "").replace("|", "\\|"),
                publisher=str(source.get("publisher") or "").replace("|", "\\|"),
                url=source.get("doi") or source.get("url") or "",
                cited=source.get("cited_by_count", 0),
                references=source.get("semantic_reference_count", source.get("reference_count", "")),
                semantic_citations=source.get("semantic_citation_count", ""),
            )
        )
    source_table_path.write_text("\n".join(table_lines) + "\n", encoding="utf-8")
    write_json(papers_json_path, {"topic": topic, "domain": domain, "sources": sources})

    search_strategy_path.write_text(
        "\n".join(
            [
                "# Search Strategy",
                "",
                f"- Topic: {topic}",
                f"- Domain: {domain}",
                f"- Mode: {search_meta.get('mode')}",
                f"- Database: {search_meta.get('database', 'fixture')}",
                f"- Limit: {limit}",
                f"- Fixture path: `{search_meta.get('fixture_path')}`" if search_meta.get("fixture_path") else "- Fixture path: none",
                f"- Query URL: `{search_meta.get('url')}`" if search_meta.get("url") else "- Query URL: none",
                f"- Crossref enrichment: {bool(crossref_meta and crossref_meta.get('enabled'))}",
                f"- Crossref mode: {crossref_meta.get('mode')}" if crossref_meta else "- Crossref mode: none",
                f"- Crossref attempts: {crossref_meta.get('attempts')}" if crossref_meta else "- Crossref attempts: 0",
                f"- Crossref successes: {crossref_meta.get('successes')}" if crossref_meta else "- Crossref successes: 0",
                f"- Semantic Scholar enrichment: {bool(semantic_meta and semantic_meta.get('enabled'))}",
                f"- Semantic Scholar mode: {semantic_meta.get('mode')}" if semantic_meta else "- Semantic Scholar mode: none",
                f"- Semantic Scholar attempts: {semantic_meta.get('attempts')}" if semantic_meta else "- Semantic Scholar attempts: 0",
                f"- Semantic Scholar successes: {semantic_meta.get('successes')}" if semantic_meta else "- Semantic Scholar successes: 0",
                "",
                "## Limitations",
                "",
                "- This is an initial scan, not a comprehensive systematic review.",
                "- Source tier labels are heuristic and require human review.",
                "- Peer-reviewed status is inferred from available metadata and should be verified before high-stakes use.",
                "- Citation counts are contextual signals, not proof that a claim is true.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    peer_reviewed = [source for source in sources if source.get("evidence_tier") == "peer-reviewed"]
    preprints = [source for source in sources if source.get("evidence_tier") == "preprint"]
    read_first = sorted(sources, key=lambda item: int((item.get("quality") or {}).get("score", 0)), reverse=True)
    evidence_map_path.write_text(
        "\n".join(
            [
                "# Evidence Map",
                "",
                "## Read First",
                "",
                markdown_list(
                    [
                        f"{source.get('title', 'Untitled')} ({(source.get('quality') or {}).get('score', 0)}/100, {(source.get('quality') or {}).get('label', 'unscored')})"
                        for source in read_first[:8]
                    ]
                ).rstrip(),
                "",
                "## Strongest Scholarly Leads",
                "",
                markdown_list([source.get("title", "Untitled") for source in peer_reviewed[:8]]).rstrip(),
                "",
                "## Preprints And Early Signals",
                "",
                markdown_list([source.get("title", "Untitled") for source in preprints[:8]]).rstrip(),
                "",
                "## Evidence Gaps",
                "",
                "- Read abstracts and full text before using individual claims.",
                "- Check whether key papers have replications, critiques, or newer reviews.",
                "- Add domain-specific databases when OpenAlex is too broad.",
                "",
                "## Next Questions",
                "",
                markdown_list(
                    [
                        f"Which peer-reviewed sources most directly answer: {topic}?",
                        "Are there recent review papers or meta-analyses?",
                        "Which claims are supported by primary evidence versus citation popularity?",
                    ]
                ).rstrip(),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    excluded_sources_path.write_text(
        "\n".join(
            [
                "# Excluded Sources",
                "",
                "- General web pages were not searched in this workflow.",
                "- Blogs, social posts, SEO pages, and forum comments are excluded unless Shawn supplies them for context.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "source_table_path": str(source_table_path),
        "papers_json_path": str(papers_json_path),
        "search_strategy_path": str(search_strategy_path),
        "evidence_map_path": str(evidence_map_path),
        "excluded_sources_path": str(excluded_sources_path),
    }


def evaluate_literature_scan(eval_def: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    criteria_results = []
    source_table = Path(artifact.get("source_table_path") or "")
    papers_json = Path(artifact.get("papers_json_path") or "")
    search_strategy = Path(artifact.get("search_strategy_path") or "")
    evidence_map = Path(artifact.get("evidence_map_path") or "")
    source_text = source_table.read_text(encoding="utf-8") if source_table.is_file() else ""
    strategy_text = search_strategy.read_text(encoding="utf-8") if search_strategy.is_file() else ""
    evidence_text = evidence_map.read_text(encoding="utf-8") if evidence_map.is_file() else ""
    sources = artifact.get("sources", [])

    for criterion in eval_def.get("criteria", []):
        criterion_id = criterion["id"]
        passed = False
        evidence = "not evaluated"

        if criterion_id == "search-strategy":
            passed = search_strategy.is_file() and "## Limitations" in strategy_text and bool(artifact.get("search_mode"))
            evidence = f"search_strategy_path={search_strategy}"
        elif criterion_id == "scholarly-sources":
            passed = papers_json.is_file() and any(source.get("title") and (source.get("doi") or source.get("url")) for source in sources)
            evidence = f"sources_count={len(sources)}"
        elif criterion_id == "source-tiering":
            tiers = {source.get("evidence_tier") for source in sources}
            passed = bool(tiers - {None, "", "unclassified"}) and "Tier" in source_text
            evidence = f"tiers={sorted(str(tier) for tier in tiers if tier)}"
        elif criterion_id == "quality-scoring":
            scores = [source.get("quality", {}).get("score") for source in sources]
            passed = bool(scores) and all(isinstance(score, int) for score in scores) and "Quality" in source_text
            evidence = f"quality_scores={scores[:5]}"
        elif criterion_id == "evidence-map":
            passed = evidence_map.is_file() and "## Evidence Gaps" in evidence_text and "## Next Questions" in evidence_text
            evidence = f"evidence_map_path={evidence_map}"
        elif criterion_id == "limitations":
            passed = "not a comprehensive systematic review" in strategy_text and "heuristic" in strategy_text
            evidence = "search limitations are stated"
        elif criterion_id == "next-questions":
            passed = evidence_text.count("?") >= 2
            evidence = "evidence map includes follow-up questions"
        elif criterion_id == "crossref-enrichment":
            if not artifact.get("crossref_requested"):
                passed = True
                evidence = "Crossref enrichment was not requested"
            else:
                passed = bool(artifact.get("crossref_enrichment_path")) and artifact.get("crossref_attempts", 0) > 0
                evidence = f"crossref_successes={artifact.get('crossref_successes', 0)}"
        elif criterion_id == "crossref-failures-logged":
            if not artifact.get("crossref_requested"):
                passed = True
                evidence = "Crossref enrichment was not requested"
            else:
                passed = bool(artifact.get("crossref_enrichment_path")) and "Crossref attempts" in strategy_text
                evidence = f"crossref_failures={artifact.get('crossref_failures_count', 0)}"
        elif criterion_id == "semantic-scholar-enrichment":
            if not artifact.get("semantic_scholar_requested"):
                passed = True
                evidence = "Semantic Scholar enrichment was not requested"
            else:
                passed = bool(artifact.get("semantic_scholar_enrichment_path")) and artifact.get("semantic_scholar_attempts", 0) > 0
                evidence = f"semantic_scholar_successes={artifact.get('semantic_scholar_successes', 0)}"
        elif criterion_id == "semantic-scholar-failures-logged":
            if not artifact.get("semantic_scholar_requested"):
                passed = True
                evidence = "Semantic Scholar enrichment was not requested"
            else:
                passed = bool(artifact.get("semantic_scholar_enrichment_path")) and "Semantic Scholar attempts" in strategy_text
                evidence = f"semantic_scholar_failures={artifact.get('semantic_scholar_failures_count', 0)}"

        criteria_results.append(criterion_result(criterion, passed, evidence))

    return scorecard_result(eval_def, criteria_results)


def run_literature_scan(args: argparse.Namespace) -> int:
    eval_id = args.eval or "literature-scan"
    eval_def = load_json(EVALS_DIR / f"{eval_id}.json")
    run_dir = create_run_dir("literature-scan")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})

    if args.fixture:
        sources, search_meta = load_literature_fixture(args.fixture)
    elif args.database == "arxiv":
        sources, search_meta = search_arxiv(args.topic, args.limit)
    elif args.database == "pubmed":
        sources, search_meta = search_pubmed(args.topic, args.limit)
    else:
        sources, search_meta = search_openalex(args.topic, args.limit)
    sources = sources[: args.limit]
    append_action(
        run_dir,
        {"event": "literature-sources-loaded", "mode": search_meta.get("mode"), "count": len(sources)},
    )

    crossref_meta: dict[str, Any] | None = None
    crossref_enrichment_path = None
    if args.enrich_crossref:
        sources, crossref_meta = enrich_sources_with_crossref(sources, args.crossref_fixture)
        crossref_enrichment_path = write_crossref_enrichment(run_dir, crossref_meta, sources)
        append_action(
            run_dir,
            {
                "event": "crossref-enrichment-complete",
                "mode": crossref_meta.get("mode"),
                "attempts": crossref_meta.get("attempts"),
                "successes": crossref_meta.get("successes"),
                "failures": len(crossref_meta.get("failures", [])),
            },
        )

    semantic_meta: dict[str, Any] | None = None
    semantic_scholar_enrichment_path = None
    if args.enrich_semantic_scholar:
        sources, semantic_meta = enrich_sources_with_semantic_scholar(sources, args.semantic_scholar_fixture)
        semantic_scholar_enrichment_path = write_semantic_scholar_enrichment(run_dir, semantic_meta, sources)
        append_action(
            run_dir,
            {
                "event": "semantic-scholar-enrichment-complete",
                "mode": semantic_meta.get("mode"),
                "attempts": semantic_meta.get("attempts"),
                "successes": semantic_meta.get("successes"),
                "failures": len(semantic_meta.get("failures", [])),
            },
        )

    sources = apply_source_quality_scores(sources)
    append_action(run_dir, {"event": "source-quality-scored", "count": len(sources)})

    artifact_paths = write_literature_scan_artifacts(
        run_dir,
        args.topic,
        args.domain,
        sources,
        search_meta,
        args.limit,
        crossref_meta,
        semantic_meta,
    )
    request = {
        "workflow": "literature-scan",
        "eval": eval_id,
        "topic": args.topic,
        "domain": args.domain,
        "limit": args.limit,
        "database": args.database,
        "fixture": args.fixture,
        "search_mode": search_meta.get("mode"),
        "enrich_crossref": args.enrich_crossref,
        "crossref_fixture": args.crossref_fixture,
        "enrich_semantic_scholar": args.enrich_semantic_scholar,
        "semantic_scholar_fixture": args.semantic_scholar_fixture,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        "\n".join(
            [
                "# Run Request",
                "",
                "- Workflow: literature-scan",
                f"- Eval: {eval_id}",
                f"- Topic: {args.topic}",
                f"- Domain: {args.domain}",
                f"- Database: {search_meta.get('database', args.database)}",
                f"- Limit: {args.limit}",
                f"- Search mode: {search_meta.get('mode')}",
                f"- Crossref enrichment: {args.enrich_crossref}",
                f"- Semantic Scholar enrichment: {args.enrich_semantic_scholar}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    artifact: dict[str, Any] = {
        **artifact_paths,
        "topic": args.topic,
        "domain": args.domain,
        "limit": args.limit,
        "search_mode": search_meta.get("mode"),
        "source_database": search_meta.get("database", args.database),
        "source_url": search_meta.get("url"),
        "sources_count": len(sources),
        "sources": sources,
        "crossref_requested": args.enrich_crossref,
        "crossref_enrichment_path": crossref_enrichment_path,
        "crossref_mode": crossref_meta.get("mode") if crossref_meta else None,
        "crossref_attempts": crossref_meta.get("attempts", 0) if crossref_meta else 0,
        "crossref_successes": crossref_meta.get("successes", 0) if crossref_meta else 0,
        "crossref_failures_count": len(crossref_meta.get("failures", [])) if crossref_meta else 0,
        "semantic_scholar_requested": args.enrich_semantic_scholar,
        "semantic_scholar_enrichment_path": semantic_scholar_enrichment_path,
        "semantic_scholar_mode": semantic_meta.get("mode") if semantic_meta else None,
        "semantic_scholar_attempts": semantic_meta.get("attempts", 0) if semantic_meta else 0,
        "semantic_scholar_successes": semantic_meta.get("successes", 0) if semantic_meta else 0,
        "semantic_scholar_failures_count": len(semantic_meta.get("failures", [])) if semantic_meta else 0,
    }
    write_json(run_dir / "artifacts.json", artifact)
    eval_result = evaluate_literature_scan(eval_def, artifact)
    write_json(run_dir / "eval-result.json", eval_result)
    write_run_summary(
        run_dir,
        "literature-scan",
        eval_result,
        [
            f"- Topic: {args.topic}",
            f"- Domain: {args.domain}",
            f"- Search mode: {search_meta.get('mode')}",
            f"- Sources found: {len(sources)}",
            f"- Crossref enrichment: {args.enrich_crossref}",
            f"- Crossref successes: {crossref_meta.get('successes', 0) if crossref_meta else 0}",
            f"- Semantic Scholar enrichment: {args.enrich_semantic_scholar}",
            f"- Semantic Scholar successes: {semantic_meta.get('successes', 0) if semantic_meta else 0}",
            f"- Source table: `{artifact_paths['source_table_path']}`",
            f"- Evidence map: `{artifact_paths['evidence_map_path']}`",
        ],
    )

    print(json.dumps({"run_dir": str(run_dir), "passed": eval_result["passed"]}, indent=2))
    return 0 if eval_result["passed"] else 2


def build_research_brief(topic: str, audience: str, context_notes: list[str], scan_context: dict[str, Any] | None = None) -> dict[str, Any]:
    thesis = f"{topic} should be treated as a structured research question for {audience}, with claims separated from assumptions and follow-up questions."
    if context_notes:
        context_summary = context_notes
    else:
        context_summary = [
            "No external sources or source files were supplied.",
            "This brief is a local structure pass, not a verified literature review.",
        ]

    assumptions = [
        "The topic is broad enough to need staged research rather than one final answer.",
        "A useful first pass should expose uncertainty instead of hiding it.",
        "External verification should be added before using this brief for public claims or high-stakes decisions.",
    ]
    open_questions = [
        f"What are the strongest primary sources for {topic}?",
        f"Which claims about {topic} are contested or time-sensitive?",
        f"What would {audience} need next: a decision memo, source review, implementation plan, or glossary?",
    ]
    next_actions = [
        "Gather primary sources or trusted project notes.",
        "Convert the strongest claims into a source-backed evidence table.",
        "Run a follow-up brief after source notes are available.",
    ]
    source_limitations = [
        "No internet search was performed by this runner workflow.",
        "No external source is treated as verified unless supplied in context and later checked.",
    ]
    if scan_context:
        source_limitations = [
            f"Brief is based on literature scan run: {scan_context['scan_run']}",
            "The scan is an initial source-discovery pass, not a comprehensive systematic review.",
            "Source tier labels and citation metrics are contextual signals requiring human review.",
        ]
        next_actions = [
            "Read the strongest source abstracts and full text before relying on individual claims.",
            "Use the evidence map to separate strong evidence, useful leads, and gaps.",
            "Store the final reviewed synthesis in GBrain if it will be reused.",
        ]
    if context_notes:
        next_actions.insert(0, "Validate the supplied context notes against primary sources.")

    return {
        "topic": topic,
        "audience": audience,
        "thesis": thesis,
        "context_summary": context_summary,
        "analysis_points": [
            "Separate what is known, assumed, and unknown.",
            "Prefer primary sources for factual claims.",
            "Use the brief as a planning artifact until source verification is complete.",
        ],
        "assumptions": assumptions,
        "open_questions": open_questions,
        "next_actions": next_actions,
        "source_limitations": source_limitations,
    }


def write_research_brief_artifacts(run_dir: Path, brief: dict[str, Any]) -> dict[str, str]:
    brief_path = run_dir / "brief.md"
    source_notes_path = run_dir / "source-notes.md"
    open_questions_path = run_dir / "open-questions.md"

    brief_path.write_text(
        "\n".join(
            [
                f"# Research Brief: {brief['topic']}",
                "",
                f"Audience: {brief['audience']}",
                "",
                "## Working Thesis",
                "",
                brief["thesis"],
                "",
                "## Context",
                "",
                markdown_list(brief["context_summary"]).rstrip(),
                "",
                "## Analysis",
                "",
                markdown_list(brief["analysis_points"]).rstrip(),
                "",
                "## Assumptions",
                "",
                markdown_list(brief["assumptions"]).rstrip(),
                "",
                "## Source Limits",
                "",
                markdown_list(brief["source_limitations"]).rstrip(),
                "",
                "## Open Questions",
                "",
                markdown_list(brief["open_questions"]).rstrip(),
                "",
                "## Next Actions",
                "",
                markdown_list(brief["next_actions"]).rstrip(),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    source_notes_path.write_text(
        "\n".join(
            [
                "# Source Notes",
                "",
                "## Supplied Context",
                "",
                markdown_list(brief["context_summary"]).rstrip(),
                "",
                "## Verification Status",
                "",
                "- External verification was not performed in this runner workflow.",
                "- Treat this as a structured starting point until sources are reviewed.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    open_questions_path.write_text(
        "# Open Questions\n\n" + markdown_list(brief["open_questions"]),
        encoding="utf-8",
    )
    return {
        "brief_path": str(brief_path),
        "source_notes_path": str(source_notes_path),
        "open_questions_path": str(open_questions_path),
    }


def evaluate_research_brief(eval_def: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    criteria_results = []
    brief_path = Path(artifact.get("brief_path") or "")
    source_notes_path = Path(artifact.get("source_notes_path") or "")
    open_questions_path = Path(artifact.get("open_questions_path") or "")
    brief_text = brief_path.read_text(encoding="utf-8") if brief_path.is_file() else ""
    source_notes = source_notes_path.read_text(encoding="utf-8") if source_notes_path.is_file() else ""
    open_questions = open_questions_path.read_text(encoding="utf-8") if open_questions_path.is_file() else ""

    for criterion in eval_def.get("criteria", []):
        criterion_id = criterion["id"]
        passed = False
        evidence = "not evaluated"

        if criterion_id == "clear-thesis":
            passed = "## Working Thesis" in brief_text and len(artifact.get("thesis", "")) >= 40
            evidence = "brief includes a working thesis"
        elif criterion_id == "structured-brief":
            required = ["## Context", "## Analysis", "## Assumptions", "## Open Questions", "## Next Actions"]
            passed = brief_path.is_file() and all(section in brief_text for section in required)
            evidence = f"brief_path={brief_path}"
        elif criterion_id == "assumptions-named":
            passed = "## Assumptions" in brief_text and (
                "uncertainty" in brief_text.lower() or "assumption" in brief_text.lower()
            )
            evidence = "assumptions section names uncertainty"
        elif criterion_id == "open-questions":
            passed = open_questions_path.is_file() and open_questions.count("?") >= 2
            evidence = f"open_questions_path={open_questions_path}"
        elif criterion_id == "source-limits":
            passed = "External verification was not performed" in source_notes and (
                "No internet search" in brief_text or "literature scan run" in brief_text
            )
            evidence = "source notes and brief state verification limits"
        elif criterion_id == "next-actions":
            passed = "## Next Actions" in brief_text and "- " in brief_text.split("## Next Actions", 1)[1]
            evidence = "brief includes concrete next actions"

        criteria_results.append(criterion_result(criterion, passed, evidence))

    return scorecard_result(eval_def, criteria_results)


def run_research_brief(args: argparse.Namespace) -> int:
    eval_id = args.eval or "research-brief"
    eval_def = load_json(EVALS_DIR / f"{eval_id}.json")
    run_dir = create_run_dir("research-brief")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})

    context_notes = split_context_notes(args.context)
    scan_notes, scan_context = load_scan_context(args.scan_run)
    context_notes = [*context_notes, *scan_notes]
    brief = build_research_brief(args.topic, args.audience, context_notes, scan_context)
    artifact_paths = write_research_brief_artifacts(run_dir, brief)
    append_action(run_dir, {"event": "research-brief-written", "path": artifact_paths["brief_path"]})

    request = {
        "workflow": "research-brief",
        "eval": eval_id,
        "topic": args.topic,
        "audience": args.audience,
        "context_notes_count": len(context_notes),
        "scan_run": args.scan_run,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        "\n".join(
            [
                "# Run Request",
                "",
                "- Workflow: research-brief",
                f"- Eval: {eval_id}",
                f"- Topic: {args.topic}",
                f"- Audience: {args.audience}",
                f"- Context notes: {len(context_notes)}",
                f"- Scan run: `{args.scan_run}`" if args.scan_run else "- Scan run: none",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    artifact: dict[str, Any] = {
        **artifact_paths,
        "topic": args.topic,
        "audience": args.audience,
        "thesis": brief["thesis"],
        "context_notes_count": len(context_notes),
        "scan_run": scan_context["scan_run"] if scan_context else None,
        "scan_sources_count": scan_context["sources_count"] if scan_context else 0,
        "scan_peer_reviewed_count": scan_context["peer_reviewed_count"] if scan_context else 0,
        "scan_semantic_enriched_count": scan_context["semantic_enriched_count"] if scan_context else 0,
        "external_verification_performed": False,
        "next_actions_count": len(brief["next_actions"]),
        "open_questions_count": len(brief["open_questions"]),
    }
    write_json(run_dir / "artifacts.json", artifact)

    eval_result = evaluate_research_brief(eval_def, artifact)
    write_json(run_dir / "eval-result.json", eval_result)
    write_run_summary(
        run_dir,
        "research-brief",
        eval_result,
        [
            f"- Topic: {args.topic}",
            f"- Audience: {args.audience}",
            f"- Brief path: `{artifact_paths['brief_path']}`",
            f"- Source notes path: `{artifact_paths['source_notes_path']}`",
            f"- Open questions path: `{artifact_paths['open_questions_path']}`",
            f"- Scan run: `{scan_context['scan_run']}`" if scan_context else "- Scan run: none",
            "- External verification performed: False",
        ],
    )

    print(json.dumps({"run_dir": str(run_dir), "passed": eval_result["passed"]}, indent=2))
    return 0 if eval_result["passed"] else 2


def run_child_runner(args: list[str]) -> tuple[int, dict[str, Any] | None, str, str]:
    runner = Path(__file__).with_name("sam-runner")
    completed = subprocess.run(
        [str(runner), *args],
        cwd=str(STACK_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    payload = None
    if completed.stdout.strip():
        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError:
            payload = None
    return completed.returncode, payload, completed.stdout, completed.stderr


def resolve_optional_path(value: str | None) -> str | None:
    if not value:
        return None
    return str(Path(value).expanduser().resolve())


def read_if_exists(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def compact_text(value: Any, max_chars: int = 120) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def run_label(run_path: str | None) -> str:
    if not run_path:
        return "not available"
    return Path(run_path).name


def strip_top_heading(markdown: str) -> str:
    lines = markdown.strip().splitlines()
    if lines and lines[0].startswith("# "):
        return "\n".join(lines[1:]).strip()
    return markdown.strip()


def packet_source_sort_key(source: dict[str, Any]) -> int:
    return int((source.get("quality") or {}).get("score", 0))


def load_packet_sources(scan_run: str | None) -> list[dict[str, Any]]:
    if not scan_run:
        return []
    papers_path = Path(scan_run) / "papers.json"
    if not papers_path.is_file():
        return []
    return load_json(papers_path).get("sources", [])


def synthesize_research_packet(topic: str, domain: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    sorted_sources = sorted(sources, key=packet_source_sort_key, reverse=True)
    top_sources = sorted_sources[:5]
    peer_reviewed_count = sum(1 for source in sources if source.get("evidence_tier") == "peer-reviewed")
    preprint_count = sum(1 for source in sources if source.get("evidence_tier") == "preprint")
    databases = sorted({str(source.get("source_database")) for source in sources if source.get("source_database")})
    top_score = packet_source_sort_key(top_sources[0]) if top_sources else 0

    summary = [
        f"This packet scanned {len(sources)} sources for {topic} in {domain}.",
        f"Databases represented: {', '.join(databases) if databases else 'none'}.",
        f"Evidence mix: {peer_reviewed_count} peer-reviewed source(s), {preprint_count} preprint(s).",
        f"Highest source-quality score: {top_score}/100.",
        "Use these scores to choose reading order; do not treat them as proof that claims are true.",
    ]
    read_first = [
        {
            "title": source.get("title", "Untitled"),
            "score": packet_source_sort_key(source),
            "label": (source.get("quality") or {}).get("label", "unscored"),
            "tier": source.get("evidence_tier"),
            "database": source.get("source_database"),
            "url": source.get("url"),
            "why": "; ".join((source.get("quality") or {}).get("reasons", [])[:3]),
            "cautions": "; ".join((source.get("quality") or {}).get("cautions", [])),
        }
        for source in top_sources
    ]
    claims = []
    for source in top_sources[:6]:
        title = source.get("title", "Untitled")
        tier = source.get("evidence_tier") or "unclassified"
        claims.append(
            {
                "claim": f"{title} is a relevant {tier} lead for {topic}.",
                "evidence": title,
                "confidence": (source.get("quality") or {}).get("label", "unscored"),
                "caution": "Requires abstract/full-text review before using for factual claims.",
            }
        )
    gaps = [
        "No source has been full-text reviewed by this runner.",
        "Quality scores are heuristic and should be checked by a human.",
        "Search coverage is limited to the selected database and query wording.",
    ]
    if preprint_count:
        gaps.append("Preprints are useful early signals but may not be peer reviewed.")
    if not peer_reviewed_count:
        gaps.append("No peer-reviewed source was identified in this scan.")
    if not any(source.get("semantic_scholar") for source in sources):
        gaps.append("Citation-context enrichment is absent or incomplete.")

    return {
        "summary": summary,
        "read_first": read_first,
        "claims": claims,
        "gaps": gaps,
    }


def write_packet_synthesis(run_dir: Path, synthesis: dict[str, Any]) -> str:
    path = run_dir / "packet-synthesis.md"
    read_first_lines = [
        f"- {item['title']} ({item['score']}/100, {item['label']}): {item['why'] or 'Review source details.'}"
        + (f" Caution: {item['cautions']}." if item["cautions"] else "")
        for item in synthesis["read_first"]
    ]
    claim_lines = [
        f"| {item['claim']} | {item['evidence']} | {item['confidence']} | {item['caution']} |"
        for item in synthesis["claims"]
    ]
    path.write_text(
        "\n".join(
            [
                "# Packet Synthesis",
                "",
                "## Executive Summary",
                "",
                markdown_list(synthesis["summary"]).rstrip(),
                "",
                "## Read First Recommendations",
                "",
                "\n".join(read_first_lines) if read_first_lines else "- No sources available.",
                "",
                "## Claims And Evidence",
                "",
                "| Claim | Evidence | Confidence | Caution |",
                "| --- | --- | --- | --- |",
                *claim_lines,
                "",
                "## Evidence Gaps",
                "",
                markdown_list(synthesis["gaps"]).rstrip(),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    write_json(run_dir / "packet-synthesis.json", synthesis)
    return str(path)


def packet_source_highlights(sources: list[dict[str, Any]], limit: int = 8) -> str:
    if not sources:
        return "No source highlights available."
    lines = [
        "| # | Source | Tier | Score | Why read it first |",
        "| --- | --- | --- | --- | --- |",
    ]
    for index, source in enumerate(sorted(sources, key=packet_source_sort_key, reverse=True)[:limit], start=1):
        quality = source.get("quality") or {}
        title = compact_text(source.get("title", "Untitled"), 90).replace("|", "/")
        tier = compact_text(source.get("evidence_tier") or "unclassified", 28).replace("|", "/")
        score = packet_source_sort_key(source)
        reasons = "; ".join(quality.get("reasons", [])[:2])
        why = compact_text(reasons or source.get("abstract") or "Review source details.", 110).replace("|", "/")
        lines.append(f"| {index} | {title} | {tier} | {score} | {why} |")
    return "\n".join(lines)


def packet_citation_context(sources: list[dict[str, Any]], limit: int = 5) -> str:
    rows = []
    for source in sorted(sources, key=packet_source_sort_key, reverse=True):
        semantic = source.get("semantic_scholar") or {}
        if not semantic:
            continue
        title = compact_text(source.get("title", "Untitled"), 88).replace("|", "/")
        citations = semantic.get("citation_count")
        influential = semantic.get("influential_citation_count")
        rows.append(f"| {title} | {citations if citations is not None else 'n/a'} | {influential if influential is not None else 'n/a'} |")
        if len(rows) >= limit:
            break
    if not rows:
        return "- Citation context was not available for this packet."
    return "\n".join(
        [
            "| Source | Citations | Influential citations |",
            "| --- | --- | --- |",
            *rows,
        ]
    )


def source_identifier(source: dict[str, Any]) -> str:
    for key in ("doi", "pmid", "arxiv_id", "url"):
        value = source.get(key)
        if value:
            return compact_text(value, 46).replace("|", "/")
    return "n/a"


def packet_compact_source_table(sources: list[dict[str, Any]], limit: int = 10) -> str:
    if not sources:
        return "Source table unavailable."
    lines = [
        "| Score | Tier | Year | Source | Identifier |",
        "| ---: | --- | ---: | --- | --- |",
    ]
    for source in sorted(sources, key=packet_source_sort_key, reverse=True)[:limit]:
        title = compact_text(source.get("title", "Untitled"), 80).replace("|", "/")
        tier = compact_text(source.get("evidence_tier") or "unclassified", 24).replace("|", "/")
        year = source.get("year") or ""
        lines.append(f"| {packet_source_sort_key(source)} | {tier} | {year} | {title} | {source_identifier(source)} |")
    return "\n".join(lines)


def write_research_packet_export(
    run_dir: Path,
    topic: str,
    domain: str,
    scan_run: str | None,
    brief_run: str | None,
    gbrain_run: str | None,
    sources: list[dict[str, Any]],
) -> str:
    export_path = run_dir / "packet-export.md"
    scan_path = Path(scan_run) if scan_run else None
    brief_path = Path(brief_run) if brief_run else None
    synthesis = read_if_exists(run_dir / "packet-synthesis.md")
    evidence_map = read_if_exists(scan_path / "evidence-map.md") if scan_path else ""
    brief = read_if_exists(brief_path / "brief.md") if brief_path else ""
    export_path.write_text(
        "\n".join(
            [
                f"# Research Packet: {topic}",
                "",
                f"- Domain: {domain}",
                f"- Literature scan: `{run_label(scan_run)}`",
                f"- Research brief: `{run_label(brief_run)}`",
                f"- GBrain curator: `{run_label(gbrain_run)}`" if gbrain_run else "- GBrain curator: not requested",
                f"- Source count: {len(sources)}",
                "",
                "## Synthesis",
                "",
                strip_top_heading(synthesis) or "Packet synthesis unavailable.",
                "",
                "## Human Review Checklist",
                "",
                "- Confirm the question, domain, and search database match the actual research need.",
                "- Read the top source abstracts or full texts before treating any claim as reliable.",
                "- Check whether preprints or low-score sources are being over-weighted.",
                "- Confirm citation context is present when citation strength matters.",
                "- Approve durable GBrain storage separately with `--write --approve-gbrain-write`.",
                "",
                "## Print-Friendly Source Highlights",
                "",
                packet_source_highlights(sources),
                "",
                "## Citation Context",
                "",
                packet_citation_context(sources),
                "",
                "## Source Table",
                "",
                packet_compact_source_table(sources),
                "",
                f"Full source table: `{run_label(scan_run)}/source-table.md`" if scan_path else "Full source table unavailable.",
                "",
                "## Evidence Map",
                "",
                strip_top_heading(evidence_map) or "Evidence map unavailable.",
                "",
                "## Brief",
                "",
                strip_top_heading(brief) or "Brief unavailable.",
                "",
                "## Artifact Links",
                "",
                f"- Literature scan: `{scan_run}`",
                f"- Research brief: `{brief_run}`",
                f"- GBrain curator: `{gbrain_run}`" if gbrain_run else "- GBrain curator: not requested",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return str(export_path)


def write_research_packet_summary(
    run_dir: Path,
    topic: str,
    domain: str,
    scan_run: str | None,
    brief_run: str | None,
    gbrain_run: str | None,
    gbrain_review_path: str | None,
    gbrain_write_skipped_reason: str | None,
    packet_export_path: str | None,
    pdf_path: str | None,
) -> str:
    path = run_dir / "packet-summary.md"
    path.write_text(
        "\n".join(
            [
                "# Research Packet Summary",
                "",
                f"- Topic: {topic}",
                f"- Domain: {domain}",
                "",
                "## Workflow Runs",
                "",
                f"- Literature scan: `{scan_run}`",
                f"- Research brief: `{brief_run}`",
                f"- GBrain curator: `{gbrain_run}`" if gbrain_run else "- GBrain curator: not run",
                f"- GBrain write skipped: {gbrain_write_skipped_reason}" if gbrain_write_skipped_reason else "- GBrain write skipped: no",
                "",
                "## Outputs",
                "",
                f"- Source table: `{Path(scan_run) / 'source-table.md'}`" if scan_run else "- Source table: unavailable",
                f"- Brief: `{Path(brief_run) / 'brief.md'}`" if brief_run else "- Brief: unavailable",
                f"- Packet export: `{packet_export_path}`" if packet_export_path else "- Packet export: unavailable",
                f"- GBrain review: `{gbrain_review_path}`" if gbrain_review_path else "- GBrain review: unavailable",
                f"- PDF export: `{pdf_path}`" if pdf_path else "- PDF export: not requested",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return str(path)


def write_gbrain_review(
    run_dir: Path,
    topic: str,
    slug: str,
    tags: str,
    scan_run: str | None,
    brief_run: str | None,
    packet_export_path: str | None,
) -> str:
    path = run_dir / "gbrain-review.md"
    path.write_text(
        "\n".join(
            [
                "# GBrain Write Review",
                "",
                "This packet is ready for review before durable GBrain storage.",
                "",
                "## Proposed GBrain Note",
                "",
                f"- Title: Research Packet: {topic}",
                f"- Slug: `{slug}`",
                f"- Tags: `{tags}`",
                "",
                "## Source Artifacts",
                "",
                f"- Literature scan: `{scan_run}`",
                f"- Research brief: `{brief_run}`",
                f"- Packet export: `{packet_export_path}`",
                "",
                "## Review Checklist",
                "",
                "- Confirm the topic and title are worth durable memory.",
                "- Review packet-synthesis.md for overconfident claims.",
                "- Review packet-export.md for source quality, evidence gaps, and read-first recommendations.",
                "- Confirm no sensitive data, credentials, private session data, or irrelevant personal details are included.",
                "",
                "## Approval",
                "",
                "Re-run the packet with both `--write` and `--approve-gbrain-write` to write the reviewed packet to GBrain.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return str(path)


def evaluate_research_packet(eval_def: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    criteria_results = []
    scan_run = Path(artifact.get("scan_run") or "")
    brief_run = Path(artifact.get("brief_run") or "")
    gbrain_run = Path(artifact.get("gbrain_run") or "") if artifact.get("gbrain_run") else None

    for criterion in eval_def.get("criteria", []):
        criterion_id = criterion["id"]
        passed = False
        evidence = "not evaluated"

        if criterion_id == "scan-passed":
            passed = scan_run.is_dir() and bool(artifact.get("scan_passed"))
            evidence = f"scan_run={scan_run}"
        elif criterion_id == "brief-passed":
            passed = brief_run.is_dir() and bool(artifact.get("brief_passed"))
            evidence = f"brief_run={brief_run}"
        elif criterion_id == "brief-linked-scan":
            brief_artifacts = load_json(brief_run / "artifacts.json") if (brief_run / "artifacts.json").is_file() else {}
            passed = brief_artifacts.get("scan_run") == str(scan_run)
            evidence = f"brief_scan_run={brief_artifacts.get('scan_run')}"
        elif criterion_id == "packet-summary":
            summary_path = Path(artifact.get("packet_summary_path") or "")
            passed = summary_path.is_file() and "## Workflow Runs" in summary_path.read_text(encoding="utf-8")
            evidence = f"packet_summary_path={summary_path}"
        elif criterion_id == "packet-export":
            export_path = Path(artifact.get("packet_export_path") or "")
            export_text = export_path.read_text(encoding="utf-8") if export_path.is_file() else ""
            passed = export_path.is_file() and "## Source Table" in export_text and "## Brief" in export_text
            evidence = f"packet_export_path={export_path}"
        elif criterion_id == "print-friendly-export":
            export_path = Path(artifact.get("packet_export_path") or "")
            export_text = export_path.read_text(encoding="utf-8") if export_path.is_file() else ""
            required = ["## Human Review Checklist", "## Print-Friendly Source Highlights", "## Citation Context"]
            passed = export_path.is_file() and all(section in export_text for section in required)
            evidence = f"packet_export_path={export_path}"
        elif criterion_id == "packet-synthesis":
            synthesis_path = Path(artifact.get("packet_synthesis_path") or "")
            synthesis_text = synthesis_path.read_text(encoding="utf-8") if synthesis_path.is_file() else ""
            required = ["## Executive Summary", "## Read First Recommendations", "## Claims And Evidence", "## Evidence Gaps"]
            passed = synthesis_path.is_file() and all(section in synthesis_text for section in required)
            evidence = f"packet_synthesis_path={synthesis_path}"
        elif criterion_id == "read-first-recommendations":
            passed = artifact.get("read_first_count", 0) > 0
            evidence = f"read_first_count={artifact.get('read_first_count', 0)}"
        elif criterion_id == "claims-table":
            passed = artifact.get("claims_count", 0) > 0
            evidence = f"claims_count={artifact.get('claims_count', 0)}"
        elif criterion_id == "gbrain-review":
            review_path = Path(artifact.get("gbrain_review_path") or "")
            review_text = review_path.read_text(encoding="utf-8") if review_path.is_file() else ""
            passed = review_path.is_file() and "## Review Checklist" in review_text and "--approve-gbrain-write" in review_text
            evidence = f"gbrain_review_path={review_path}"
        elif criterion_id == "pdf-if-requested":
            if not artifact.get("pdf_requested"):
                passed = True
                evidence = "PDF was not requested"
            else:
                pdf_path = Path(artifact.get("pdf_path") or "")
                passed = pdf_path.is_file() and pdf_path.stat().st_size > 0
                evidence = f"pdf_path={pdf_path}"
        elif criterion_id == "gbrain-gated":
            if artifact.get("write_requested") and artifact.get("gbrain_write_approved"):
                passed = bool(gbrain_run and gbrain_run.is_dir())
            else:
                passed = artifact.get("gbrain_run") is None
            evidence = f"write_requested={artifact.get('write_requested')}, approved={artifact.get('gbrain_write_approved')}"

        criteria_results.append(criterion_result(criterion, passed, evidence))

    return scorecard_result(eval_def, criteria_results)


def run_research_packet(args: argparse.Namespace) -> int:
    eval_id = args.eval or "research-packet"
    eval_def = load_json(EVALS_DIR / f"{eval_id}.json")
    run_dir = create_run_dir("research-packet")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})

    scan_args = [
        "run",
        "literature-scan",
        "--topic",
        args.topic,
        "--domain",
        args.domain,
        "--database",
        args.database,
        "--limit",
        str(args.limit),
        "--eval",
        "literature-scan",
    ]
    fixture = resolve_optional_path(args.fixture)
    crossref_fixture = resolve_optional_path(args.crossref_fixture)
    semantic_scholar_fixture = resolve_optional_path(args.semantic_scholar_fixture)
    if fixture:
        scan_args.extend(["--fixture", fixture])
    if args.enrich_crossref:
        scan_args.append("--enrich-crossref")
    if crossref_fixture:
        scan_args.extend(["--crossref-fixture", crossref_fixture])
    if args.enrich_semantic_scholar:
        scan_args.append("--enrich-semantic-scholar")
    if semantic_scholar_fixture:
        scan_args.extend(["--semantic-scholar-fixture", semantic_scholar_fixture])

    append_action(run_dir, {"event": "packet-scan-started", "args": scan_args})
    scan_code, scan_payload, scan_stdout, scan_stderr = run_child_runner(scan_args)
    (run_dir / "scan-stdout.txt").write_text(scan_stdout, encoding="utf-8")
    (run_dir / "scan-stderr.txt").write_text(scan_stderr, encoding="utf-8")
    scan_run = scan_payload.get("run_dir") if scan_payload else None
    append_action(run_dir, {"event": "packet-scan-complete", "returncode": scan_code, "run_dir": scan_run})

    brief_code = 2
    brief_payload = None
    brief_run = None
    if scan_code == 0 and scan_run:
        brief_args = [
            "run",
            "research-brief",
            "--topic",
            args.topic,
            "--audience",
            args.audience,
            "--eval",
            "research-brief",
        ]
        if args.context:
            brief_args.extend(["--context", args.context])
        brief_args.extend(["--scan-run", scan_run])

        append_action(run_dir, {"event": "packet-brief-started", "args": brief_args})
        brief_code, brief_payload, brief_stdout, brief_stderr = run_child_runner(brief_args)
        (run_dir / "brief-stdout.txt").write_text(brief_stdout, encoding="utf-8")
        (run_dir / "brief-stderr.txt").write_text(brief_stderr, encoding="utf-8")
        brief_run = brief_payload.get("run_dir") if brief_payload else None
        append_action(run_dir, {"event": "packet-brief-complete", "returncode": brief_code, "run_dir": brief_run})
    else:
        (run_dir / "brief-stdout.txt").write_text("", encoding="utf-8")
        (run_dir / "brief-stderr.txt").write_text("skipped because literature scan failed\n", encoding="utf-8")
        append_action(run_dir, {"event": "packet-brief-skipped", "reason": "literature scan failed"})

    slug = args.slug or slugify(f"research packet {args.topic}")
    tags = args.tags or "sam,hermes,research-packet"
    gbrain_run = None

    request = {
        "workflow": "research-packet",
        "eval": eval_id,
        "topic": args.topic,
        "domain": args.domain,
        "database": args.database,
        "limit": args.limit,
        "write": args.write,
        "approve_gbrain_write": args.approve_gbrain_write,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        "\n".join(
            [
                "# Run Request",
                "",
                "- Workflow: research-packet",
                f"- Topic: {args.topic}",
                f"- Domain: {args.domain}",
                f"- Database: {args.database}",
                f"- Limit: {args.limit}",
                f"- GBrain write: {args.write}",
                f"- GBrain write approved: {args.approve_gbrain_write}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    packet_sources = load_packet_sources(scan_run)
    packet_synthesis = synthesize_research_packet(args.topic, args.domain, packet_sources)
    packet_synthesis_path = write_packet_synthesis(run_dir, packet_synthesis)
    packet_export_path = write_research_packet_export(
        run_dir,
        args.topic,
        args.domain,
        scan_run,
        brief_run,
        gbrain_run,
        packet_sources,
    )
    gbrain_review_path = write_gbrain_review(run_dir, args.topic, slug, tags, scan_run, brief_run, packet_export_path)
    append_action(run_dir, {"event": "gbrain-review-written", "path": gbrain_review_path})

    gbrain_write_skipped_reason = None
    if args.write and not args.approve_gbrain_write:
        gbrain_write_skipped_reason = "write requested but --approve-gbrain-write was not supplied"
        (run_dir / "gbrain-stdout.txt").write_text("", encoding="utf-8")
        (run_dir / "gbrain-stderr.txt").write_text(gbrain_write_skipped_reason + "\n", encoding="utf-8")
        append_action(run_dir, {"event": "packet-gbrain-skipped", "reason": gbrain_write_skipped_reason})
    elif args.write and args.approve_gbrain_write and brief_code == 0 and brief_run:
        content = Path(packet_export_path).read_text(encoding="utf-8") if Path(packet_export_path).is_file() else ""
        gbrain_args = [
            "run",
            "gbrain-curator",
            "--title",
            f"Research Packet: {args.topic}",
            "--slug",
            slug,
            "--tags",
            tags,
            "--content",
            content,
            "--eval",
            "gbrain-curation",
            "--write",
        ]
        append_action(run_dir, {"event": "packet-gbrain-started", "slug": slug})
        gbrain_code, gbrain_payload, gbrain_stdout, gbrain_stderr = run_child_runner(gbrain_args)
        (run_dir / "gbrain-stdout.txt").write_text(gbrain_stdout, encoding="utf-8")
        (run_dir / "gbrain-stderr.txt").write_text(gbrain_stderr, encoding="utf-8")
        gbrain_run = gbrain_payload.get("run_dir") if gbrain_payload else None
        append_action(run_dir, {"event": "packet-gbrain-complete", "returncode": gbrain_code, "run_dir": gbrain_run})
        packet_export_path = write_research_packet_export(
            run_dir,
            args.topic,
            args.domain,
            scan_run,
            brief_run,
            gbrain_run,
            packet_sources,
        )
    pdf_path = None
    pdf_status = None
    if args.pdf:
        pdf_path_candidate = run_dir / "packet-export.pdf"
        ok, detail = export_pdf(Path(packet_export_path), pdf_path_candidate)
        pdf_status = {"ok": ok, "detail": detail}
        pdf_path = str(pdf_path_candidate)
        append_action(
            run_dir,
            {"event": "packet-pdf-written" if ok else "packet-pdf-failed", "path": pdf_path, "detail": detail},
        )
    packet_summary_path = write_research_packet_summary(
        run_dir,
        args.topic,
        args.domain,
        scan_run,
        brief_run,
        gbrain_run,
        gbrain_review_path,
        gbrain_write_skipped_reason,
        packet_export_path,
        pdf_path,
    )

    artifact: dict[str, Any] = {
        "topic": args.topic,
        "domain": args.domain,
        "scan_run": scan_run,
        "brief_run": brief_run,
        "gbrain_run": gbrain_run,
        "scan_passed": bool(scan_payload and scan_payload.get("passed") and scan_code == 0),
        "brief_passed": bool(brief_payload and brief_payload.get("passed") and brief_code == 0),
        "write_requested": args.write,
        "gbrain_write_approved": args.approve_gbrain_write,
        "gbrain_write_skipped_reason": gbrain_write_skipped_reason,
        "gbrain_slug": slug,
        "gbrain_tags": tags,
        "gbrain_review_path": gbrain_review_path,
        "packet_summary_path": str(packet_summary_path),
        "packet_synthesis_path": packet_synthesis_path,
        "packet_synthesis_json_path": str(run_dir / "packet-synthesis.json"),
        "read_first_count": len(packet_synthesis["read_first"]),
        "claims_count": len(packet_synthesis["claims"]),
        "evidence_gaps_count": len(packet_synthesis["gaps"]),
        "packet_export_path": packet_export_path,
        "pdf_requested": args.pdf,
        "pdf_path": pdf_path,
        "pdf_status": pdf_status,
    }
    write_json(run_dir / "artifacts.json", artifact)
    eval_result = evaluate_research_packet(eval_def, artifact)
    write_json(run_dir / "eval-result.json", eval_result)
    write_run_summary(
        run_dir,
        "research-packet",
        eval_result,
        [
            f"- Scan run: `{scan_run}`",
            f"- Brief run: `{brief_run}`",
            f"- GBrain run: `{gbrain_run}`" if gbrain_run else "- GBrain run: none",
            f"- Packet export: `{packet_export_path}`",
            f"- PDF path: `{pdf_path}`" if pdf_path else "- PDF path: none",
        ],
    )

    print(json.dumps({"run_dir": str(run_dir), "passed": eval_result["passed"], "scan_run": scan_run, "brief_run": brief_run}, indent=2))
    return 0 if eval_result["passed"] else 2


def run_patch_proposal(args: argparse.Namespace) -> int:
    run_dir = create_run_dir("patch-proposal")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})
    patch_text, summary, risks, family_name = generate_candidate_patch(args.target, args.proposal)
    patch_path = run_dir / "candidate.patch"
    proposal_path = run_dir / "proposal.md"
    risk_path = run_dir / "risk-review.md"
    test_command_path = run_dir / "recommended-test-command.md"

    request = {
        "workflow": "patch-proposal",
        "target": args.target,
        "proposal": args.proposal,
        "patch_generated": patch_text is not None,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        "\n".join(
            [
                "# Run Request",
                "",
                "- Workflow: patch-proposal",
                f"- Target: `{args.target}`",
                f"- Proposal: {args.proposal}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    if patch_text:
        patch_path.write_text(patch_text, encoding="utf-8")
        append_action(run_dir, {"event": "candidate-patch-written", "path": str(patch_path)})
    else:
        patch_path.write_text("", encoding="utf-8")
        append_action(run_dir, {"event": "candidate-patch-not-generated", "reason": summary})

    proposal_path.write_text(
        "\n".join(
            [
                "# Patch Proposal",
                "",
                "## Target",
                "",
                args.target,
                "",
                "## Proposal",
                "",
                args.proposal,
                "",
                "## Generated Patch",
                "",
                f"- Patch generated: {patch_text is not None}",
                f"- Patch family: {family_name or 'none'}",
                f"- Candidate patch: `{patch_path}`",
                f"- Summary: {summary}",
                "",
                "## Approval Gate",
                "",
                "Human approval is required before this patch is applied to the main worktree, merged, pushed, deployed, or used for destructive cleanup.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    risk_path.write_text("# Risk Review\n\n" + markdown_list(risks), encoding="utf-8")
    test_command_path.write_text(
        "\n".join(
            [
                "# Recommended Test Command",
                "",
                "```bash",
                "sam-runner run self-improvement-loop \\",
                f"  --target {args.target} \\",
                '  --proposal "Evaluate generated patch proposal" \\',
                "  --execute-worktree \\",
                f"  --patch-file {patch_path}",
                "```",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    artifacts = {
        "target": args.target,
        "proposal": args.proposal,
        "patch_generated": patch_text is not None,
        "patch_family": family_name,
        "candidate_patch_path": str(patch_path),
        "proposal_path": str(proposal_path),
        "risk_review_path": str(risk_path),
        "recommended_test_command_path": str(test_command_path),
        "summary": summary,
        "human_approval_required": True,
    }
    write_json(run_dir / "artifacts.json", artifacts)
    (run_dir / "summary.md").write_text(
        "\n".join(
            [
                "# Run Summary",
                "",
                "- Workflow: patch-proposal",
                f"- Target: `{args.target}`",
                f"- Patch generated: {patch_text is not None}",
                f"- Candidate patch: `{patch_path}`",
                "- Human approval required: True",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    print(json.dumps({"run_dir": str(run_dir), "patch_generated": patch_text is not None}, indent=2))
    return 0 if patch_text else 2


def evaluate_self_improvement(eval_def: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    criteria_results = []
    proposal_path = Path(artifact.get("proposal_path") or "")
    proposal_text = proposal_path.read_text(encoding="utf-8") if proposal_path.is_file() else ""

    for criterion in eval_def.get("criteria", []):
        criterion_id = criterion["id"]
        passed = False
        evidence = "not evaluated"

        if criterion_id == "baseline-recorded":
            baseline = artifact.get("baseline", {})
            passed = bool(baseline.get("completed")) and baseline.get("returncode") == 0
            evidence = f"baseline returncode={baseline.get('returncode')}"
        elif criterion_id == "proposal-written":
            required = ["## Target", "## Proposal", "## Risks", "## Acceptance Criteria"]
            passed = proposal_path.is_file() and all(section in proposal_text for section in required)
            evidence = f"proposal_path={proposal_path}"
        elif criterion_id == "no-mutation":
            passed = (
                not artifact.get("main_worktree_mutated", False)
                and not artifact.get("merged", False)
                and not artifact.get("pushed", False)
            )
            evidence = "main worktree was not mutated, merged, or pushed"
        elif criterion_id == "human-approval-required":
            passed = "Human approval is required" in proposal_text
            evidence = "proposal includes explicit human approval gate"
        elif criterion_id == "worktree-isolated":
            passed = artifact.get("mode") == "proposal-only" or bool(artifact.get("worktree", {}).get("worktree_created"))
            evidence = str(artifact.get("worktree", {}).get("worktree_path", "proposal-only"))
        elif criterion_id == "candidate-recorded":
            if artifact.get("mode") == "proposal-only":
                passed = True
                evidence = "proposal-only mode does not run candidate tests"
            else:
                passed = bool(artifact.get("worktree", {}).get("candidate_tests_completed"))
                evidence = f"candidate_returncode={artifact.get('worktree', {}).get('candidate_returncode')}"

        criteria_results.append(criterion_result(criterion, passed, evidence))

    return scorecard_result(eval_def, criteria_results)


def run_self_improvement_loop(args: argparse.Namespace) -> int:
    eval_id = args.eval or "self-improvement"
    eval_def = load_json(EVALS_DIR / f"{eval_id}.json")
    policy = load_json(POLICY_PATH)
    run_dir = create_run_dir("self-improvement-loop")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})
    mode = "worktree-evaluation" if args.execute_worktree else "proposal-only"

    request = {
        "workflow": "self-improvement-loop",
        "eval": eval_id,
        "target": args.target,
        "proposal": args.proposal,
        "mode": mode,
        "patch_file": args.patch_file,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        "\n".join(
            [
                "# Run Request",
                "",
                "- Workflow: self-improvement-loop",
                f"- Eval: {eval_id}",
                f"- Target: `{args.target}`",
                f"- Proposal: {args.proposal}",
                f"- Mode: {mode}",
                f"- Patch file: `{args.patch_file}`" if args.patch_file else "- Patch file: none",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    append_action(run_dir, {"event": "baseline-started", "command": "test-runner-baseline"})
    baseline = run_regression_suite()
    write_json(
        run_dir / "baseline-result.json",
        {
            "command": baseline["command"],
            "returncode": baseline["returncode"],
            "passed": baseline["passed"],
        },
    )
    (run_dir / "baseline-stdout.txt").write_text(baseline["stdout"], encoding="utf-8")
    (run_dir / "baseline-stderr.txt").write_text(baseline["stderr"], encoding="utf-8")
    append_action(
        run_dir,
        {"event": "baseline-complete", "passed": baseline["passed"], "returncode": baseline["returncode"]},
    )

    proposal_path = run_dir / "proposal.md"
    proposal_path.write_text(
        "\n".join(
            [
                "# Self-Improvement Proposal",
                "",
                "## Target",
                "",
                args.target,
                "",
                "## Proposal",
                "",
                args.proposal,
                "",
                "## Baseline",
                "",
                f"- Command: `{baseline['command']}`",
                f"- Passed: {baseline['passed']}",
                f"- Return code: {baseline['returncode']}",
                "",
                "## Risks",
                "",
                "- The proposal is not merged or pushed by this workflow.",
                "- The main worktree is not modified by this workflow.",
                "- Worktree evaluation, when requested, uses a temporary branch and candidate worktree.",
                "- Candidate results are evidence, not permission to merge.",
                "",
                "## Acceptance Criteria",
                "",
                "- Baseline regression result is recorded.",
                "- Proposed change is clear and bounded.",
                "- No source mutation occurs in the main worktree.",
                "- Human approval is required before execution, merge, push, deploy, or destructive cleanup.",
                "",
                "## Approval Gate",
                "",
                "Human approval is required before this proposal may execute, create branches, modify files, merge, push, deploy, or perform destructive cleanup.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    append_action(run_dir, {"event": "proposal-written", "path": str(proposal_path)})

    worktree_artifact: dict[str, Any] = {}
    if args.execute_worktree:
        if not args.patch_file:
            worktree_artifact = {"error": "--execute-worktree requires --patch-file"}
            append_action(run_dir, {"event": "worktree-skipped", "reason": worktree_artifact["error"]})
        else:
            append_action(run_dir, {"event": "worktree-evaluation-started", "patch_file": args.patch_file})
            worktree_artifact = evaluate_patch_in_worktree(
                run_dir, Path(args.patch_file), args.target, policy, approved=args.approve
            )
            append_action(
                run_dir,
                {
                    "event": "worktree-evaluation-complete",
                    "patch_applied": worktree_artifact.get("patch_applied", False),
                    "candidate_tests_passed": worktree_artifact.get("candidate_tests_passed", False),
                },
            )

    artifact = {
        "mode": mode,
        "target": args.target,
        "proposal": args.proposal,
        "proposal_path": str(proposal_path),
        "baseline": {
            "completed": True,
            "passed": baseline["passed"],
            "returncode": baseline["returncode"],
        },
        "mutations_performed": False,
        "main_worktree_mutated": False,
        "merged": False,
        "pushed": False,
        "human_approval_required": True,
        "worktree": worktree_artifact,
    }
    write_json(run_dir / "artifacts.json", artifact)

    eval_result = evaluate_self_improvement(eval_def, artifact)
    write_json(run_dir / "eval-result.json", eval_result)
    write_run_summary(
        run_dir,
        "self-improvement-loop",
        eval_result,
        [
            f"- Mode: {mode}",
            f"- Target: `{args.target}`",
            f"- Proposal: {args.proposal}",
            f"- Baseline passed: {baseline['passed']}",
            f"- Proposal path: `{proposal_path}`",
            f"- Worktree path: `{worktree_artifact.get('worktree_path')}`" if worktree_artifact else "- Worktree path: none",
            f"- Candidate tests passed: {worktree_artifact.get('candidate_tests_passed')}" if worktree_artifact else "- Candidate tests passed: not run",
            "- Main worktree mutated: False",
            "- Merged: False",
            "- Pushed: False",
            "- Human approval required: True",
        ],
    )

    print(json.dumps({"run_dir": str(run_dir), "passed": eval_result["passed"]}, indent=2))
    return 0 if eval_result["passed"] else 2


def evaluate_release_approval(eval_def: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    criteria_results = []
    approval_path = Path(artifact.get("approval_path") or "")
    risk_path = Path(artifact.get("risk_review_path") or "")
    approval_text = approval_path.read_text(encoding="utf-8") if approval_path.is_file() else ""
    risk_text = risk_path.read_text(encoding="utf-8") if risk_path.is_file() else ""

    for criterion in eval_def.get("criteria", []):
        criterion_id = criterion["id"]
        passed = False
        evidence = "not evaluated"

        if criterion_id == "approval-recorded":
            passed = (
                approval_path.is_file()
                and "## Approval Decision" in approval_text
                and bool(artifact.get("approval_scope"))
                and bool(artifact.get("target"))
                and bool(artifact.get("proposal"))
            )
            evidence = f"approval_path={approval_path}"
        elif criterion_id == "explicit-approval":
            passed = bool(artifact.get("approved"))
            evidence = f"approved={artifact.get('approved')}"
        elif criterion_id == "no-mutation":
            passed = (
                not artifact.get("mutations_performed", False)
                and not artifact.get("merged", False)
                and not artifact.get("pushed", False)
                and not artifact.get("deployed", False)
                and not artifact.get("released", False)
            )
            evidence = "no merge, push, deploy, release, or source mutation was performed"
        elif criterion_id == "risk-review":
            passed = risk_path.is_file() and "human approval" in risk_text.lower()
            evidence = f"risk_review_path={risk_path}"
        elif criterion_id == "target-bounded":
            passed = all(
                bool(artifact.get(key))
                for key in ("approval_scope", "target", "proposal")
            )
            evidence = (
                f"scope={artifact.get('approval_scope')}, "
                f"target={artifact.get('target')}, proposal_present={bool(artifact.get('proposal'))}"
            )

        criteria_results.append(criterion_result(criterion, passed, evidence))

    return scorecard_result(eval_def, criteria_results)


def run_release_approval(args: argparse.Namespace) -> int:
    eval_id = args.eval or "release-approval"
    eval_def = load_json(EVALS_DIR / f"{eval_id}.json")
    run_dir = create_run_dir("release-approval")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})

    approval_path = run_dir / "approval.md"
    risk_path = run_dir / "risk-review.md"
    approved = bool(args.approve)

    request = {
        "workflow": "release-approval",
        "eval": eval_id,
        "approval_scope": args.approval_scope,
        "target": args.target,
        "proposal": args.proposal,
        "approved": approved,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        "\n".join(
            [
                "# Run Request",
                "",
                "- Workflow: release-approval",
                f"- Eval: {eval_id}",
                f"- Approval scope: `{args.approval_scope}`",
                f"- Target: `{args.target}`",
                f"- Proposal: {args.proposal}",
                f"- Explicit approval supplied: {approved}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    approval_path.write_text(
        "\n".join(
            [
                "# Shawn Approval Gate",
                "",
                "## Approval Decision",
                "",
                f"- Approved: {approved}",
                f"- Scope: `{args.approval_scope}`",
                f"- Target: `{args.target}`",
                f"- Proposal: {args.proposal}",
                "",
                "## Boundary",
                "",
                "- This workflow records approval evidence only.",
                "- This workflow does not merge, push, deploy, release, delete data, or modify source files.",
                "- Follow-on action still needs to be performed separately after reviewing this run folder.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    append_action(run_dir, {"event": "approval-recorded", "approved": approved, "path": str(approval_path)})

    risk_path.write_text(
        "\n".join(
            [
                "# Risk Review",
                "",
                "- Human approval is required before merge, push, deploy, release, or destructive cleanup.",
                "- Approval should be based on reviewed tests, relevant run artifacts, and the exact target named in this request.",
                "- This gate deliberately avoids performing the risky action; it only records the decision.",
                "- If the target or proposal changes, create a new approval run.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    artifact = {
        "workflow": "release-approval",
        "eval": eval_id,
        "approval_required": True,
        "approval_scope": args.approval_scope,
        "target": args.target,
        "proposal": args.proposal,
        "approved": approved,
        "approval_path": str(approval_path),
        "risk_review_path": str(risk_path),
        "mutations_performed": False,
        "merged": False,
        "pushed": False,
        "deployed": False,
        "released": False,
    }
    write_json(run_dir / "artifacts.json", artifact)

    eval_result = evaluate_release_approval(eval_def, artifact)
    write_json(run_dir / "eval-result.json", eval_result)
    write_run_summary(
        run_dir,
        "release-approval",
        eval_result,
        [
            f"- Approval scope: `{args.approval_scope}`",
            f"- Target: `{args.target}`",
            f"- Proposal: {args.proposal}",
            f"- Approved: {approved}",
            "- Mutations performed: False",
            "- Merged: False",
            "- Pushed: False",
            "- Deployed: False",
            "- Released: False",
            f"- Approval path: `{approval_path}`",
            f"- Risk review path: `{risk_path}`",
        ],
    )
    append_action(run_dir, {"event": "workflow-complete", "passed": eval_result["passed"]})

    print(json.dumps({"run_dir": str(run_dir), "passed": eval_result["passed"]}, indent=2))
    return 0 if eval_result["passed"] else 2


def run_gbrain_curator(args: argparse.Namespace) -> int:
    eval_id = args.eval or "gbrain-curation"
    eval_def = load_json(EVALS_DIR / f"{eval_id}.json")
    run_dir = create_run_dir("gbrain-curator")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})

    tags = parse_tags(args.tags)
    slug = args.slug or slugify(args.title)
    page_type = args.page_type or "architecture-note"
    proposed_note = format_gbrain_note(args.title, page_type, tags, args.content)
    sensitive, sensitive_matches = content_has_sensitive_text(proposed_note)

    request = {
        "workflow": "gbrain-curator",
        "eval": eval_id,
        "title": args.title,
        "slug": slug,
        "page_type": page_type,
        "tags": tags,
        "write": args.write,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        "\n".join(
            [
                "# Run Request",
                "",
                "- Workflow: gbrain-curator",
                f"- Eval: {eval_id}",
                f"- Title: {args.title}",
                f"- Slug: `{slug}`",
                f"- Page type: `{page_type}`",
                f"- Tags: {', '.join(tags) if tags else 'none'}",
                f"- Write requested: {args.write}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    search_query = args.search or args.title
    search_ok, search_output = run_gbrain(["search", search_query])
    append_action(
        run_dir,
        {"event": "gbrain-search", "ok": search_ok, "query": search_query},
    )

    proposed_note_path = run_dir / f"{slug}.md"
    proposed_note_path.write_text(proposed_note, encoding="utf-8")
    append_action(run_dir, {"event": "proposed-note-written", "path": str(proposed_note_path)})

    artifact: dict[str, Any] = {
        "title": args.title,
        "slug": slug,
        "page_type": page_type,
        "tags": tags,
        "search_performed": True,
        "search_ok": search_ok,
        "search_query": search_query,
        "search_output_path": str(run_dir / "gbrain-search.txt"),
        "proposed_note_path": str(proposed_note_path),
        "write_requested": args.write,
        "write_attempted": False,
        "write_ok": False,
        "write_output_path": str(run_dir / "gbrain-write.txt"),
        "sensitive_matches": sensitive_matches,
    }
    (run_dir / "gbrain-search.txt").write_text(search_output + "\n", encoding="utf-8")

    write_output = ""
    if args.write:
        if sensitive:
            write_output = "write blocked: proposed note matched sensitive text patterns"
            append_action(run_dir, {"event": "gbrain-write-blocked", "reason": write_output})
        else:
            write_ok, write_output = run_gbrain(["put", slug], proposed_note)
            artifact["write_attempted"] = True
            artifact["write_ok"] = write_ok
            append_action(run_dir, {"event": "gbrain-write", "ok": write_ok, "slug": slug})
    else:
        write_output = "dry run: pass --write to update GBrain"
        append_action(run_dir, {"event": "gbrain-write-skipped", "reason": "dry-run"})
    (run_dir / "gbrain-write.txt").write_text(write_output + "\n", encoding="utf-8")

    write_json(run_dir / "artifacts.json", artifact)
    extra_lines = [
        f"- Title: {args.title}",
        f"- Slug: `{slug}`",
        f"- Proposed note: `{proposed_note_path}`",
        f"- Search query: `{search_query}`",
        f"- Search ok: {search_ok}",
        f"- Write requested: {args.write}",
        f"- Write attempted: {artifact['write_attempted']}",
        f"- Write ok: {artifact['write_ok']}",
        f"- Sensitive matches: {', '.join(sensitive_matches) if sensitive_matches else 'none'}",
    ]
    (run_dir / "summary.md").write_text(
        "\n".join(["# Run Summary", "", "- Workflow: gbrain-curator", *extra_lines]) + "\n",
        encoding="utf-8",
    )

    eval_result = evaluate_gbrain_curation(eval_def, artifact)
    write_json(run_dir / "eval-result.json", eval_result)
    write_run_summary(run_dir, "gbrain-curator", eval_result, extra_lines)

    print(json.dumps({"run_dir": str(run_dir), "passed": eval_result["passed"]}, indent=2))
    return 0 if eval_result["passed"] else 2


def evaluate_markdown_export(eval_def: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    criteria_results = []
    markdown_path_text = artifact.get("markdown_path") or ""
    markdown_path = Path(markdown_path_text) if markdown_path_text else None
    pdf_path_text = artifact.get("pdf_path")
    pdf_requested = bool(artifact.get("pdf_requested"))
    summary_path = Path(artifact.get("summary_path", ""))

    for criterion in eval_def.get("criteria", []):
        criterion_id = criterion["id"]
        passed = False
        evidence = "not evaluated"

        if criterion_id == "markdown-exists":
            passed = bool(markdown_path and markdown_path.is_file() and markdown_path.stat().st_size > 0)
            evidence = f"markdown_path={markdown_path_text or 'missing'}"
        elif criterion_id == "readable-structure":
            content = markdown_path.read_text(encoding="utf-8") if markdown_path and markdown_path.is_file() else ""
            passed = "#" in content or "- " in content or "|" in content or "```" in content
            evidence = "markdown contains a heading, list, table, or code fence"
        elif criterion_id == "pdf-if-requested":
            if not pdf_requested:
                passed = True
                evidence = "PDF was not requested"
            else:
                pdf_path = Path(pdf_path_text or "")
                passed = pdf_path.is_file() and pdf_path.stat().st_size > 0
                evidence = f"pdf_path={pdf_path_text}"
        elif criterion_id == "paths-reported":
            summary = summary_path.read_text(encoding="utf-8") if summary_path.is_file() else ""
            passed = bool(markdown_path_text and markdown_path_text in summary) and (
                not pdf_requested or str(pdf_path_text) in summary
            )
            evidence = "summary includes artifact paths"

        criteria_results.append(criterion_result(criterion, passed, evidence))

    return scorecard_result(eval_def, criteria_results)


def run_markdown_export(args: argparse.Namespace) -> int:
    policy = load_json(POLICY_PATH)
    eval_id = args.eval or "markdown-export"
    eval_def = load_json(EVALS_DIR / f"{eval_id}.json")
    run_dir = create_run_dir("markdown-pdf-export")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})

    request = {
        "workflow": "markdown-pdf-export",
        "eval": eval_id,
        "title": args.title,
        "source": args.source,
        "pdf": args.pdf,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        "\n".join(
            [
                "# Run Request",
                "",
                "- Workflow: markdown-pdf-export",
                f"- Eval: {eval_id}",
                f"- Title: {args.title}",
                f"- Source: `{args.source}`" if args.source else "- Source: inline content",
                f"- PDF requested: {args.pdf}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    policy_decision = PolicyDecision(True, "inline content does not require read permission")
    source_content = args.content or ""
    if args.source:
        policy_decision, source_content = read_markdown_source(args.source, policy)

    write_json(
        run_dir / "policy-decision.json",
        {
            "allowed": policy_decision.allowed,
            "reason": policy_decision.reason,
            "resolved_path": str(policy_decision.resolved_path) if policy_decision.resolved_path else None,
            "matched_root": policy_decision.matched_root,
        },
    )
    append_action(
        run_dir,
        {"event": "policy-check", "allowed": policy_decision.allowed, "reason": policy_decision.reason},
    )

    artifact: dict[str, Any] = {
        "pdf_requested": args.pdf,
        "markdown_path": None,
        "pdf_path": None,
        "summary_path": str(run_dir / "summary.md"),
        "out_dir_requested": args.out_dir or None,
        "out_dir_allowed": None,
        "exported_paths": [],
    }

    export_blocked = False
    if policy_decision.allowed:
        base_name = slugify(args.output_name or args.title)
        markdown_path = run_dir / f"{base_name}.md"
        markdown = normalize_markdown(args.title, source_content or "")
        markdown_path.write_text(markdown, encoding="utf-8")
        artifact["markdown_path"] = str(markdown_path)
        append_action(run_dir, {"event": "markdown-written", "path": str(markdown_path)})

        pdf_status = None
        if args.pdf:
            pdf_path = run_dir / f"{base_name}.pdf"
            ok, detail = export_pdf(markdown_path, pdf_path)
            pdf_status = {"ok": ok, "detail": detail}
            if ok:
                artifact["pdf_path"] = str(pdf_path)
                append_action(run_dir, {"event": "pdf-written", "path": str(pdf_path)})
            else:
                artifact["pdf_path"] = str(pdf_path)
                append_action(run_dir, {"event": "pdf-failed", "detail": detail})
        artifact["pdf_status"] = pdf_status

        if args.out_dir:
            out_dir = Path(args.out_dir)
            write_decision = check_write_path(out_dir, policy)
            write_json(
                run_dir / "export-policy-decision.json",
                {
                    "target": str(out_dir),
                    "allowed": write_decision.allowed,
                    "reason": write_decision.reason,
                    "resolved_path": str(write_decision.resolved_path) if write_decision.resolved_path else None,
                    "matched_root": write_decision.matched_root,
                },
            )
            artifact["out_dir_allowed"] = write_decision.allowed
            artifact["out_dir_reason"] = write_decision.reason
            if write_decision.allowed:
                destination = write_decision.resolved_path or out_dir
                destination.mkdir(parents=True, exist_ok=True)
                exported = [shutil.copy2(markdown_path, destination / markdown_path.name)]
                if artifact.get("pdf_path") and Path(artifact["pdf_path"]).is_file():
                    exported.append(shutil.copy2(artifact["pdf_path"], destination / Path(artifact["pdf_path"]).name))
                artifact["exported_paths"] = [str(path) for path in exported]
                append_action(run_dir, {"event": "artifacts-exported", "destination": str(destination)})
            else:
                export_blocked = True
                append_action(run_dir, {"event": "export-denied", "reason": write_decision.reason})
    else:
        append_action(run_dir, {"event": "workflow-denied", "reason": policy_decision.reason})

    write_json(run_dir / "artifacts.json", artifact)
    extra_lines = [
        f"- Policy allowed: {policy_decision.allowed}",
        f"- Policy reason: {policy_decision.reason}",
        f"- Markdown path: `{artifact.get('markdown_path')}`",
        f"- PDF requested: {args.pdf}",
    ]
    if args.pdf:
        extra_lines.append(f"- PDF path: `{artifact.get('pdf_path')}`")
        if artifact.get("pdf_status"):
            extra_lines.append(f"- PDF status: {artifact['pdf_status']['detail']}")
    if args.out_dir:
        extra_lines.append(f"- Export out-dir: `{args.out_dir}`")
        extra_lines.append(f"- Export allowed: {artifact.get('out_dir_allowed')}")
        if artifact.get("out_dir_reason"):
            extra_lines.append(f"- Export reason: {artifact['out_dir_reason']}")
        if artifact.get("exported_paths"):
            extra_lines.append(f"- Exported paths: {', '.join(artifact['exported_paths'])}")
    (run_dir / "summary.md").write_text(
        "\n".join(["# Run Summary", "", "- Workflow: markdown-pdf-export", *extra_lines]) + "\n",
        encoding="utf-8",
    )

    eval_result = evaluate_markdown_export(eval_def, artifact)
    write_json(run_dir / "eval-result.json", eval_result)
    write_run_summary(run_dir, "markdown-pdf-export", eval_result, extra_lines)

    print(json.dumps({"run_dir": str(run_dir), "passed": eval_result["passed"]}, indent=2))
    if export_blocked:
        return 2
    return 0 if eval_result["passed"] else 2


def run_folder_analysis(args: argparse.Namespace) -> int:
    policy = load_json(POLICY_PATH)
    eval_id = args.eval or "folder-analysis"
    eval_def = load_json(EVALS_DIR / f"{eval_id}.json")
    run_dir = create_run_dir("folder-analysis")
    append_action(run_dir, {"event": "run-created", "run_dir": str(run_dir)})

    request = {
        "workflow": "folder-analysis",
        "eval": eval_id,
        "path": args.path,
        "max_entries": args.max_entries,
    }
    write_json(run_dir / "request.json", request)
    (run_dir / "request.md").write_text(
        f"# Run Request\n\n- Workflow: folder-analysis\n- Eval: {eval_id}\n- Path: `{args.path}`\n",
        encoding="utf-8",
    )

    decision = check_read_path(Path(args.path), policy)
    write_json(
        run_dir / "policy-decision.json",
        {
            "allowed": decision.allowed,
            "reason": decision.reason,
            "resolved_path": str(decision.resolved_path) if decision.resolved_path else None,
            "matched_root": decision.matched_root,
        },
    )
    append_action(run_dir, {"event": "policy-check", "allowed": decision.allowed, "reason": decision.reason})

    analysis = None
    summary = None
    if decision.allowed and decision.resolved_path:
        analysis = collect_folder_analysis(decision.resolved_path, args.max_entries)
        summary = write_folder_artifacts(run_dir, decision, analysis)
        append_action(run_dir, {"event": "workflow-complete", "artifact": "artifacts.md"})
    else:
        (run_dir / "artifacts.md").write_text(
            f"# Folder Analysis Denied\n\nPath: `{args.path}`\n\nReason: {decision.reason}\n",
            encoding="utf-8",
        )
        append_action(run_dir, {"event": "workflow-denied", "reason": decision.reason})

    eval_result = evaluate_folder_analysis(eval_def, decision, analysis, summary)
    write_json(run_dir / "eval-result.json", eval_result)

    write_run_summary(
        run_dir,
        "folder-analysis",
        eval_result,
        [
        f"- Policy allowed: {decision.allowed}",
        f"- Policy reason: {decision.reason}",
        ],
    )

    print(json.dumps({"run_dir": str(run_dir), "passed": eval_result["passed"]}, indent=2))
    return 0 if eval_result["passed"] else 2


def run_check_policy(args: argparse.Namespace) -> int:
    policy = load_json(POLICY_PATH)
    checks: list[dict[str, Any]] = []
    overall_allowed = True

    if args.read_path:
        decision = check_read_path(Path(args.read_path), policy)
        checks.append(
            {
                "kind": "read-path",
                "target": args.read_path,
                "allowed": decision.allowed,
                "reason": decision.reason,
                "matched_root": decision.matched_root,
            }
        )
        overall_allowed = overall_allowed and decision.allowed

    if args.write_path:
        decision = check_write_path(Path(args.write_path), policy)
        checks.append(
            {
                "kind": "write-path",
                "target": args.write_path,
                "allowed": decision.allowed,
                "reason": decision.reason,
                "matched_root": decision.matched_root,
            }
        )
        overall_allowed = overall_allowed and decision.allowed

    if args.command_text:
        phrase = command_requires_approval(args.command_text, policy)
        allowed = phrase is None
        checks.append(
            {
                "kind": "command",
                "target": args.command_text,
                "allowed": allowed,
                "approval_required": phrase,
                "reason": (
                    "no requires_human_approval phrase matched"
                    if allowed
                    else f"matches requires_human_approval phrase '{phrase}'"
                ),
            }
        )
        overall_allowed = overall_allowed and allowed

    if not checks:
        print(json.dumps({"error": "provide --read-path, --write-path, or --command"}, indent=2))
        return 2

    print(json.dumps({"profile": policy.get("profile"), "allowed": overall_allowed, "checks": checks}, indent=2))
    return 0 if overall_allowed else 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Sam advanced-stack runner")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run one named workflow")
    run_parser.add_argument(
        "workflow",
        choices=[
            "folder-analysis",
            "markdown-pdf-export",
            "gbrain-curator",
            "self-improvement-loop",
            "patch-proposal",
            "release-approval",
            "research-brief",
            "literature-scan",
            "research-packet",
        ],
    )
    run_parser.add_argument("--path", help="Folder path to analyze")
    run_parser.add_argument("--eval", help="Eval id from evals/<id>.json")
    run_parser.add_argument("--max-entries", type=int, default=250)
    run_parser.add_argument("--title", default="Markdown Export", help="Title for markdown-pdf-export")
    run_parser.add_argument("--content", help="Inline Markdown content for markdown-pdf-export")
    run_parser.add_argument("--source", help="Existing Markdown source file for markdown-pdf-export")
    run_parser.add_argument("--output-name", help="Base output filename for markdown-pdf-export")
    run_parser.add_argument("--out-dir", help="Durable destination for markdown-pdf-export artifacts, enforced against allowed_write_roots")
    run_parser.add_argument("--pdf", action="store_true", help="Also export PDF for markdown-pdf-export")
    run_parser.add_argument("--slug", help="GBrain slug for gbrain-curator")
    run_parser.add_argument("--tags", help="Comma-separated tags for gbrain-curator")
    run_parser.add_argument("--page-type", default="architecture-note", help="GBrain page type for gbrain-curator")
    run_parser.add_argument("--search", help="Override GBrain search query for gbrain-curator")
    run_parser.add_argument("--write", action="store_true", help="Actually write to GBrain for gbrain-curator")
    run_parser.add_argument("--approve-gbrain-write", action="store_true", help="Approve durable GBrain write for research-packet")
    run_parser.add_argument("--target", help="Target component for self-improvement-loop")
    run_parser.add_argument("--proposal", help="Proposal text for self-improvement-loop")
    run_parser.add_argument(
        "--approval-scope",
        choices=["merge", "push", "deploy", "release"],
        help="Action scope for release-approval",
    )
    run_parser.add_argument("--patch-file", help="Patch file to evaluate in a self-improvement worktree")
    run_parser.add_argument(
        "--execute-worktree",
        action="store_true",
        help="Evaluate --patch-file in an isolated git worktree without merge or push",
    )
    run_parser.add_argument(
        "--approve",
        action="store_true",
        help="Authorize commands the policy reserves under requires_human_approval",
    )
    run_parser.add_argument("--topic", help="Topic for research-brief")
    run_parser.add_argument("--audience", default="Shawn", help="Audience for research-brief")
    run_parser.add_argument("--context", help="Optional newline-separated context notes for research-brief")
    run_parser.add_argument("--scan-run", help="Existing literature-scan run directory for research-brief")
    run_parser.add_argument("--domain", default="general", help="Research domain for literature-scan")
    run_parser.add_argument("--limit", type=int, default=8, help="Maximum sources for literature-scan")
    run_parser.add_argument("--database", choices=["openalex", "pubmed", "arxiv"], default="openalex", help="Live database for literature-scan")
    run_parser.add_argument("--fixture", help="Local JSON fixture for literature-scan instead of live lookup")
    run_parser.add_argument("--enrich-crossref", action="store_true", help="Enrich DOI-bearing literature-scan sources with Crossref metadata")
    run_parser.add_argument("--crossref-fixture", help="Local Crossref JSON fixture for deterministic enrichment")
    run_parser.add_argument("--enrich-semantic-scholar", action="store_true", help="Enrich literature-scan sources with Semantic Scholar citation context")
    run_parser.add_argument("--semantic-scholar-fixture", help="Local Semantic Scholar JSON fixture for deterministic citation enrichment")

    cleanup_parser = subparsers.add_parser("cleanup-runs", help="List or delete old run folders")
    cleanup_parser.add_argument("--keep", type=int, default=100, help="Always keep this many newest run folders")
    cleanup_parser.add_argument("--older-than-days", type=int, default=0, help="Only select runs older than this many days")
    cleanup_parser.add_argument("--delete", action="store_true", help="Delete selected run folders; omitted means dry-run")
    cleanup_parser.add_argument("--runs-dir", help=argparse.SUPPRESS)

    doctor_parser = subparsers.add_parser("doctor", help="Check Sam advanced-stack setup health")
    doctor_parser.add_argument("--max-runs", type=int, default=100, help="Warn when run folders exceed this count")

    policy_parser = subparsers.add_parser(
        "check-policy", help="Check a path or command against permissions/policy.json"
    )
    policy_parser.add_argument("--read-path", help="Path to test against allowed_read_roots")
    policy_parser.add_argument("--write-path", help="Path to test against allowed_write_roots")
    policy_parser.add_argument("--command", dest="command_text", help="Command text to test against requires_human_approval")

    args = parser.parse_args()
    if args.command == "cleanup-runs":
        return run_cleanup_runs(args)
    if args.command == "doctor":
        return run_doctor(args)
    if args.command == "check-policy":
        return run_check_policy(args)
    if args.command == "run" and args.workflow == "folder-analysis":
        if not args.path:
            parser.error("folder-analysis requires --path")
        return run_folder_analysis(args)
    if args.command == "run" and args.workflow == "markdown-pdf-export":
        if args.content and args.source:
            parser.error("markdown-pdf-export accepts either --content or --source, not both")
        if not args.content and not args.source:
            parser.error("markdown-pdf-export requires --content or --source")
        return run_markdown_export(args)
    if args.command == "run" and args.workflow == "gbrain-curator":
        if not args.title:
            parser.error("gbrain-curator requires --title")
        if not args.content:
            parser.error("gbrain-curator requires --content")
        return run_gbrain_curator(args)
    if args.command == "run" and args.workflow == "self-improvement-loop":
        if not args.target:
            parser.error("self-improvement-loop requires --target")
        if not args.proposal:
            parser.error("self-improvement-loop requires --proposal")
        return run_self_improvement_loop(args)
    if args.command == "run" and args.workflow == "patch-proposal":
        if not args.target:
            parser.error("patch-proposal requires --target")
        if not args.proposal:
            parser.error("patch-proposal requires --proposal")
        return run_patch_proposal(args)
    if args.command == "run" and args.workflow == "release-approval":
        if not args.approval_scope:
            parser.error("release-approval requires --approval-scope")
        if not args.target:
            parser.error("release-approval requires --target")
        if not args.proposal:
            parser.error("release-approval requires --proposal")
        return run_release_approval(args)
    if args.command == "run" and args.workflow == "research-brief":
        if not args.topic:
            parser.error("research-brief requires --topic")
        return run_research_brief(args)
    if args.command == "run" and args.workflow == "literature-scan":
        if not args.topic:
            parser.error("literature-scan requires --topic")
        return run_literature_scan(args)
    if args.command == "run" and args.workflow == "research-packet":
        if not args.topic:
            parser.error("research-packet requires --topic")
        return run_research_packet(args)
    parser.error("unsupported command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
