# OpsReason Bench dataset card (v0.1.0)

## Purpose
Measure bounded operational reasoning against exact known outcomes. This initial benchmark complements rather than replaces open-ended model evaluations: no subjective model judge is required, and failure classes can be isolated.

## Provenance
All scenarios and outcomes are synthetic, generated from original rules and deterministic pseudo-random inputs. No scraped documents, identifiable people, real companies' internal records, proprietary software, or model outputs appear in the corpus. AI-assisted implementation and documentation are disclosed. Gold outputs are deterministic program results, not model answers or human annotations.

## Composition
Eight families, each with 20 development and 80 evaluation cases. A pair has two variants from one base scenario; exactly one top-level field changes. The schedule field contains a single task-duration change and all other counterfactuals change one scalar. Evidence cases can contain multiple missing values when both base and variant share a missing field. Pair members are grouped within the split; exact fact records are checked for duplicates across splits. The split design is based on separate fixed seeds, 123 and 456, not on temporal or real-world sampling.

| Split | Cases | Pairs | Changed-gold pairs |
|---|---:|---:|---:|
| Development | 160 | 80 | 36 |
| Evaluation | 640 | 320 | 146 |

The evaluation cases include 44 instances requiring insufficient-evidence output. The other cases include feasible, infeasible and rejected scenarios where relevant.

## File schema
Prompts: id, pair_id, variant (0 or 1), family, facts (structured input), prompt (complete model-facing instructions and facts). Gold: id, answer. Candidate: id, answer. The answer object contains decision (nonempty string), value (integer or null), missing (array of unique field names). The decision interpretation and deterministic tie rules are in each prompt.

## Verification
Gold is computed by the reference solver and separately audited using different algorithmic strategies: critical-path iteration, bitmask prerequisites, permutation path enumeration, cumulative stock balances, and independent field/rank checks. Fixtures independently establish hand-calculated reference cases. This is internal software verification, not an external peer review or a guarantee of absence of bugs.

## Intended use and limitations
This version is a transparent developer diagnostic and evaluation harness. The corpus is unbalanced by outcome in some families; report family-level scores and failure counts. It does not measure language knowledge, legal/financial advice, long-context understanding, actual economic value, real operations, or production reliability. Explicit null values and small discrete choices can be easy for powerful models. Evaluation answers and generators are public; contamination and memorization are possible. Use fresh private seeds and larger cases for stronger held-out testing, keeping parameters and evaluation settings recorded. Do not rank providers on results from different prompts, unreported model settings, or cherry-picked cases. No AI provider scores are included.

## Maintenance
Keep public versioned datasets immutable after release. For corrections, document the affected cases and publish a new benchmark version. Community reports should provide case IDs and exact observed errors, not private records. CC BY 4.0 license on dataset and documentation, MIT on code, to the extent rights are held.
