---
name: ci-wins
description: Make CI faster and cheaper by parallelizing jobs, removing wasted work, and comparing runner options. Open one PR per win, labeled "CI Win", with the measured improvement, 30-day savings, and risk, ranked by size of win and risk.
disable-model-invocation: true
---

# CI wins

Make CI at least 2x faster, and aim for 4x.

## 1. Measure

Record the current wall time of each workflow and job, how often each runs, and the current CI cost if billing data is available.

## 2. Find wins

Look for jobs that can run in parallel, steps that repeat work, missing caches, installs that can be skipped, and tests that can be split across runners. Look at repositories with fast CI for ideas, such as [T3 Code](https://github.com/pingdotgg/t3code).

If the project uses standard GitHub-hosted runners or another slow option, compare faster runner providers and report the expected speed and cost. Do not switch providers or change billing without the owner's approval.

## 3. Open PRs

Open one PR per win, ready for review. Put `CI Win` as the first line of each description, and near the top state:

1. The immediate improvement, for example `2m31s -> 1m54s (25% reduction)`.
2. The estimated time and cost savings over 30 days, based on the measured run count.
3. The risk of merging: high, medium, or low.

## 4. Merging

Do not merge any PR without the owner's explicit approval, including low-risk ones. If there are enough wins, ask the owner whether they want to allow merging the low-risk ones.

## Report

Rank the PRs by size of win and risk, with high-win, low-risk PRs first, and include each link.
