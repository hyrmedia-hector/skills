---
name: tool-call-wins
description: Audit past agent sessions for slow tool calls, measure how much time agents spend waiting, and open one PR per speedup, ranked by size of win and risk. Each PR description starts with "TOOL CALL WINS".
disable-model-invocation: true
---

# Tool call wins

Find where agents lose time waiting on tools, and make those calls faster.

## 1. Measure the waiting

Read the available agent session logs for this codebase. For each tool (shell commands, builds, tests, searches, network calls, MCP tools, browser steps), record how many times it was called, the median and total time, and the share of total session time spent waiting on it.

Note calls that were repeated with the same input, calls that could have run in parallel, and calls that returned far more output than the agent used.

## 2. Find the slow parts

For the tools with the most waiting time, find the cause: a slow script, a missing cache, a cold install on every run, a network round trip, polling instead of waiting for an event, or output that is too large. Look for anything that could be about 10x faster, and say what the limit is.

## 3. Open PRs

Fix the causes: cache results, speed up or replace slow scripts, batch or parallelize calls, trim output, or add a faster command for a common task. Open one PR per fix, on its own branch, ready for review. Put `TOOL CALL WINS` as the first line of each description, with before and after timings. Rank the PRs by size of win and by risk (high, medium, or low).

Do not merge any PR without the owner's explicit approval. Changes to billing, auth, migrations, or data deletion always wait for that approval.

## Report

Give the time breakdown by tool, then the PRs in rank order with win size, risk, and link.
