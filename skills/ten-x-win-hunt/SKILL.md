---
name: ten-x-win-hunt
description: Hunt for large performance wins in an app by assuming one is there and measuring everywhere it could be. Each confirmed win gets its own branch and a PR with before and after numbers, labeled "10WH (10x Win Hunt)", and the PRs are ranked by size of win and risk.
disable-model-invocation: true
---

# 10x win hunt

Work on the assumption that a performance win of 10x or more is hiding in the runtime, and look for it.

## 1. Measure first

Measure how the app behaves today before proposing anything. Cover startup, rendering, network, database, memory, and background work. Use subagents to cover these areas in parallel. A claim without a measurement is not a finding.

## 2. Build and measure each win

Give each promising win its own agent and worktree. Build the fix on its own branch and measure before and after with the same method. Also test bad conditions: very large accounts or data sets, slow networks, old or low-end devices, and dropped connections.

## 3. Open PRs

Open a PR for each win that holds up, ready for review. Put `10WH (10x Win Hunt)` as the first line of each description, with the before and after numbers and the conditions tested. Keep a running ranking of the PRs by size of win and by risk (high, medium, or low).

## 4. Keep hunting

If the hunt stalls after finding some wins, keep looking for larger ones instead of stopping. For any PR that is not low risk, have the agent that owns it reduce the risk where it can. The goal is as many low-risk, high-win PRs as possible.

Do not merge any PR without the owner's explicit approval. Changes to billing, auth, migrations, or data deletion always wait for that approval.

## Report

List the PRs in rank order with the measured win, the risk, and the link, plus the areas searched that had no win.
