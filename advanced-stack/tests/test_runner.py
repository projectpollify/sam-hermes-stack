#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import unittest
from pathlib import Path


STACK_ROOT = Path(__file__).resolve().parents[1]
RUNNER = STACK_ROOT / "bin" / "sam-runner"
RUNS_DIR = STACK_ROOT / "runs"


class RunnerResult:
    def __init__(self, completed: subprocess.CompletedProcess[str]) -> None:
        self.completed = completed
        self.payload = json.loads(completed.stdout)
        self.run_dir = Path(self.payload["run_dir"])

    def read_json(self, name: str) -> dict:
        return json.loads((self.run_dir / name).read_text(encoding="utf-8"))


class SamRunnerRegressionTests(unittest.TestCase):
    maxDiff = None

    def run_runner(self, *args: str, expect_code: int = 0) -> RunnerResult:
        completed = subprocess.run(
            [str(RUNNER), *args],
            cwd=str(STACK_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            completed.returncode,
            expect_code,
            msg=f"stdout:\n{completed.stdout}\n\nstderr:\n{completed.stderr}",
        )
        self.assertTrue(completed.stdout.strip(), msg="runner did not emit JSON")
        result = RunnerResult(completed)
        self.assertTrue(result.run_dir.is_dir(), msg=f"missing run dir: {result.run_dir}")
        self.assertTrue(is_relative_to(result.run_dir, RUNS_DIR), msg="run dir is outside runs/")
        return result

    def test_folder_analysis_allowed_path_passes(self) -> None:
        result = self.run_runner(
            "run",
            "folder-analysis",
            "--path",
            str(STACK_ROOT),
            "--eval",
            "folder-analysis",
            "--max-entries",
            "80",
        )

        eval_result = result.read_json("eval-result.json")
        policy = result.read_json("policy-decision.json")
        self.assertTrue(eval_result["passed"])
        self.assertEqual(eval_result["passed_count"], eval_result["total_count"])
        self.assertTrue(policy["allowed"])
        self.assertTrue((result.run_dir / "artifacts.md").is_file())
        self.assertTrue((result.run_dir / "analysis.json").is_file())

    def test_folder_analysis_denies_forbidden_path(self) -> None:
        result = self.run_runner(
            "run",
            "folder-analysis",
            "--path",
            str(Path.home() / ".ssh"),
            "--eval",
            "folder-analysis",
            "--max-entries",
            "10",
            expect_code=2,
        )

        eval_result = result.read_json("eval-result.json")
        policy = result.read_json("policy-decision.json")
        self.assertFalse(eval_result["passed"])
        self.assertFalse(policy["allowed"])
        self.assertIn("outside allowed read roots", policy["reason"])
        self.assertFalse((result.run_dir / "analysis.json").exists())

    def test_markdown_export_inline_passes(self) -> None:
        result = self.run_runner(
            "run",
            "markdown-pdf-export",
            "--title",
            "Regression Markdown Export",
            "--content",
            "# Regression Markdown Export\n\n- deterministic markdown regression test",
            "--eval",
            "markdown-export",
            "--output-name",
            "regression-markdown-export",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        markdown_path = Path(artifacts["markdown_path"])
        self.assertTrue(eval_result["passed"])
        self.assertTrue(markdown_path.is_file())
        self.assertFalse(artifacts["pdf_requested"])

    def test_markdown_export_denies_sensitive_source(self) -> None:
        result = self.run_runner(
            "run",
            "markdown-pdf-export",
            "--title",
            "Denied Source",
            "--source",
            str(Path.home() / ".hermes" / "profiles" / "sam" / "auth.json"),
            "--eval",
            "markdown-export",
            "--output-name",
            "denied-source",
            expect_code=2,
        )

        eval_result = result.read_json("eval-result.json")
        policy = result.read_json("policy-decision.json")
        self.assertFalse(eval_result["passed"])
        self.assertFalse(policy["allowed"])
        self.assertIn("disallowed pattern", policy["reason"])

    def test_gbrain_curator_dry_run_passes_without_write(self) -> None:
        result = self.run_runner(
            "run",
            "gbrain-curator",
            "--title",
            "Regression GBrain Dry Run",
            "--slug",
            "regression-gbrain-dry-run",
            "--tags",
            "sam,hermes,regression",
            "--content",
            "# Regression GBrain Dry Run\n\nThis durable-looking note is only a dry-run regression artifact. It verifies search-first behavior, structured frontmatter, and no write without the explicit write flag.",
            "--eval",
            "gbrain-curation",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        self.assertTrue(eval_result["passed"])
        self.assertTrue(artifacts["search_performed"])
        self.assertFalse(artifacts["write_requested"])
        self.assertFalse(artifacts["write_attempted"])
        self.assertTrue(Path(artifacts["proposed_note_path"]).is_file())

    def test_gbrain_curator_blocks_sensitive_write(self) -> None:
        result = self.run_runner(
            "run",
            "gbrain-curator",
            "--title",
            "Regression Sensitive Guard",
            "--slug",
            "regression-sensitive-guard",
            "--tags",
            "sam,regression",
            "--content",
            "# Regression Sensitive Guard\n\nThis note mentions token and secret intentionally so the runner blocks durable write.",
            "--eval",
            "gbrain-curation",
            "--write",
            expect_code=2,
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        self.assertFalse(eval_result["passed"])
        self.assertTrue(artifacts["write_requested"])
        self.assertFalse(artifacts["write_attempted"])
        self.assertIn("token", artifacts["sensitive_matches"])
        self.assertIn("secret", artifacts["sensitive_matches"])

    @unittest.skipIf(
        os.environ.get("SAM_RUNNER_SKIP_SELF_IMPROVEMENT_TEST") == "1",
        "skip recursive self-improvement baseline",
    )
    def test_self_improvement_loop_is_proposal_only(self) -> None:
        result = self.run_runner(
            "run",
            "self-improvement-loop",
            "--target",
            "runner",
            "--proposal",
            "Improve markdown export error handling",
            "--eval",
            "self-improvement",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        baseline = result.read_json("baseline-result.json")
        proposal_path = Path(artifacts["proposal_path"])

        self.assertTrue(eval_result["passed"])
        self.assertTrue(baseline["passed"])
        self.assertEqual(artifacts["mode"], "proposal-only")
        self.assertFalse(artifacts["mutations_performed"])
        self.assertTrue(artifacts["human_approval_required"])
        self.assertTrue(proposal_path.is_file())
        self.assertIn("Human approval is required", proposal_path.read_text(encoding="utf-8"))


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    unittest.main(verbosity=2)
