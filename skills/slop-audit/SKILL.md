---
name: slop-audit
description: Audit a codebase for low-value code and tests that agents tend to add, verify each finding with a second reviewer, and report the findings without changing code.
disable-model-invocation: true
---

# Slop audit

Find code that adds weight without value. This skill only reports. Do not change code.

## 1. Build a catalog

Search for real examples of low-value code that language models add to codebases, and write them into a catalog. Include tests that cannot fail, wrappers that do nothing, comments that repeat the code, compatibility code for versions nobody uses, handling for cases that cannot happen, and the same logic written more than once.

## 2. Read everything

Read every source and test file in full and compare it with the catalog. Do not sample. Use subagents to split the files, and keep track of which files each one covered.

## 3. Challenge each finding

Give every finding to a second agent whose job is to show the code is needed. Imports are not the only callers. Check config, entry points, build scripts, dynamic loading, and anything that outside users install or fork.

## 4. Merge duplicates

Merge overlapping findings so each line is counted once.

## Report

Report the types found, where they are (file and line), how many lines could go, the risk of removing each group (high, medium, or low), and any real bugs found along the way. Do not open a PR or delete anything as part of this audit.
