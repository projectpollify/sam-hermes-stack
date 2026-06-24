---
name: literature-scan
description: Use when Sam/Hermes needs to find, tier, and document scholarly or scientific sources for a topic before writing a research brief.
---

# Literature Scan

Use this skill when Shawn wants research grounded in useful and accurate sources, especially peer-reviewed studies or scientific papers when available.

## Runner Command

Live OpenAlex scan:

```bash
sam-runner run literature-scan \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --enrich-semantic-scholar \
  --eval literature-scan
```

Live PubMed scan:

```bash
sam-runner run literature-scan \
  --topic "machine learning clinical decision support" \
  --domain "biomedical" \
  --database pubmed \
  --limit 8 \
  --eval literature-scan
```

Live arXiv scan:

```bash
sam-runner run literature-scan \
  --topic "retrieval augmented generation agents" \
  --domain "computer science" \
  --database arxiv \
  --limit 8 \
  --eval literature-scan
```

Fixture/offline scan:

```bash
sam-runner run literature-scan \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --fixture /path/to/openalex-results.json \
  --eval literature-scan
```

## Outputs

- `source-table.md`
- `papers.json`
- `search-strategy.md`
- `evidence-map.md`
- `excluded-sources.md`
- `crossref-enrichment.json` when `--enrich-crossref` is used
- `semantic-scholar-enrichment.json` when `--enrich-semantic-scholar` is used
- `artifacts.json`
- `eval-result.json`
- `summary.md`

## Source Tiering

Prefer sources in this order:

1. Peer-reviewed scholarly articles and review papers.
2. Primary sources such as official datasets, standards, and technical reports.
3. Preprints, clearly labeled as not peer-reviewed.
4. Secondary sources from reputable institutions.
5. Low-trust sources only when explicitly useful as context.

## Current Connectors

- OpenAlex live lookup is implemented.
- PubMed/NCBI live lookup is implemented for biomedical and health topics.
- arXiv live lookup is implemented for preprints in computer science, math, physics, and related fields.
- Crossref DOI enrichment is implemented as an optional pass.
- Semantic Scholar citation-context enrichment is implemented as an optional pass.
- Local normalized JSON fixtures are supported for testing and offline scans.
- Local Crossref fixtures are supported for deterministic enrichment tests.
- Local Semantic Scholar fixtures are supported for deterministic citation-context tests.

## Rules

- Do not claim the scan is comprehensive.
- Clearly separate peer-reviewed sources from preprints.
- State search limits and database coverage limits.
- Use PubMed for biomedical, clinical, health, and life-science topics.
- Use arXiv when fast-moving preprint discovery matters, especially in AI/computer science.
- For frequent PubMed/NCBI scans, set `SAM_RUNNER_NCBI_EMAIL` in the shell environment.
- For frequent Semantic Scholar scans, set `SEMANTIC_SCHOLAR_API_KEY` in the shell environment.
- Use `research-brief` after the scan to synthesize findings for Shawn.
- Treat Crossref as metadata enrichment, not proof of study quality.
- Treat Semantic Scholar citation counts as context, not proof that a claim is true.
- Treat source quality scores as prioritization aids, not final truth judgments.

## Verification

- `eval-result.json` passed `literature-scan`.
- Source table includes source tiers.
- Source table includes quality scores.
- Search strategy states limitations.
- Crossref enrichment records successes and failures when requested.
- Semantic Scholar enrichment records successes and failures when requested.
- Evidence map includes evidence gaps and next questions.
