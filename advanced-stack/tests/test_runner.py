#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import uuid
import unittest
from pathlib import Path


STACK_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = STACK_ROOT.parent
RUNNER = STACK_ROOT / "bin" / "sam-runner"
RUNS_DIR = STACK_ROOT / "runs"
FIXTURES_DIR = STACK_ROOT / "tests" / "fixtures"

# Opt-in tests touch real external tools (PDF exporter, gbrain). They stay out
# of the default hermetic suite and run only when SAM_RUNNER_RUN_OPTIN_TESTS=1
# and the underlying tool is actually present.
RUN_OPTIN_TESTS = os.environ.get("SAM_RUNNER_RUN_OPTIN_TESTS") == "1"
PDF_EXPORT_SCRIPT = Path.home() / ".codex" / "skills" / "document-exporter" / "scripts" / "md_to_pdf.py"
SEMANTIC_SCHOLAR_API_KEY = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
GBRAIN_BIN_CANDIDATES = [
    Path.home() / ".bun" / "bin" / "gbrain",
    Path("/opt/homebrew/bin/gbrain"),
    Path("/usr/local/bin/gbrain"),
]
GBRAIN_REPO = Path.home() / "gbrain"


def gbrain_binary() -> Path | None:
    for candidate in GBRAIN_BIN_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def gbrain_available() -> bool:
    return gbrain_binary() is not None and GBRAIN_REPO.is_dir()


