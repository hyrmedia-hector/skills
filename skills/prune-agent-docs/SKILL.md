---
name: prune-agent-docs
description: Audit a repo's agent-facing text (AGENTS.md, CLAUDE.md, skills, cursor rules, spec docs), move every enforceable rule into lints, types, and tests, and keep only the prose a blinded ablation eval proves earns its context window.
disable-model-invocation: true
---

# Prune agent docs

Every line of agent-facing text is a claim on the context window. Code, types, lints, and tests are the default home for a rule; prose is the residue that no machine can check. A line of residue stays only when an ablation shows agents do measurably better with it.

Scripts live in `scripts/` beside this file. Run them from the repo root with `python3 <this-skill-dir>/scripts/<script>.py --help` for arguments. Work on a branch; every deletion lands as a commit.

## 1. Inventory

Run `inventory.py scan`. It prints every agent-facing file with bytes, ~tokens, claim count, and load kind (`auto` sits in every context; `skill` loads its description always and its body on invocation; `on-demand` loads only when opened), and writes `ledger.tsv` with one row per claim. Add `--include <glob>` for agent-facing files the scan misses.

Fill the `class` column of every row:

- `restates`: the code, types, config, `package.json` scripts, directory layout, or `--help` already say it.
- `enforce`: a machine can decide pass or fail on it.
- `judgment`: it needs intent, taste, or history that no check sees.

Classify by the claim's _behaviour_, not its wording: "use the logger, not `console.log`" is `enforce` however politely it is phrased.

**Done when** `inventory.py check ledger.tsv` exits 0.

## 2. Enforce, then prune

For each `enforce` row, pick the strongest home that fits, in this order:

1. Structure: an API or type shape that makes the wrong thing unrepresentable.
2. Compiler or type check.
3. Lint rule whose error message names the fix.
4. Test.

Prove each check goes **red** on a real violation (revert to a past mistake from `git log`, or plant one), then green on the fix. Wire it into CI. Write its path in the row's `enforced_by` column. Rows that share a check share the path.

Then delete the prose of every `restates` and `enforce` row. Rewrite each surviving `judgment` row once: positive phrasing, one meaning in one place, a pointer instead of a copy. Shrink root files (`auto` rows) to the residue every task needs; push the rest behind a pointer.

**Done when** `inventory.py check ledger.tsv --pruned` exits 0 (every check exists, no deleted prose remains) and CI is green on the pruning commit.

## 3. Ablate

Read [`EVAL.md`](EVAL.md) and follow it in full. It builds three conditions from the pruned state, pre-registers the prune rule, runs blinded replicates, and audits them.

**Done when** `ablate.py verdict` prints the scorecard.

## 4. Report and delete

Delete the text the verdict marks `DROP` in one commit. Then report, in this order:

- The scorecard table from `ablate.py verdict`, and the prune rule as registered.
- Bytes and ~tokens of agent-facing text: before step 1, after step 2, after this step.
- Files `ablate.py audit` lists as `NEVER OPENED`, and what happened to each.
- Where extra text helped or hurt: name the runs, quote the diff lines, and tie each to the text that caused it.
- Each leak `ablate.py audit` reported and how it was ruled out or rerun.

Every failure mode that recurs in two or more runs becomes a new lint or test, proven red then green as in step 2, never a new line of prose.

**Done when** the `DROP` commit is in, every recurring failure mode has a check in CI, and CI is green.
