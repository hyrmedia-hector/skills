---
name: prune-agent-docs
description: Prune AGENTS.md, CLAUDE.md, skills, editor rules, and specs. Replace enforceable rules with checks and test the remaining guidance by blinded ablation.
disable-model-invocation: true
---

# Prune agent docs

Work on a branch. Run `python3 <skill-dir>/scripts/inventory.py` from the repo root with the arguments below. Keep the ledger outside the repo.

1. Run `scan --compact --ledger <tsv>`. Add `--include <glob>` for missed files. Reuse the same filters throughout. Save large outputs and read them in batches.
2. Use the grouped claims (`id:line`) to set `class` by ID in the ledger. Read source only as needed. Classify by behavior.
   - `restates` repeats code, config, layout, or help.
   - `enforce` has a machine-checkable rule.
   - `judgment` needs intent, taste, or history.
3. Require `check <tsv>` to pass. For each `enforce` rule, prefer an API constraint, then a type check, lint with a fix message, or test. Prove failure on a violation and success on the fix. Run the check in CI. Record its path in each applicable `enforced_by` cell.
4. Delete `restates` and covered `enforce` prose. Keep each `judgment` once in positive terms. Link to task-specific guidance from auto-loaded files. Require `check <tsv> --pruned` and green CI on the pruning commit.
5. Run `scan --totals-only`. Always report bytes and estimated tokens before and after pruning, checks added, and any enforcement gaps.
6. Follow [EVAL.md](EVAL.md) to run the required blinded ablation and apply the verdict. If blocked, keep the remaining guidance and report the evaluation as incomplete.
