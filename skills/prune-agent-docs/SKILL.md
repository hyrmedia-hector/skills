---
name: prune-agent-docs
description: Prune AGENTS.md, CLAUDE.md, skills, editor rules, and specs. Replace enforceable rules with checks and test the remaining guidance by blinded ablation.
disable-model-invocation: true
---

# Prune agent docs

Work on a branch. Run `python3 <skill-dir>/scripts/inventory.py` from the repo root. Keep the ledger outside the repo.

Batch related reads in one tool call. Chain dependent checks with `&&`. Reuse their output. Run the scripts directly. Inspect source or raw data only to diagnose a specific problem.

1. Run `scan --compact --ledger <tsv>`. Add `--include <glob>` for missed files. Reuse the same filters throughout. Save large outputs and read them in batches.
2. Classify by behavior from the scan (`id:line`). Update the ledger without printing it. For example, `classify <tsv> --restates c1 --judgment c2 c3 --enforce lint.py,tests/api.py c4`. Omit unused flags. List each ID once per call. Repeat `--enforce` for different groups.
   - `restates` repeats code, config, layout, or help.
   - `enforce` has a machine-checkable rule.
   - `judgment` needs intent, taste, or history.
3. Require `check <tsv>` to pass. For each `enforce` rule, prefer an API constraint, then a type check, lint with a fix message, or test. Prove failure on a violation and success on the fix. Run the check in CI. Update its path with `classify` if it changed.
4. Delete `restates` and covered `enforce` prose. Keep each `judgment` once in positive terms. Link to task-specific guidance from auto-loaded files. Require `check <tsv> --pruned` and green CI on the pruning commit.
5. Run `scan --totals-only`. Always report bytes and estimated tokens before and after pruning, checks added, and any enforcement gaps.
6. Follow [EVAL.md](EVAL.md) to run the required blinded ablation and apply the verdict. If blocked, keep the remaining guidance and report the evaluation as incomplete.
