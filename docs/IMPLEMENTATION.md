# Implementation plan

1. Write failing unittest fixtures for eight exact solvers and insufficiency, including tie and impossible cases.
2. Implement pure functions solve(family, facts) and generate(split, seed, pairs); produce explicit prompts, paired metadata and gold separately.
3. Test generation determinism, pair separation, uniqueness and answer domain, then implement JSON Lines CLI.
4. Test scoring with correct, wrong, malformed, missing, duplicate and foreign outputs; implement strict validation and metrics. Validate naive/offline oracle.
5. Produce fixed-seed releases and manifest hashes, dataset card, proposed licenses and usage examples; validate clean unpack, all tests and output regeneration byte for byte.
