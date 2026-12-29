---
name: compute-wins
description: Audit past agent sessions in a codebase for places where work was limited by CPU, RAM, or available compute, then open one PR per improvement, ranked by size of win and risk. Each PR description starts with "COMPUTE WINS".
disable-model-invocation: true
---

# Compute wins

Find where agents and builds in this codebase ran out of CPU, RAM, or parallel capacity, and fix the causes so more work can run at once.

## 1. Audit the history

Read the available agent session logs for this codebase (Claude Code, Codex, and others), plus CI logs where they exist. Look for:

- Out-of-memory kills, swap thrashing, and machines slowing down under parallel agents.
- Builds, type checks, and test runs that use far more CPU or memory than the work needs.
- Repeated full rebuilds or full test runs where an incremental run would do.
- Agents waiting because too many processes were running, or limits set too low or too high for the machine.
- Watchers, dev servers, and background processes left running after the work finished.

For each finding, record where it happened, how often, and the measured cost (peak memory, CPU time, wall time, or number of blocked runs).

## 2. Propose and check fixes

Turn the findings into fixes in the codebase or the workflow: smaller test fixtures, incremental builds, caching, lower parallelism defaults, shared build outputs, or removing leftover processes. Before building a fix, check that it does not change behavior or hide failures.

## 3. Open PRs

Open one PR per fix, on its own branch, ready for review. Put `COMPUTE WINS` as the first line of each description, then the problem, the fix, and before and after numbers. Rank the PRs by size of win and by risk (high, medium, or low).

Do not merge any PR without the owner's explicit approval. Changes to billing, auth, migrations, or data deletion always wait for that approval.

## Report

List the PRs in rank order with the win size, the risk, and the link. Include findings you did not fix and why.
