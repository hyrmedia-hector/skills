---
name: history-to-evals
description: Turn agent failures that recur in past sessions into an eval suite that reproduces them, confirm each case still fails, then iterate on system prompts, skills, and tools to raise the score.
disable-model-invocation: true
---

# History to evals

Use past agent failures to build evals, then use the evals to improve the project's agent setup.

## 1. Collect recurring failures

Read the available agent history for this project across machines and agents. Group failures that happen more than once: wrong tool use, ignored instructions, broken edits, failed builds the agent could not recover from, and repeated misunderstandings of the codebase.

## 2. Build the evals

Turn each group into an eval case in a test environment that is easy to edit. Include everything the agent had in real use: the skills, the tools, the system prompt, and instruction files such as `CLAUDE.md` and `AGENTS.md`. Each case needs a clear pass or fail check, preferably one a script can run.

Run the eval with the same agent the project uses in practice. If the owner has a subscription for that agent, use it directly rather than a separately billed API, unless they say otherwise.

## 3. Confirm the failures reproduce

Run each case and confirm it fails the same way it failed in real use. Drop or rewrite cases that pass or fail for a different reason. Record the baseline score.

## 4. Raise the score

Change one thing at a time in the system prompt, skills, or tools, rerun the suite, and keep a change only if the score goes up without breaking cases that passed. Parallelize runs where the machine allows it. Stop when further changes stop helping.

## Report

Give the baseline and final scores, the cases and what each checks, the changes that helped, and any change that needs the owner's review before it is committed. Open changes on a branch as a PR ready for review, and do not merge without the owner's explicit approval.
