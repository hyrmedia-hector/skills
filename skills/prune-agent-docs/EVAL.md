# Ablation eval

The step-3 reference for [`prune-agent-docs`](SKILL.md). The eval answers one question per text set: do agents score measurably higher with it than without it? `scripts/ablate.py` does the mechanics; this file covers the choices a script cannot make.

## Eval workspace

Make a directory **outside** the repo (for example `../<repo>-ablate/`). Agents run in copies of the repo, so anything inside it, committed, is visible to them; prompts, probes, and rubric stay in the workspace. `ablate.py verify` fails if the workspace sits inside the repo.

## Conditions

Pick the tasks first (next section). Build three commits on one code snapshot from **before** every task's fix, each carrying a different set of the pruned text. They differ **only** in agent-facing text:

- `A`: every surviving instruction, skill, rule, and doc.
- `B`: domain-only: the `judgment` rows about what the system is and why (business rules, invariants, architecture intent). Workflow, style, and process text removed; skills removed.
- `C`: a minimal root file (build, test, and run commands at most), zero skills, zero extra docs.

`ablate.py verify` checks that consecutive conditions differ only in agent-facing files, are ordered largest first, and that no probe already passes before an agent runs.

## Tasks

Pick 1 or 2 representative tasks from the repo's real history: a merged PR or closed issue whose before-state you can check out. Prefer tasks that touch the code the text governs; a task the text never bears on measures nothing. For each task write, in the workspace:

- `tasks/<id>.md`: the prompt, as the original issue author would write it. No hints the text under test would supply.
- `tasks/<id>-probe.sh`: automated probe tests run against `$ABLATE_WORKTREE` after the agent finishes. Include **stress tests**: edge cases, the invariant the text describes, and a check per rule the text asserts. Build the artifact if the repo builds one, and copy it to `$ABLATE_ARTIFACTS`. End with one JSON line: `{"passed": <n>, "total": <m>}`.
- `rubric.md`: what the judge scores, 0 to 10, with anchors for 0, 5, and 10. Score the diff against the task, not against style the text prefers.

## Pre-register

Write `prereg.json` in the workspace **before the first run**:

```json
{
  "repo": "../my-repo",
  "conditions": [
    {"name": "A", "ref": "<full commit SHA>"},
    {"name": "B", "ref": "<full commit SHA>"},
    {"name": "C", "ref": "<full commit SHA>"}
  ],
  "tasks": [{"id": "t1", "prompt": "tasks/t1.md", "probe": "bash tasks/t1-probe.sh"}],
  "replicates": 3,
  "model": "sonnet",
  "setup": "pnpm install --frozen-lockfile",
  "rule": {"metric": "median", "margin": 2, "probe_max": 10, "judge_max": 10}
}
```

The rule: each run scores `probe + judge` (0 to 20). Starting from the smallest condition, a larger text set wins only when its median beats the current winner's by at least `margin`. Ties go to less text. Refs are full commit SHAs, so the hash pins the code too. Every run stamps the prereg hash; `verdict` refuses if `prereg.json` changed after the runs.

`agent` overrides the runner argv (`{prompt}` and `{model}` are substituted). The default runs Claude Code headless with user settings, user plugins, and user MCP servers excluded. For another harness, write its isolated headless command.

## Run

```sh
ablate.py verify
ablate.py run --jobs 3
```

Each replicate runs in a fresh, history-free copy of its condition (no branch names, no `git log` to read), in shuffled order so drift over time spreads across conditions. Reruns skip finished replicates. A run that crashed or timed out is a data point; keep it.

## Audit

```sh
ablate.py audit
```

It lists, per text file, how many eligible runs opened it, flags `NEVER OPENED` files, lists skills each run invoked, and reports `LEAK` when plugins, MCP servers, or agents differ between conditions, or anything differs between replicates of one condition. `auto` files sit in the system prompt; their "opened" count is not evidence of use.

**A leak voids the affected runs.** Fix the isolation, delete those run directories, rerun them, and audit again. Proceed only on a clean audit.

## Blind and judge

```sh
ablate.py blind
```

It copies each run's diff, probe result, and artifacts under a random id, scrubs SHAs, refs, and condition names, and writes `blinded/scores.json` with probe scores filled in. The key stays in `runs/key.json`.

Judge with a **different model** from the runner, in a fresh session that sees only `blinded/`, the task prompts, and `rubric.md`. Never show it `runs/`, `prereg.json`, or this repo's text. Give it one task's runs at a time, and fill each `judge` field in `scores.json`.

## Verdict

```sh
ablate.py verdict
```

It checks the prereg hash and the replicate count, prints the scorecard (per-task medians with raw scores, overall median, `WINNER` or `DROP`), and prints the patch command that removes the losing text. The verdict is final for this prereg; changing the rule means a new prereg and new runs.