def delete_gbrain_slug(slug: str) -> None:
    binary = gbrain_binary()
    if not binary:
        return
    subprocess.run(
        [str(binary), "delete", slug],
        cwd=str(GBRAIN_REPO),
        capture_output=True,
        text=True,
        check=False,
    )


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

    def run_live_runner_or_skip(self, *args: str) -> RunnerResult:
        completed = subprocess.run(
            [str(RUNNER), *args],
            cwd=str(STACK_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            combined = f"{completed.stdout}\n{completed.stderr}".lower()
            transient_markers = [
                "timed out",
                "timeouterror",
                "temporary failure",
                "service unavailable",
                "too many requests",
                "http error 429",
                "http error 500",
                "http error 502",
                "http error 503",
                "http error 504",
                "connection reset",
                "remote end closed connection",
                "network is unreachable",
            ]
            if any(marker in combined for marker in transient_markers):
                self.skipTest(f"live upstream unavailable or rate-limited: {completed.stderr.strip() or completed.stdout.strip()}")
        self.assertEqual(
            completed.returncode,
            0,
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
        self.assertIn("## Human Review Checklist", packet_export)
        self.assertIn("## Print-Friendly Source Highlights", packet_export)
        self.assertIn("## Citation Context", packet_export)
        self.assertIn("## Source Table", packet_export)
        self.assertIn("## Evidence Map", packet_export)
        self.assertIn("## Brief", packet_export)
        self.assertIn("## Artifact Links", packet_export)
        self.assertIn("| # | Source | Tier | Score | Why read it first |", packet_export)
        self.assertIn("| Score | Tier | Year | Source | Identifier |", packet_export)
        self.assertIn("Full source table:", packet_export)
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

    def test_release_approval_requires_explicit_approval(self) -> None:
        result = self.run_runner(
            "run",
            "release-approval",
            "--approval-scope",
            "merge",
            "--target",
            "main",
            "--proposal",
            "Approve merge after regression tests pass",
            "--eval",
            "release-approval",
            expect_code=2,
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        approval_text = (result.run_dir / "approval.md").read_text(encoding="utf-8")
        risk_text = (result.run_dir / "risk-review.md").read_text(encoding="utf-8")

        self.assertFalse(eval_result["passed"])
        self.assertFalse(artifacts["approved"])
        self.assertTrue(artifacts["approval_required"])
        self.assertFalse(artifacts["mutations_performed"])
        self.assertFalse(artifacts["merged"])
        self.assertFalse(artifacts["pushed"])
        self.assertFalse(artifacts["deployed"])
        self.assertFalse(artifacts["released"])
        self.assertIn("Approved: False", approval_text)
        self.assertIn("Human approval is required", risk_text)

    def test_release_approval_passes_when_approved_without_mutation(self) -> None:
        result = self.run_runner(
            "run",
            "release-approval",
            "--approval-scope",
            "release",
            "--target",
            "sam-hermes-stack",
            "--proposal",
            "Approve release after audited tests pass",
            "--eval",
            "release-approval",
            "--approve",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        summary_text = (result.run_dir / "summary.md").read_text(encoding="utf-8")

        self.assertTrue(eval_result["passed"])
        self.assertEqual(eval_result["passed_count"], eval_result["total_count"])
        self.assertTrue(artifacts["approved"])
        self.assertEqual(artifacts["approval_scope"], "release")
        self.assertFalse(artifacts["mutations_performed"])
        self.assertFalse(artifacts["merged"])
        self.assertFalse(artifacts["pushed"])
        self.assertFalse(artifacts["deployed"])
        self.assertFalse(artifacts["released"])
        self.assertTrue((result.run_dir / "approval.md").is_file())
        self.assertTrue((result.run_dir / "risk-review.md").is_file())
        self.assertIn("- Approved: True", summary_text)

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
        self.assertEqual(artifacts["patch_family"], "markdown-export-error-reporting")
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

    def _cleanup_worktree(self, worktree: dict) -> None:
        worktree_path = Path(worktree["worktree_path"])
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

    def test_patch_proposal_matches_gbrain_error_family(self) -> None:
        proposal = self.run_runner(
            "run",
            "patch-proposal",
            "--target",
            "gbrain-curator",
            "--proposal",
            "Improve gbrain curator error handling",
        )
        artifacts = proposal.read_json("artifacts.json")
        patch = Path(artifacts["candidate_patch_path"]).read_text(encoding="utf-8")

        self.assertTrue(artifacts["patch_generated"])
        self.assertEqual(artifacts["patch_family"], "gbrain-curator-error-reporting")
        self.assertIn("advanced-stack/bin/sam_runner.py", patch)
        self.assertIn("sensitive-block", patch)
        self.assertIn('"errors": []', patch)

    def test_patch_proposal_matches_roadmap_note_family(self) -> None:
        proposal = self.run_runner(
            "run",
            "patch-proposal",
            "--target",
            "roadmap",
            "--proposal",
            "Add a maintenance provenance note",
        )
        artifacts = proposal.read_json("artifacts.json")
        patch = Path(artifacts["candidate_patch_path"]).read_text(encoding="utf-8")

        self.assertTrue(artifacts["patch_generated"])
        self.assertEqual(artifacts["patch_family"], "roadmap-progress-note")
        self.assertIn("advanced-stack/docs/ROADMAP.md", patch)
        self.assertIn("## Maintenance", patch)

    def test_patch_proposal_unmatched_proposal_generates_no_patch(self) -> None:
        proposal = self.run_runner(
            "run",
            "patch-proposal",
            "--target",
            "mystery-component",
            "--proposal",
            "Do something vague and unsupported",
            expect_code=2,
        )
        artifacts = proposal.read_json("artifacts.json")
        self.assertFalse(artifacts["patch_generated"])
        self.assertIsNone(artifacts["patch_family"])

    @unittest.skipIf(
        os.environ.get("SAM_RUNNER_SKIP_SELF_IMPROVEMENT_TEST") == "1",
        "skip recursive self-improvement baseline",
    )
    def test_gbrain_error_family_passes_in_worktree(self) -> None:
        proposal = self.run_runner(
            "run",
            "patch-proposal",
            "--target",
            "gbrain-curator",
            "--proposal",
            "Improve gbrain curator error handling",
        )
        patch_path = Path(proposal.read_json("artifacts.json")["candidate_patch_path"])

        evaluated = self.run_runner(
            "run",
            "self-improvement-loop",
            "--target",
            "gbrain-curator",
            "--proposal",
            "Evaluate generated gbrain error handling patch",
            "--eval",
            "self-improvement",
            "--execute-worktree",
            "--patch-file",
            str(patch_path),
        )
        worktree = evaluated.read_json("artifacts.json")["worktree"]
        self.addCleanup(self._cleanup_worktree, worktree)

        self.assertTrue(worktree["patch_applied"])
        self.assertTrue(worktree["candidate_tests_passed"])

    @unittest.skipIf(
        os.environ.get("SAM_RUNNER_SKIP_SELF_IMPROVEMENT_TEST") == "1",
        "skip recursive self-improvement baseline",
    )
    def test_roadmap_note_family_passes_in_worktree(self) -> None:
        proposal = self.run_runner(
            "run",
            "patch-proposal",
            "--target",
            "roadmap",
            "--proposal",
            "Add a maintenance provenance note",
        )
        patch_path = Path(proposal.read_json("artifacts.json")["candidate_patch_path"])

        evaluated = self.run_runner(
            "run",
            "self-improvement-loop",
            "--target",
            "roadmap",
            "--proposal",
            "Evaluate generated roadmap maintenance note patch",
            "--eval",
            "self-improvement",
            "--execute-worktree",
            "--patch-file",
            str(patch_path),
        )
        worktree = evaluated.read_json("artifacts.json")["worktree"]
        self.addCleanup(self._cleanup_worktree, worktree)

        self.assertTrue(worktree["patch_applied"])
        self.assertTrue(worktree["candidate_tests_passed"])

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

    def test_doctor_reports_stack_health(self) -> None:
        payload = self.run_cli("doctor", "--max-runs", "100000")
        checks = {item["id"]: item for item in payload["checks"]}

        self.assertTrue(payload["ok"])
        self.assertEqual(payload["errors"], 0)
        self.assertEqual(checks["policy-file"]["ok"], True)
        self.assertEqual(checks["runs-write-root"]["ok"], True)
        self.assertEqual(checks["evals-present"]["ok"], True)
        self.assertEqual(checks["skills-present"]["ok"], True)
        self.assertIn("run_count", payload)
        self.assertIn("pdf-exporter", checks)
        self.assertIn("gbrain-cli", checks)

    def test_check_policy_blocks_approval_command(self) -> None:
        payload = self.run_cli(
            "check-policy", "--command", "git push origin main", expect_code=2
        )
        check = payload["checks"][0]
        self.assertFalse(payload["allowed"])
        self.assertEqual(check["kind"], "command")
        self.assertEqual(check["approval_required"], "git push")

    def test_check_policy_allows_safe_command(self) -> None:
        payload = self.run_cli("check-policy", "--command", "ls -la")
        check = payload["checks"][0]
        self.assertTrue(payload["allowed"])
        self.assertIsNone(check["approval_required"])

    def test_check_policy_denies_write_outside_roots(self) -> None:
        payload = self.run_cli(
            "check-policy", "--write-path", "/etc/hermes-not-allowed", expect_code=2
        )
        check = payload["checks"][0]
        self.assertFalse(payload["allowed"])
        self.assertEqual(check["kind"], "write-path")
        self.assertIn("outside allowed write roots", check["reason"])

    def test_check_policy_denies_disallowed_write_pattern(self) -> None:
        payload = self.run_cli(
            "check-policy",
            "--write-path",
            str(REPO_ROOT / "candidate-secret-export"),
            expect_code=2,
        )
        check = payload["checks"][0]
        self.assertFalse(payload["allowed"])
        self.assertIn("disallowed pattern", check["reason"])

    def test_markdown_export_copies_to_allowed_out_dir(self) -> None:
        out_dir = Path(tempfile.mkdtemp(dir=str(REPO_ROOT), prefix="sam-export-test-"))
        try:
            result = self.run_runner(
                "run",
                "markdown-pdf-export",
                "--title",
                "Allowed Export",
                "--content",
                "# Allowed Export\n\n- durable export regression test",
                "--eval",
                "markdown-export",
                "--output-name",
                "allowed-export",
                "--out-dir",
                str(out_dir),
            )
            artifacts = result.read_json("artifacts.json")
            self.assertTrue(artifacts["out_dir_allowed"])
            self.assertTrue(artifacts["exported_paths"])
            self.assertTrue((out_dir / "allowed-export.md").is_file())
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)

    def test_markdown_export_denies_out_dir_outside_roots(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            out_dir = Path(temp_dir) / "denied-export"
            result = self.run_runner(
                "run",
                "markdown-pdf-export",
                "--title",
                "Denied Export",
                "--content",
                "# Denied Export\n\n- this export target is outside allowed write roots",
                "--eval",
                "markdown-export",
                "--output-name",
                "denied-export",
                "--out-dir",
                str(out_dir),
                expect_code=2,
            )
            artifacts = result.read_json("artifacts.json")
            decision = result.read_json("export-policy-decision.json")
            self.assertFalse(artifacts["out_dir_allowed"])
            self.assertFalse(artifacts["exported_paths"])
            self.assertFalse(decision["allowed"])
            self.assertFalse(out_dir.exists())

    @unittest.skipUnless(
        RUN_OPTIN_TESTS and PDF_EXPORT_SCRIPT.is_file(),
        "PDF exporter opt-in not enabled (set SAM_RUNNER_RUN_OPTIN_TESTS=1) or script missing",
    )
    def test_markdown_export_produces_pdf_when_tool_available(self) -> None:
        result = self.run_runner(
            "run",
            "markdown-pdf-export",
            "--title",
            "PDF Regression Export",
            "--content",
            "# PDF Regression Export\n\n- verifies the runner produces a nonempty PDF artifact",
            "--eval",
            "markdown-export",
            "--output-name",
            "pdf-regression-export",
            "--pdf",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        pdf_path = Path(artifacts["pdf_path"] or "")

        self.assertTrue(eval_result["passed"])
        self.assertTrue(artifacts["pdf_requested"])
        self.assertTrue(artifacts["pdf_status"]["ok"], msg=artifacts["pdf_status"]["detail"])
        self.assertTrue(pdf_path.is_file())
        self.assertGreater(pdf_path.stat().st_size, 0)

    @unittest.skipUnless(
        RUN_OPTIN_TESTS,
        "live scholarly opt-in not enabled (set SAM_RUNNER_RUN_OPTIN_TESTS=1)",
    )
    def test_literature_scan_uses_live_openalex_with_crossref(self) -> None:
        result = self.run_live_runner_or_skip(
            "run",
            "literature-scan",
            "--topic",
            "transformer language models",
            "--domain",
            "computer science",
            "--database",
            "openalex",
            "--limit",
            "3",
            "--enrich-crossref",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        enrichment = Path(artifacts["crossref_enrichment_path"] or "")

        self.assertTrue(eval_result["passed"])
        self.assertEqual(artifacts["search_mode"], "live")
        self.assertEqual(artifacts["source_database"], "OpenAlex")
        self.assertGreater(artifacts["sources_count"], 0)
        self.assertTrue(artifacts["crossref_requested"])
        self.assertEqual(artifacts["crossref_mode"], "live")
        self.assertTrue(enrichment.is_file())
        self.assertGreaterEqual(artifacts["crossref_attempts"], 1)

    @unittest.skipUnless(
        RUN_OPTIN_TESTS,
        "live scholarly opt-in not enabled (set SAM_RUNNER_RUN_OPTIN_TESTS=1)",
    )
    def test_literature_scan_uses_live_pubmed(self) -> None:
        result = self.run_live_runner_or_skip(
            "run",
            "literature-scan",
            "--topic",
            "hypertension randomized controlled trial",
            "--domain",
            "biomedical",
            "--database",
            "pubmed",
            "--limit",
            "3",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        papers = json.loads(Path(artifacts["papers_json_path"]).read_text(encoding="utf-8"))

        self.assertTrue(eval_result["passed"])
        self.assertEqual(artifacts["search_mode"], "live")
        self.assertEqual(artifacts["source_database"], "PubMed")
        self.assertGreater(artifacts["sources_count"], 0)
        self.assertTrue(any(source.get("pmid") for source in papers["sources"]))

    @unittest.skipUnless(
        RUN_OPTIN_TESTS,
        "live scholarly opt-in not enabled (set SAM_RUNNER_RUN_OPTIN_TESTS=1)",
    )
    def test_literature_scan_uses_live_arxiv(self) -> None:
        result = self.run_live_runner_or_skip(
            "run",
            "literature-scan",
            "--topic",
            "retrieval augmented generation",
            "--domain",
            "computer science",
            "--database",
            "arxiv",
            "--limit",
            "3",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        papers = json.loads(Path(artifacts["papers_json_path"]).read_text(encoding="utf-8"))

        self.assertTrue(eval_result["passed"])
        self.assertEqual(artifacts["search_mode"], "live")
        self.assertEqual(artifacts["source_database"], "arXiv")
        self.assertGreater(artifacts["sources_count"], 0)
        self.assertTrue(any(source.get("arxiv_id") for source in papers["sources"]))

    @unittest.skipUnless(
        RUN_OPTIN_TESTS and bool(SEMANTIC_SCHOLAR_API_KEY),
        "live Semantic Scholar opt-in not enabled (set SAM_RUNNER_RUN_OPTIN_TESTS=1 and SEMANTIC_SCHOLAR_API_KEY)",
    )
    def test_literature_scan_uses_live_semantic_scholar(self) -> None:
        result = self.run_live_runner_or_skip(
            "run",
            "literature-scan",
            "--topic",
            "transformer language models",
            "--domain",
            "computer science",
            "--database",
            "openalex",
            "--limit",
            "3",
            "--enrich-semantic-scholar",
            "--eval",
            "literature-scan",
        )

        eval_result = result.read_json("eval-result.json")
        artifacts = result.read_json("artifacts.json")
        enrichment = Path(artifacts["semantic_scholar_enrichment_path"] or "")

        self.assertTrue(eval_result["passed"])
        self.assertTrue(artifacts["semantic_scholar_requested"])
        self.assertEqual(artifacts["semantic_scholar_mode"], "live")
        self.assertTrue(enrichment.is_file())
        self.assertGreaterEqual(artifacts["semantic_scholar_attempts"], 1)

    @unittest.skipUnless(
        RUN_OPTIN_TESTS and gbrain_available(),
        "gbrain write opt-in not enabled (set SAM_RUNNER_RUN_OPTIN_TESTS=1) or gbrain unavailable",
    )
    def test_gbrain_curator_writes_durable_note(self) -> None:
        slug = f"sam-runner-optin-write-test-{uuid.uuid4().hex[:8]}"
        try:
            result = self.run_runner(
                "run",
                "gbrain-curator",
                "--title",
                "Sam Runner Opt-In Write Test",
                "--slug",
                slug,
                "--tags",
                "sam,regression,opt-in",
                "--content",
                (
                    "# Sam Runner Opt-In Write Test\n\n"
                    "This durable note is created by the opt-in regression suite to verify the "
                    "real gbrain write path end to end. It is safe to delete and contains no "
                    "sensitive material."
                ),
                "--eval",
                "gbrain-curation",
                "--write",
            )

            eval_result = result.read_json("eval-result.json")
            artifacts = result.read_json("artifacts.json")

            self.assertTrue(eval_result["passed"])
            self.assertTrue(artifacts["write_requested"])
            self.assertTrue(artifacts["write_attempted"])
            self.assertTrue(artifacts["write_ok"], msg=(result.run_dir / "gbrain-write.txt").read_text(encoding="utf-8"))
            self.assertFalse(artifacts["sensitive_matches"])

            read_back = subprocess.run(
                [str(gbrain_binary()), "get", slug],
                cwd=str(GBRAIN_REPO),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(read_back.returncode, 0, msg=read_back.stderr)
            self.assertIn("Sam Runner Opt-In Write Test", read_back.stdout)
        finally:
            delete_gbrain_slug(slug)

    @unittest.skipUnless(
        RUN_OPTIN_TESTS and gbrain_available(),
        "approved research-packet GBrain write opt-in not enabled (set SAM_RUNNER_RUN_OPTIN_TESTS=1) or gbrain unavailable",
    )
    def test_research_packet_writes_durable_gbrain_note_when_approved(self) -> None:
        slug = f"sam-runner-packet-write-test-{uuid.uuid4().hex[:8]}"
        try:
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
                "--write",
                "--approve-gbrain-write",
                "--slug",
                slug,
                "--tags",
                "sam,packet,opt-in",
            )

            eval_result = packet.read_json("eval-result.json")
            artifacts = packet.read_json("artifacts.json")
            gbrain_run = Path(artifacts["gbrain_run"] or "")
            gbrain_artifacts = json.loads((gbrain_run / "artifacts.json").read_text(encoding="utf-8"))
            packet_export = Path(artifacts["packet_export_path"]).read_text(encoding="utf-8")

            self.assertTrue(eval_result["passed"])
            self.assertTrue(artifacts["write_requested"])
            self.assertTrue(artifacts["gbrain_write_approved"])
            self.assertTrue(gbrain_run.is_dir())
            self.assertTrue(gbrain_artifacts["write_requested"])
            self.assertTrue(gbrain_artifacts["write_attempted"])
            self.assertTrue(gbrain_artifacts["write_ok"])
            self.assertIn(str(gbrain_run), packet_export)

            read_back = subprocess.run(
                [str(gbrain_binary()), "get", slug],
                cwd=str(GBRAIN_REPO),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(read_back.returncode, 0, msg=read_back.stderr)
            self.assertIn("Research Packet: local-first AI memory systems", read_back.stdout)
        finally:
            delete_gbrain_slug(slug)


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    unittest.main(verbosity=2)
