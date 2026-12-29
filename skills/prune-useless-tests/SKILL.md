---
name: prune-useless-tests
description: Measure a test suite's time and flakiness, find the tests that have caught real bugs, and remove or trim tests that add no value. Deliver one PR with before and after numbers.
disable-model-invocation: true
---

# Prune useless tests

Remove tests that slow CI down or fail without finding bugs, and keep the ones that catch mistakes.

## 1. Baseline

Record total test time, CI wall time, and how often CI fails for reasons unrelated to the change. Run the full suite 10 times to find flaky tests.

## 2. Find the good tests

Look through CI failures on real PRs and local agent runs from the last 30 days. Mark as good any test that caught a real mistake or prevented a regression.

## 3. Classify the rest

Use small subagents to mark each remaining test keep, trim, or delete. Candidates for deletion: tests that cannot fail, tests that repeat what the type system already guarantees, tests of framework behavior rather than this codebase, and tests that only check a removed feature is still gone. Never delete a test marked good in step 2 without explaining why.

## 4. One PR

Make the changes on a branch and open one PR, ready for review, with before and after numbers for test count, test time, CI wall time, and flaky failures. If CI wall time did not drop, find what is holding it up and fix that in the same PR if it is safe.

Run the full suite and confirm coverage of real behavior did not drop. Do not merge without the owner's explicit approval.

## Report

Give the PR link, the before and after table, the tests removed by category, and any flakes that remain.
