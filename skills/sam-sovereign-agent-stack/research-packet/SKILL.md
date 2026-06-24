---
name: research-packet
description: Use when Sam/Hermes should produce a complete research packet by running source discovery, a scan-backed brief, and optional durable GBrain curation.
---

# Research Packet

Use this skill when Shawn wants a topic researched as a reusable packet instead of separate one-off artifacts.

## Runner Command

Dry-run packet without GBrain write:

```bash
sam-runner run research-packet \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --enrich-semantic-scholar \
  --pdf \
  --eval research-packet
```

Packet with explicit GBrain write:

```bash
sam-runner run research-packet \
  --topic "local-first AI memory systems" \
  --domain "computer science" \
  --limit 8 \
  --enrich-crossref \
  --enrich-semantic-scholar \
  --eval research-packet \
  --write \
  --approve-gbrain-write
```

## Outputs

- parent `research-packet` run folder
- linked `literature-scan` run folder
- linked `research-brief` run folder
- optional linked `gbrain-curator` run folder when both `--write` and `--approve-gbrain-write` are supplied
- `packet-summary.md`
- `packet-synthesis.md`
- `packet-synthesis.json`
- `packet-export.md`
- `packet-export.pdf` when `--pdf` is supplied
- `gbrain-review.md`
- `artifacts.json`
- `eval-result.json`

## Rules

- Do not write to GBrain unless Shawn explicitly wants durable storage and both `--write` and `--approve-gbrain-write` are supplied.
- Treat `--write` without `--approve-gbrain-write` as a review run: create `gbrain-review.md`, record the skipped write, and leave GBrain unchanged.
- Prefer OpenAlex for broad scholarly topics.
- Prefer PubMed for biomedical, clinical, health, and life-science topics.
- Prefer arXiv for fast-moving AI, computer science, math, and physics preprints.
- Use Crossref and Semantic Scholar enrichment when DOI/PMID citation context matters.
- Use source quality scores to decide what Shawn should read first.
- Treat the packet as an initial research artifact, not a comprehensive systematic review.

## Verification

- `eval-result.json` passed `research-packet`.
- Packet artifacts link to the scan and brief run folders.
- `packet-synthesis.md` includes executive summary, read-first recommendations, claims/evidence table, and evidence gaps.
- `packet-export.md` includes source table, evidence map, and brief content.
- `packet-export.pdf` exists when `--pdf` was requested.
- `gbrain-review.md` exists and names the approval command before durable memory.
- The brief artifacts record the scan run used.
- GBrain write is absent unless both `--write` and `--approve-gbrain-write` were requested.
