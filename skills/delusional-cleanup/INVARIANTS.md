# Formal invariants with Z3

Step-2 reference for [`delusional-cleanup`](SKILL.md). `scripts/invariants.py` executes SMT-LIB2 proofs and checks expected solver outcomes; this guide covers what to prove and how to keep encodings fast and sound.

## Where implicit invariants hide

Inspect code paths whose callers silently assume a property the types do not enforce:

- **Caches and stores**: `count <= capacity`, eviction order, positive capacity/byte limits (`>= 1`), duplicate-key handling on load.
- **Naming and convergence**: uniqueness after case/whitespace normalization, idempotence of a second pass, empty/whitespace base fallback colliding with numeric suffixes.
- **Parsers and validators**: ASCII vs Unicode digit classes (`\d` matching Arabic-Indic or fullwidth digits), leading signs or leading zeros (`+1500`, `01500`), path-traversal or delimiter injection, `NaN`/`Inf` in numeric CSV or JSON fields, pre-decode payload size caps.
- **Geometry, bounds, and redaction**: extreme aspect ratios (`2_000_000 x 1`) violating `w * h <= maxPixels` after clamping `w, h >= 1`; order-independent selection across OCR/bounding boxes; overlap tolerances and fail-closed anchors.
- **Key construction and lookup**: string-concatenation keys (`"\(a)-\(b)"`) colliding when `a` or `b` contains the separator; duplicate IDs crashing dictionary builders.
- **Ordering and equality**: `Equatable` reflexivity (`x == x` broken by `NaN`), strict weak ordering (transitivity, tiebreaks), monotonic time/progress indices across bucket boundaries.
- **Cache freshness and retries**: `<` vs `<=` boundary alignment between metadata and callers, checking freshness before reading payload bytes, retry predicates guarding URL identity and auth status codes (such as `401`).
- **Concurrency and state isolation**: stale revision/request tokens rejected on commit, mode switches clearing cross-mode state.

## Spec schema (`invariants.json`)

Each entry under `"invariants"` has `id`, `component`, `claim`, and `kind`:

- `"proven"` (`smt` or `smt_file`): encodes the **negation** of the invariant; `invariants.py run` asserts `unsat`.
- `"counterexample"` (`original_smt` and `fixed_smt`, or `*_file`): asserts `original_smt` returns `sat` with a non-empty `(get-value ...)` or `(get-model)` **witness**, and `fixed_smt` returns `unsat`.
- `"asymmetry"` (`smt` or `smt_file`): documents an intentional behavioral asymmetry; asserts `sat` with its **witness**.

Any solver error or nonzero exit fails the entry. Z3 reports an error for `(get-value ...)` and `(get-model)` after `unsat`, so leave those queries out of `proven` and `fixed_smt` scripts.

## Keeping Z3 fast and sound

- **Avoid nonlinear `div` timeouts**: in `QF_NIA`, replace `(div a b)` with an explicit quotient `q` and remainder `r` constrained by `a = b * q + r` and `0 <= r < b`.
- **Keep string proofs decidable**: in `QF_S`, model forbidden substrings or invalid characters with regex membership (`str.in_re`) and intersection rather than fixed-length quantifier loops.
- **Verify every `sat` witness against the real runtime**: regex and numeric engines differ across platforms (for example, Foundation `$` vs trailing `\n`, PCRE vs ICU `\d`, IEEE-754 rounding). Run a one-line runtime check on every solver **witness** before classifying it as a live bug; discard false positives where the runtime already rejects the input.
- **Keep the entire proof suite sub-second**: set `--timeout 10` (default) and simplify any proof that exceeds 1 second so contributors run it routinely.
