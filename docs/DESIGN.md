# OpsReason Bench: design and evaluation protocol

A standalone, model-agnostic benchmark for verifiable operational reasoning under explicit constraints, not a business decision product. It contains only original synthetic scenarios and an offline evaluator. It does not import, expose, or depend on B4Math code, model outputs, or customer data.

Eight task families: transport selection, shift staffing, dependency scheduling, constrained work selection, worst-case resource choice, evidence gating, inventory flow, and budget-constrained routing. Every case is a finite integer problem with deterministic tie rules or an explicit indication that facts are missing. Results are evaluated as structured decisions and integer values, without relying on a language model judge.

Dataset: 10 development pairs and 40 evaluation pairs per family, two cases per pair (800 total). A single constrained input changes per pair; both changed and unchanged correct outcomes are useful. Pair members stay in the same split; master seeds differ. All cases generated via Python standard library. Development and evaluation are both public, so evaluation is a reproducibility suite, not a private holdout or contamination-proof leaderboard.

CLI: generate (separate prompt/gold JSONL and manifest), score (strict JSONL candidate submissions; omitted/invalid cases counted wrong; duplicates and unexpected IDs rejected), baseline (always abstain or exact oracle, for evaluator validation only). No networking, keys, paid API calls, or tracking. Exact scores, field accuracy, family breakdowns, and pair consistency. The dataset limitations are documented and every gold answer is computed by a transparent reference solver. Tests independently verify hand-calculated cases, boundary behavior and regression/mutation checks.

Licensing: MIT for original code; CC BY 4.0 for documentation and synthetic dataset. Attribution: project prepared for MB Praepotens, AI-assisted development transparently disclosed; no personal authorship or external validation claim. 
