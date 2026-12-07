---
name: delusional-cleanup
description: Audit a codebase in four verifiable passes — prove implicit invariants with Z3 and fix every counterexample, accelerate release-mode hot paths, turn historical bug fixes into shrinking property tests, and cut source LOC in half without regressions.
disable-model-invocation: true
---

# Delusional cleanup

Run four coupled engineering passes on a branch and hold every claim to a machine-checked **gate**: the repo's full build, strict lint, and test commands (including platform or UI targets excluded from fast unit runners). Keep scratch ledgers outside the repo (or clean them before committing).

Scripts live in `scripts/` beside this file. Run them from the repo root with `python3 <this-skill-dir>/scripts/<script>.py --help`.

## 1. Pin the baseline

Capture every before-number before touching production code:

1. Run `baseline.py snapshot --paths <src-roots> --out <ws>/baseline.json` to pin source file count and LOC.
2. Run `baseline.py bugs --paths <src-roots> --out <ws>/bugs.tsv` to mine `git log` for bug-fix commits. Classify every `live` row in `bugs.tsv`:
   - `property`: deterministic logic, parser, validator, cache, state machine, or geometry rule testable with generated inputs.
   - `ui-only`: visual layout or platform gesture fix with no pure-logic surface.
   - `infra`: build, CI, signing, dependency, or packaging fix.
   - `obsolete`: code path replaced or deleted in `HEAD`.
3. Read [`BENCHMARK.md`](BENCHMARK.md) (Benchmarking section). Profile hot paths and test setup, add a reproducible release-mode microbenchmark suite, and record before timings in `<ws>/bench-before.json`.

**Done when** `baseline.json` and `bench-before.json` exist, and `baseline.py check-bugs <ws>/bugs.tsv --classified` exits 0.

## 2. Prove implicit invariants

Read [`INVARIANTS.md`](INVARIANTS.md) and enumerate implicit invariants across parsers, validators, caches, naming/convergence, geometry/redaction, persistence, concurrency, and ordering.

Encode every invariant in SMT-LIB2 inside a spec (`invariants.py init` scaffolds the schema) and run `invariants.py run <spec.json>`. For every counterexample:

1. Verify the solver's `sat` **witness** reproduces on the real runtime before treating it as a bug.
2. Fix the bug in place and add `fixed_smt` proving the negation is `unsat`.
3. Mark intentional behavioral boundaries `asymmetry` with their exact `sat` **witness**.

Commit or preserve the executable proof script alongside the repo's tools so CI or contributors can re-run it.

**Done when** `invariants.py run <spec.json>` exits 0 with zero failures and the **gate** passes.

## 3. Accelerate hot paths

Target algorithmic bottlenecks before micro-tuning: superlinear scans and array shifts, repeated regex compilation, per-call encoder/hasher allocations, redundant serialization, and unindexed lookups. Trim redundant fixture setup in tests while keeping every assertion intact.

Re-run the identical release-mode benchmark suite into `<ws>/bench-after.json` and compare with `baseline.py bench-diff <ws>/bench-before.json <ws>/bench-after.json`.

**Done when** `bench-diff` exits 0 with verified release-mode speedups and the **gate** passes.

## 4. Lock bug history into property tests

Read [`BENCHMARK.md`](BENCHMARK.md) (Property testing section). Add a deterministic seeded PRNG with structural shrinking if the repo lacks one, then write property tests covering every `property` row in `bugs.tsv` and every Step 2 **witness**.

Prove each new property goes **red** on a broken input or reverted check before passing on the fix. Fix any new **witness** surfaced by fuzzing in place and add its invariant to Step 2. Record `path::symbol` in each row's `test_ref` column.

**Done when** `baseline.py check-bugs <ws>/bugs.tsv --covered` exits 0 and the **gate** passes with zero skipped tests or known-issue markers.

## 5. Halve the codebase and report

Read [`REDUCE.md`](REDUCE.md) and work down its ladder in checkpointed passes (dead code, shared helpers, cohesive file consolidation, lexer-aware compaction), running the **gate** after each stage until `baseline.py check-loc <ws>/baseline.json --target-ratio 0.50` exits 0.

On the final tree, re-run `invariants.py run`, `baseline.py bench-diff` (fresh release timings), `baseline.py check-loc`, `baseline.py check-bugs --covered`, and the full **gate**. Report exact before/after benchmark tables, LOC and file-count deltas, property-test counts, Z3 proof and **witness** counts, tradeoffs, and every check command's exit status.

**Done when** every check above exits 0 on the final tree.
