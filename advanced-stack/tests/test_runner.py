#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


STACK_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = STACK_ROOT.parent
RUNNER = STACK_ROOT / "bin" / "sam-runner"
RUNS_DIR = STACK_ROOT / "runs"
FIXTURES_DIR = STACK_ROOT / "tests" / "fixtures"


class RunnerResult:
    def __init__(self, completed: subprocess.CompletedProcess[str]) -> None:
        self.completed = completed
        self.payload = json.loads(completed.stdout)
        self.run_dir = Path(self.payload["run_dir"])

    def read_json(self, name: str) -> dict:
        return json.loads((self.run_dir / name).read_text(encoding="utf-8"))


class SamRunnerRegressionTests(unittest.TestCase):
    maxDiff = None

    def run_cli(self, *args: str, expect_code: int = 0) -> dict:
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
        return json.loads(completed.stdout)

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
        self.assertEqual(eval_result["score"], eval_result["max_score"])
        self.assertEqual(eval_result["score_percent"], 1)
        self.assertTrue(all("weight" in item and "score" in item for item in eval_result["criteria"]))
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

    def test_research_brief_generates_structured_artifacts(self) -> None:
        result = self.run_runner(
            "run",
            "research-brief",
            "--topic",
            "GBrain, OpenSkills, Eureka, and Karpathy-style self-improvement loops",
            "--audience",
            "Shawn",
            "--eval",
            "research-brief",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        brief_path = Path(artifacts["brief_path"])
        source_notes_path = Path(artifacts["source_notes_path"])
        open_questions_path = Path(artifacts["open_questions_path"])
        brief = brief_path.read_text(encoding="utf-8")
        source_notes = source_notes_path.read_text(encoding="utf-8")
        open_questions = open_questions_path.read_text(encoding="utf-8")

        self.assertTrue(eval_result["passed"])
        self.assertEqual(eval_result["score"], eval_result["max_score"])
        self.assertTrue(brief_path.is_file())
        self.assertTrue(source_notes_path.is_file())
        self.assertTrue(open_questions_path.is_file())
        self.assertIn("## Working Thesis", brief)
        self.assertIn("## Assumptions", brief)
        self.assertIn("## Source Limits", brief)
        self.assertIn("## Next Actions", brief)
        self.assertIn("External verification was not performed", source_notes)
        self.assertGreaterEqual(open_questions.count("?"), 2)

    def test_research_brief_uses_supplied_context_notes(self) -> None:
        result = self.run_runner(
            "run",
            "research-brief",
            "--topic",
            "Local agent memory systems",
            "--audience",
            "Shawn",
            "--context",
            "GBrain is installed for Hermes\nModernClaw should stay beginner-facing",
            "--eval",
            "research-brief",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        brief = Path(artifacts["brief_path"]).read_text(encoding="utf-8")

        self.assertTrue(eval_result["passed"])
        self.assertEqual(artifacts["context_notes_count"], 2)
        self.assertIn("GBrain is installed for Hermes", brief)
        self.assertIn("ModernClaw should stay beginner-facing", brief)

    def test_literature_scan_uses_fixture_and_tiers_sources(self) -> None:
        result = self.run_runner(
            "run",
            "literature-scan",
            "--topic",
            "local-first AI memory systems",
            "--domain",
            "computer science",
            "--fixture",
            str(FIXTURES_DIR / "openalex-literature-scan.json"),
            "--limit",
            "3",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        source_table = Path(artifacts["source_table_path"]).read_text(encoding="utf-8")
        evidence_map = Path(artifacts["evidence_map_path"]).read_text(encoding="utf-8")
        search_strategy = Path(artifacts["search_strategy_path"]).read_text(encoding="utf-8")
        papers = json.loads(Path(artifacts["papers_json_path"]).read_text(encoding="utf-8"))
        tiers = {source["evidence_tier"] for source in artifacts["sources"]}

        self.assertTrue(eval_result["passed"])
        self.assertEqual(eval_result["score"], eval_result["max_score"])
        self.assertEqual(artifacts["search_mode"], "fixture")
        self.assertEqual(artifacts["sources_count"], 3)
        self.assertIn("peer-reviewed", tiers)
        self.assertIn("preprint", tiers)
        self.assertTrue(all("quality" in source for source in artifacts["sources"]))
        self.assertTrue(all(isinstance(source["quality"]["score"], int) for source in artifacts["sources"]))
        self.assertIn("Quality", source_table)
        self.assertIn("## Read First", evidence_map)
        self.assertIn("Retrieval Augmented Memory for Local Agents", source_table)
        self.assertIn("## Evidence Gaps", evidence_map)
        self.assertIn("not a comprehensive systematic review", search_strategy)
        self.assertEqual(len(papers["sources"]), 3)

    def test_literature_scan_enriches_crossref_from_fixture(self) -> None:
        result = self.run_runner(
            "run",
            "literature-scan",
            "--topic",
            "local-first AI memory systems",
            "--domain",
            "computer science",
            "--fixture",
            str(FIXTURES_DIR / "openalex-literature-scan.json"),
            "--enrich-crossref",
            "--crossref-fixture",
            str(FIXTURES_DIR / "crossref-literature-scan.json"),
            "--limit",
            "3",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        source_table = Path(artifacts["source_table_path"]).read_text(encoding="utf-8")
        search_strategy = Path(artifacts["search_strategy_path"]).read_text(encoding="utf-8")
        enrichment = json.loads(Path(artifacts["crossref_enrichment_path"]).read_text(encoding="utf-8"))

        self.assertTrue(eval_result["passed"])
        self.assertTrue(artifacts["crossref_requested"])
        self.assertEqual(artifacts["crossref_attempts"], 2)
        self.assertEqual(artifacts["crossref_successes"], 1)
        self.assertEqual(artifacts["crossref_failures_count"], 1)
        self.assertIn("Example Scholarly Press", source_table)
        self.assertIn("37", source_table)
        self.assertIn("Crossref attempts: 2", search_strategy)
        self.assertEqual(enrichment["crossref"]["mode"], "fixture")

    def test_literature_scan_uses_pubmed_fixture(self) -> None:
        result = self.run_runner(
            "run",
            "literature-scan",
            "--topic",
            "machine learning clinical decision support",
            "--domain",
            "biomedical",
            "--database",
            "pubmed",
            "--fixture",
            str(FIXTURES_DIR / "pubmed-literature-scan.json"),
            "--limit",
            "2",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        source_table = Path(artifacts["source_table_path"]).read_text(encoding="utf-8")
        search_strategy = Path(artifacts["search_strategy_path"]).read_text(encoding="utf-8")
        papers = json.loads(Path(artifacts["papers_json_path"]).read_text(encoding="utf-8"))

        self.assertTrue(eval_result["passed"])
        self.assertEqual(artifacts["source_database"], "PubMed")
        self.assertEqual(artifacts["sources_count"], 2)
        self.assertGreaterEqual(papers["sources"][0]["quality"]["score"], 60)
        self.assertIn("31539636", papers["sources"][0]["pmid"])
        self.assertIn("Machine learning for clinical decision support", source_table)
        self.assertIn("Database: PubMed", search_strategy)

    def test_literature_scan_uses_arxiv_fixture(self) -> None:
        result = self.run_runner(
            "run",
            "literature-scan",
            "--topic",
            "retrieval augmented generation agents",
            "--domain",
            "computer science",
            "--database",
            "arxiv",
            "--fixture",
            str(FIXTURES_DIR / "arxiv-literature-scan.json"),
            "--limit",
            "2",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        source_table = Path(artifacts["source_table_path"]).read_text(encoding="utf-8")
        search_strategy = Path(artifacts["search_strategy_path"]).read_text(encoding="utf-8")
        papers = json.loads(Path(artifacts["papers_json_path"]).read_text(encoding="utf-8"))
        tiers = {source["evidence_tier"] for source in artifacts["sources"]}

        self.assertTrue(eval_result["passed"])
        self.assertEqual(artifacts["source_database"], "arXiv")
        self.assertEqual(artifacts["sources_count"], 2)
        self.assertEqual(tiers, {"preprint"})
        self.assertLess(papers["sources"][0]["quality"]["score"], 80)
        self.assertIn("preprint", " ".join(papers["sources"][0]["quality"]["cautions"]))
        self.assertIn("Retrieval-Augmented Agents", source_table)
        self.assertEqual(papers["sources"][0]["arxiv_id"], "2501.00001v1")
        self.assertIn("pdf_url", papers["sources"][0])
        self.assertIn("Database: arXiv", search_strategy)

    def test_literature_scan_enriches_semantic_scholar_from_fixture(self) -> None:
        result = self.run_runner(
            "run",
            "literature-scan",
            "--topic",
            "local-first AI memory systems",
            "--domain",
            "computer science",
            "--fixture",
            str(FIXTURES_DIR / "openalex-literature-scan.json"),
            "--enrich-semantic-scholar",
            "--semantic-scholar-fixture",
            str(FIXTURES_DIR / "semantic-scholar-literature-scan.json"),
            "--limit",
            "3",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        source_table = Path(artifacts["source_table_path"]).read_text(encoding="utf-8")
        search_strategy = Path(artifacts["search_strategy_path"]).read_text(encoding="utf-8")
        enrichment = json.loads(Path(artifacts["semantic_scholar_enrichment_path"]).read_text(encoding="utf-8"))

        self.assertTrue(eval_result["passed"])
        self.assertTrue(artifacts["semantic_scholar_requested"])
        self.assertEqual(artifacts["semantic_scholar_attempts"], 3)
        self.assertEqual(artifacts["semantic_scholar_successes"], 2)
        self.assertEqual(artifacts["semantic_scholar_failures_count"], 1)
        self.assertIn("Semantic Citations", source_table)
        self.assertIn("42", source_table)
        self.assertIn("Semantic Scholar attempts: 3", search_strategy)
        self.assertEqual(enrichment["semantic_scholar"]["mode"], "fixture")

    def test_research_brief_uses_literature_scan_run(self) -> None:
        scan = self.run_runner(
            "run",
            "literature-scan",
            "--topic",
            "local-first AI memory systems",
            "--domain",
            "computer science",
            "--fixture",
            str(FIXTURES_DIR / "openalex-literature-scan.json"),
            "--limit",
            "3",
            "--eval",
            "literature-scan",
        )

        brief = self.run_runner(
            "run",
            "research-brief",
            "--topic",
            "local-first AI memory systems",
            "--audience",
            "Shawn",
            "--scan-run",
            str(scan.run_dir),
            "--eval",
            "research-brief",
        )

        eval_result = brief.read_json("eval-result.json")
        artifacts = brief.read_json("artifacts.json")
        brief_text = Path(artifacts["brief_path"]).read_text(encoding="utf-8")

        self.assertTrue(eval_result["passed"])
        self.assertEqual(artifacts["scan_run"], str(scan.run_dir))
        self.assertEqual(artifacts["scan_sources_count"], 3)
        self.assertIn("Literature scan run", brief_text)
        self.assertIn("Peer-reviewed leads", brief_text)

    def test_research_packet_chains_scan_and_brief_without_gbrain_write(self) -> None:
        packet = self.run_runner(
            "run",
            "research-packet",
            "--topic",
            "local-first AI memory systems",
            "--domain",
            "computer science",
            "--fixture",
            str(FIXTURES_DIR / "openalex-literature-scan.json"),
            "--enrich-semantic-scholar",
            "--semantic-scholar-fixture",
            str(FIXTURES_DIR / "semantic-scholar-literature-scan.json"),
            "--limit",
            "3",
            "--eval",
            "research-packet",
        )

        eval_result = packet.read_json("eval-result.json")
        artifacts = packet.read_json("artifacts.json")
        brief_artifacts = json.loads((Path(artifacts["brief_run"]) / "artifacts.json").read_text(encoding="utf-8"))
        packet_summary = Path(artifacts["packet_summary_path"]).read_text(encoding="utf-8")
        packet_synthesis = Path(artifacts["packet_synthesis_path"]).read_text(encoding="utf-8")
        packet_export = Path(artifacts["packet_export_path"]).read_text(encoding="utf-8")
        gbrain_review = Path(artifacts["gbrain_review_path"]).read_text(encoding="utf-8")

        self.assertTrue(eval_result["passed"])
        self.assertTrue(artifacts["scan_passed"])
        self.assertTrue(artifacts["brief_passed"])
        self.assertFalse(artifacts["write_requested"])
        self.assertFalse(artifacts["gbrain_write_approved"])
        self.assertIsNone(artifacts["gbrain_run"])
        self.assertEqual(brief_artifacts["scan_run"], artifacts["scan_run"])
        self.assertIn("## Workflow Runs", packet_summary)
        self.assertIn("GBrain review", packet_summary)
        self.assertGreater(artifacts["read_first_count"], 0)
        self.assertGreater(artifacts["claims_count"], 0)
        self.assertIn("## Executive Summary", packet_synthesis)
        self.assertIn("## Claims And Evidence", packet_synthesis)
        self.assertIn("## Evidence Gaps", packet_synthesis)
        self.assertIn("## Synthesis", packet_export)
        self.assertIn("## Source Table", packet_export)
        self.assertIn("## Evidence Map", packet_export)
        self.assertIn("## Brief", packet_export)
        self.assertIn("## Review Checklist", gbrain_review)
        self.assertIn("--approve-gbrain-write", gbrain_review)

    def test_research_packet_write_requires_human_approval(self) -> None:
        packet = self.run_runner(
            "run",
            "research-packet",
            "--topic",
            "local-first AI memory systems",
            "--domain",
            "computer science",
            "--fixture",
            str(FIXTURES_DIR / "openalex-literature-scan.json"),
            "--limit",
            "3",
            "--eval",
            "research-packet",
            "--write",
        )

        eval_result = packet.read_json("eval-result.json")
        artifacts = packet.read_json("artifacts.json")
        packet_summary = Path(artifacts["packet_summary_path"]).read_text(encoding="utf-8")
        gbrain_stderr = (packet.run_dir / "gbrain-stderr.txt").read_text(encoding="utf-8")
        gbrain_review = Path(artifacts["gbrain_review_path"]).read_text(encoding="utf-8")

        self.assertTrue(eval_result["passed"])
        self.assertTrue(artifacts["write_requested"])
        self.assertFalse(artifacts["gbrain_write_approved"])
        self.assertIsNone(artifacts["gbrain_run"])
        self.assertIn("--approve-gbrain-write", artifacts["gbrain_write_skipped_reason"])
        self.assertIn("--approve-gbrain-write", gbrain_stderr)
        self.assertIn("GBrain write skipped", packet_summary)
        self.assertIn("## Review Checklist", gbrain_review)

    def test_research_packet_stops_when_scan_fails(self) -> None:
        packet = self.run_runner(
            "run",
            "research-packet",
            "--topic",
            "broken fixture packet",
            "--domain",
            "computer science",
            "--fixture",
            str(FIXTURES_DIR / "missing-literature-scan.json"),
            "--limit",
            "3",
            "--eval",
            "research-packet",
            "--write",
            expect_code=2,
        )

        artifacts = packet.read_json("artifacts.json")
        brief_stderr = (packet.run_dir / "brief-stderr.txt").read_text(encoding="utf-8")

        self.assertFalse(artifacts["scan_passed"])
        self.assertFalse(artifacts["brief_passed"])
        self.assertIsNone(artifacts["brief_run"])
        self.assertIsNone(artifacts["gbrain_run"])
        self.assertIn("skipped because literature scan failed", brief_stderr)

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

    @unittest.skipIf(
        os.environ.get("SAM_RUNNER_SKIP_SELF_IMPROVEMENT_TEST") == "1",
        "skip recursive self-improvement baseline",
    )
    def test_self_improvement_loop_evaluates_patch_in_worktree(self) -> None:
        patch_text = """diff --git a/advanced-stack/docs/CANDIDATE_WORKTREE_TEST.md b/advanced-stack/docs/CANDIDATE_WORKTREE_TEST.md
new file mode 100644
--- /dev/null
+++ b/advanced-stack/docs/CANDIDATE_WORKTREE_TEST.md
@@ -0,0 +1,3 @@
+# Candidate Worktree Test
+
+This file is created only inside candidate worktrees.
"""

        with tempfile.TemporaryDirectory() as temp_dir:
            patch_path = Path(temp_dir) / "candidate.patch"
            patch_path.write_text(patch_text, encoding="utf-8")
            result = self.run_runner(
                "run",
                "self-improvement-loop",
                "--target",
                "runner",
                "--proposal",
                "Evaluate a harmless documentation patch in an isolated worktree",
                "--eval",
                "self-improvement",
                "--execute-worktree",
                "--patch-file",
                str(patch_path),
            )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        worktree = artifacts["worktree"]
        worktree_path = Path(worktree["worktree_path"])

        try:
            self.assertTrue(eval_result["passed"])
            self.assertEqual(artifacts["mode"], "worktree-evaluation")
            self.assertFalse(artifacts["main_worktree_mutated"])
            self.assertFalse(artifacts["merged"])
            self.assertFalse(artifacts["pushed"])
            self.assertTrue(worktree["worktree_created"])
            self.assertTrue(worktree["patch_applied"])
            self.assertTrue(worktree["candidate_tests_completed"])
            self.assertTrue(worktree["candidate_tests_passed"])
            self.assertTrue((worktree_path / "advanced-stack" / "docs" / "CANDIDATE_WORKTREE_TEST.md").is_file())
        finally:
            if worktree_path.exists():
                subprocess.run(
                    ["git", "-C", str(REPO_ROOT), "worktree", "remove", "--force", str(worktree_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            branch = worktree.get("branch")
            if branch:
                subprocess.run(
                    ["git", "-C", str(REPO_ROOT), "branch", "-D", branch],
                    capture_output=True,
                    text=True,
                    check=False,
                )

    @unittest.skipIf(
        os.environ.get("SAM_RUNNER_SKIP_SELF_IMPROVEMENT_TEST") == "1",
        "skip recursive self-improvement baseline",
    )
    def test_patch_proposal_generates_patch_and_worktree_evaluates_it(self) -> None:
        proposal = self.run_runner(
            "run",
            "patch-proposal",
            "--target",
            "runner",
            "--proposal",
            "Improve markdown export error handling",
        )
        artifacts = proposal.read_json("artifacts.json")
        patch_path = Path(artifacts["candidate_patch_path"])

        self.assertTrue(artifacts["patch_generated"])
        self.assertTrue(patch_path.is_file())
        self.assertIn('"errors": []', patch_path.read_text(encoding="utf-8"))

        evaluated = self.run_runner(
            "run",
            "self-improvement-loop",
            "--target",
            "runner",
            "--proposal",
            "Evaluate generated markdown error handling patch",
            "--eval",
            "self-improvement",
            "--execute-worktree",
            "--patch-file",
            str(patch_path),
        )
        evaluated_artifacts = evaluated.read_json("artifacts.json")
        worktree = evaluated_artifacts["worktree"]
        worktree_path = Path(worktree["worktree_path"])

        try:
            self.assertEqual(evaluated_artifacts["mode"], "worktree-evaluation")
            self.assertTrue(worktree["patch_applied"])
            self.assertTrue(worktree["candidate_tests_completed"])
            self.assertTrue(worktree["candidate_tests_passed"])
            candidate_runner = worktree_path / "advanced-stack" / "bin" / "sam_runner.py"
            self.assertIn('"errors": []', candidate_runner.read_text(encoding="utf-8"))
        finally:
            if worktree_path.exists():
                subprocess.run(
                    ["git", "-C", str(REPO_ROOT), "worktree", "remove", "--force", str(worktree_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            branch = worktree.get("branch")
            if branch:
                subprocess.run(
                    ["git", "-C", str(REPO_ROOT), "branch", "-D", branch],
                    capture_output=True,
                    text=True,
                    check=False,
                )

    def test_cleanup_runs_dry_run_preserves_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir) / "runs"
            runs_dir.mkdir()
            oldest = runs_dir / "20000101-000000-000001-oldest"
            middle = runs_dir / "20000102-000000-000001-middle"
            newest = runs_dir / "20000103-000000-000001-newest"
            for path in (oldest, middle, newest):
                path.mkdir()
                (path / "summary.md").write_text(f"# {path.name}\n", encoding="utf-8")

            payload = self.run_cli(
                "cleanup-runs",
                "--runs-dir",
                str(runs_dir),
                "--keep",
                "1",
            )

            self.assertEqual(payload["mode"], "dry-run")
            self.assertEqual(payload["total_runs"], 3)
            self.assertEqual(payload["kept_newest"], 1)
            self.assertEqual(payload["candidate_count"], 2)
            self.assertEqual(payload["deleted_count"], 0)
            self.assertTrue(oldest.exists())
            self.assertTrue(middle.exists())
            self.assertTrue(newest.exists())

    def test_cleanup_runs_delete_removes_only_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir) / "runs"
            runs_dir.mkdir()
            oldest = runs_dir / "20000101-000000-000001-oldest"
            middle = runs_dir / "20000102-000000-000001-middle"
            newest = runs_dir / "20000103-000000-000001-newest"
            for path in (oldest, middle, newest):
                path.mkdir()
                (path / "summary.md").write_text(f"# {path.name}\n", encoding="utf-8")

            payload = self.run_cli(
                "cleanup-runs",
                "--runs-dir",
                str(runs_dir),
                "--keep",
                "1",
                "--delete",
            )

            self.assertEqual(payload["mode"], "delete")
            self.assertEqual(payload["candidate_count"], 2)
            self.assertEqual(payload["deleted_count"], 2)
            self.assertFalse(oldest.exists())
            self.assertFalse(middle.exists())
            self.assertTrue(newest.exists())


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    unittest.main(verbosity=2)
