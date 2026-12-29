---
name: triage-open-prs-issues
description: Review every open PR and issue in a repo, propose which ones to close as fixed, duplicate, stale, out of scope, or too small, and show the list for approval. Nothing is closed until the owner approves.
disable-model-invocation: true
---

# Triage open PRs and issues

Help the owner close open PRs and issues that no longer matter, without losing anything important.

## 1. Review everything

Review every open issue and PR in the repo. Split the work across subagents, and limit how many run at once so the machine does not run out of CPU or RAM.

Each reviewer reads the whole PR or issue and checks it against the current code, recent commits, and previously closed items. Propose closing an item if it is fixed, a duplicate, stale, out of scope, or too small to matter. Leave alone anything a maintainer touched in the last 7 days.

## 2. Ask for approval

Do not close anything yet. Show the owner:

- The totals: how many items were reviewed, and how many are proposed for closing, by reason.
- 20 examples, including the ones you are least sure about.
- 3 sample closing comments.

Wait for the owner's approval. Close only the items they approve.

## 3. Close approved items

Right before closing each approved item, check it again for new activity, and skip it if something changed. Leave a short comment with the reason, saying it was closed by an automated review and will be reopened if that was wrong. Keep GitHub API calls low to stay within rate limits, for example by batching reads and avoiding repeated fetches of the same item.

## Report

Give the counts closed and skipped, and list the remaining open items the owner should look at first.
