---
name: cost-and-perf-wins
description: Find what costs money or makes users wait in a codebase, have a separate agent challenge each idea, and ship each surviving win as its own small PR with before and after numbers. Stop after two rounds in a row find nothing worth shipping.
disable-model-invocation: true
---

# Cost and performance wins

Reduce running costs and waiting time, one small verified change at a time.

## 1. Find candidates

Look for repeated database trips, queries that fetch more than they use, missing caches, oversized payloads, noisy logs, and jobs that run when nothing needs them. Check provider usage and bills where you have access. If you cannot find cost data, ask the owner early.

## 2. Challenge each idea

Before any work starts, have a separate agent try to prove each idea wrong. Build only the ideas that survive.

## 3. One PR per win

Give each win its own subagent and branch. Open a small PR with before and after numbers, ready for review. Follow it until CI is green and review comments are handled.

## 4. Merging

Do not merge any PR without the owner's explicit approval. Changes that touch billing, auth, migrations, or deleting data always wait for that approval.

## 5. Repeat

When ideas run out, ask a fresh subagent how else to cut database trips or cost, and go again. Stop when two rounds in a row find nothing worth shipping.

## Report

List each PR with its measured saving, CI status, and link, and note ideas that were rejected and why.
