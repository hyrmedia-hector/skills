# Release benchmarks and property testing

Reference for steps 1, 3, and 4 of [`delusional-cleanup`](SKILL.md).

## Release-mode benchmarking

Debug builds distort allocation, bounds-check, and inlining costs by orders of magnitude. Measure optimizations only in release mode (`swift test -c release`, `cargo test --release`, `go test -bench`, production Node/V8).

1. **Select representative hot paths**: target algorithmic bottlenecks first (`O(N^2)` cache scans/shifts, `O(N^2)` name deduplication, linear searches inside per-frame loops, regex compilation in tight loops, repeated serializer/hasher instantiation, unindexed lookups, multi-pass search/filter pipelines).
2. **Pin before-timings first**: commit or save `<ws>/bench-before.json` before changing production code:
   ```json
   {
     "benchmarks": {
       "BoundedLRUCache(cap=2048,ops=20k)": 1096.777,
       "SavedRecordNameConvergence(n=1500)": 104.373
     }
   }
   ```
3. **Measure cleanly**: use a monotonic clock (`ContinuousClock`, `std::time::Instant`, `performance.now`), assert non-trivial output invariants so the compiler keeps the work live, and run realistic input sizes where superlinear complexity dominates setup overhead.
4. **Report honestly**: separate individual hot-path speedups, combined benchmark speedup, and full test-suite wall time. State clearly which paths achieved superlinear (`>100x`) gains and which linear paths remain bounded by native throughput (hashing, JSON encoding, ICU collation).

## Property-based testing

Turn every `property` row in `bugs.tsv` and every Step 2 **witness** into a deterministic property test.

### Minimal harness (when the repo lacks a PBT library)

Build a small test-support module with:

- **Deterministic 64-bit PRNG** (SplitMix64) seeded per property so failures reproduce identically in CI and locally. Print the exact failing seed and trial index on failure.
- **Structural shrinkers** for integers (toward `0`), floats (including `NaN`, `+Inf`, `-Inf`, `-0.0`), strings (length halving + ASCII/Unicode/whitespace simplification), and arrays (prefix/slice/element removal) so every failure reports a minimal **witness**.
- **Edge-case bias**: inject boundary values (`0`, `-1`, `1`, `Int.max`, `""`, whitespace-only, Unicode digits, `NaN`, duplicates) on early trials before uniform random draws.

### High-leverage property shapes

- **Idempotence**: `f(f(x)) == f(x)` (normalization, reconciliation, name convergence, formatting).
- **Order independence**: `f(shuffle(xs)) == f(xs)` (box selection, tag reconciliation, deduplication).
- **Algebraic bounds**: `0 <= result <= limit`, `w >= 1 && h >= 1 && w * h <= maxPixels`, `cache.count <= capacity`.
- **Equivalence to oracle**: optimized fast path (`ASCII` search, binary search, O(1) LRU) matches a simple reference oracle on every generated input.
- **Reflexivity and total order**: `x == x` and antisymmetric transitive sorting even under `NaN`/`Inf` and equal-key tiebreaks.
- **Fail-closed validation**: adversarial inputs (Unicode digits, `../`, null bytes, oversized base64, malformed headers) always fail cleanly without crashing or partially mutating state.
