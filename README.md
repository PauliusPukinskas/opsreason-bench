# OpsReason Bench

**Operational reasoning under explicit constraints.** A compact, reproducible benchmark for testing whether an AI system can follow rules, calculate exact outcomes, recognize missing evidence, and respond appropriately when one input changes.

OpsReason Bench is a standalone research tool. It is not a business application and contains no private product code, customer records, or real operational data.

## What is measured?

| Task | Required reasoning |
|---|---|
| Transport selection | Capacity and arrival deadline before cost optimization |
| Staffing | Integer shift counts, bounds, and deterministic tie-breaking |
| Dependency scheduling | Parallel work and critical path completion |
| Allocation | Budgeted subset selection with prerequisite closure |
| Robust choice | Worst-case output rather than optimistic averages |
| Evidence gating | Distinguish missing evidence from failure; ignore irrelevant missing fields |
| Inventory flow | Ordered arrivals and demand, capacity violation and stockout |
| Routing | Directed paths subject to a separate cost budget |

Version 0.1.0 contains **800 synthetic cases**: 160 development cases and 640 evaluation cases. Every scenario has a counterfactual partner with exactly one top-level input changed; answers sometimes change and sometimes do not. Pair membership is not supplied in the model's actual prompt. There are 146 changed-answer pairs and 174 unchanged-answer pairs in the evaluation split. All 800 reference answers were cross-checked using a separate implementation.

## Quick start (Python 3.10+; no dependencies)

```sh
python opsreason.py generate --out regenerated
python audit_gold.py --data data
python -m unittest discover -s tests -v
```

The fixed public dataset is in `data/`; `data/manifest.json` records split seeds and file SHA-256 checksums. The generator is deterministic under the tested Python 3.12 runtime. You can compare the hashes in the regenerated manifest against the release. No network access, accounts or API keys are needed.

## Evaluate any model

Send **only** the `prompt` string from each line of `data/eval.prompts.jsonl` to the model. Start a fresh context for each case; do not provide the reference answer, pair metadata, or another case's response. Save each response in a JSONL file with its corresponding case ID and parsed answer. Example (illustrative ID, use actual IDs from the prompts file):

```json
{"id":"EXAMPLE-ID","answer":{"decision":"B","value":700,"missing":[]}}
```

If a response is not a valid JSON object, record `{"id":"ACTUAL-ID","answer":null}` rather than silently deleting it. Keep raw completions separately for your own reproducibility. Reject duplicate JSON keys when parsing. Use the same model version, prompting, token budget, reasoning settings and parsing policy for all cases. Never tune on the evaluation gold.

```sh
python opsreason.py score --cases data/eval.prompts.jsonl \
  --gold data/eval.gold.jsonl --predictions predictions.jsonl --out scores.json
```

The benchmark does not call a model or submit batch requests. It works with any provider, local model, human solution, or program that produces the answer schema. **No credits are consumed by the benchmark itself.**

### Scoring

The exact score requires all three fields to match: decision, integer/null value, and missing evidence field set. Missing submissions and schema-invalid responses count as wrong, not exclusions. Duplicate/unknown IDs are rejected. Missing-field order is immaterial. Case decision, value and missing-field accuracy are also reported individually. Family macro accuracy weights the eight families equally.

Pair exact accuracy requires both linked cases correct. Pair change-detection accuracy tests whether the submitted answers changed when the reference changed; it is not itself proof of correctness. Both fields receive the full denominator, including malformed/missing predictions. For missing-evidence cases, the report shows exact and decision-level abstention accuracy, and counts false abstentions.

### Offline controls, not model results

```sh
python opsreason.py baseline --cases data/eval.prompts.jsonl --kind naive --out naive.jsonl
python opsreason.py baseline --cases data/eval.prompts.jsonl --kind oracle --out oracle.jsonl
```

The always-`none` control scored 82/640 (12.8125% exact). The transparent reference solver scored 640/640 by design and validates the evaluator, not AI capability. The separate `audit_gold.py` independently cross-checks each reference answer. Both controls' reproducible scores are in `results/`. No frontier model has been evaluated yet; no external validation or leaderboard claim is made.

## Data and limitations

The public [Hugging Face dataset mirror](https://huggingface.co/datasets/GRyyNz/opsreason-bench) provides separate prompt and reference configurations under CC BY 4.0. Its manifest pins the original v0.1.0 release and records file checksums. The canonical evaluator remains in this repository.

See [DATASET_CARD.md](DATASET_CARD.md) for generation, intended use and limitations. The evaluation split is public, which makes the suite reproducible rather than a secret holdout. The cases are bounded, synthetic and explicitly specified; results do not demonstrate readiness for real business decisions or safety-critical operations. A model can memorize published answers. A serious evaluation should add fresh, privately generated cases, vary problem sizes, report exact model versions and settings, and independently inspect failures.

## Contributions

Start with a failing hand-checked test when changing a solver; document any change to the answer schema or case rule. Regenerate and cross-check the dataset; changed case semantics require a version bump. Keep contributions synthetic. Report inaccuracies using reproducible case IDs and do not attach customer or private records.

## Project stewardship and licensing

Project steward: [MB Praepotens](https://praepotens.com/). This is a separate open-source research project. AI assistance contributed to implementation, documentation and tests; no claim is made that any individual personally authored every line. The release intentionally does not include any B4Math implementation or internal data.

Code license: MIT (see `LICENSE`); dataset and documentation license: CC BY 4.0 (see `DATA-LICENSE.md`), subject to rights held by the project steward. No proprietary assets are included. Cite **MB Praepotens, OpsReason Bench v0.1.0 (2026)** when referencing the dataset.
