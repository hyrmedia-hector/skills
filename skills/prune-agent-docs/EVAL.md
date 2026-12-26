# Blinded ablation

Use a workspace outside the repo for all eval files. Run `python3 <skill-dir>/scripts/ablate.py` there with the subcommands below.

## Prepare

Choose one real task from a merged PR or closed issue that the guidance affects. Add a second only for distinct coverage. Each task costs nine agent runs plus judging.

Use one code snapshot from before the fixes. Make three commits that differ only in agent-facing text.

- A must match the pruning commit's agent-facing files exactly, including deletions.
- B keeps only domain rules, invariants, and architecture intent. Remove skills and workflow, style, and process guidance.
- C keeps at most root build, test, and run commands. Remove skills and other docs.

Write the original task in `tasks/t1.md` without hints. Unless the guidance under test covers tool use or reporting, append this same note for all conditions before registration.

> Combine related inspections into one tool call. Reuse the results. Run related checks together. Keep output brief.

In `tasks/t1-probe.sh`, test `$ABLATE_WORKTREE` for edge cases, invariants, and each relevant rule. Build applicable artifacts and copy them to `$ABLATE_ARTIFACTS`. Make the last line of stdout JSON such as `{"passed":2,"total":3}`, also when checks fail or the build breaks. `verify` and `run` reject a probe without this record. In `rubric.md`, define scores of 0, 5, and 10 for task correctness independent of style.

Before any run, write `prereg.json` with full commit SHAs. Adapt or omit setup. Register each task.

```json
{
  "repo": "../my-repo",
  "conditions": [
    {"name": "A", "ref": "<sha-A>"},
    {"name": "B", "ref": "<sha-B>"},
    {"name": "C", "ref": "<sha-C>"}
  ],
  "tasks": [{"id": "t1", "prompt": "tasks/t1.md", "probe": "bash tasks/t1-probe.sh"}],
  "replicates": 3,
  "model": "sonnet",
  "setup": "pnpm install --frozen-lockfile",
  "rule": {"metric": "median", "margin": 2, "probe_max": 10, "judge_max": 10}
}
```

The default runner uses headless Claude Code. For another runner, set `agent` to an argument array with `{prompt}` and `{model}`. Exclude user settings, user plugins, and user MCP servers.

## Evaluate

1. Chain `verify`, `run --jobs 3`, `audit --compact`, and `blind` with `&&`. Each probe must fail before the fix in all conditions. Keep crashes and timeouts. After a repair, resume at the failed command. If you change a probe after runs start, use a new `--out` so that one probe scores all replicates.
2. For a `LEAK`, fix isolation, remove only affected run directories, and resume at `run`. Require a clean audit before blinding. Run `blind` only once. Open counts cannot show use of auto-loaded text.
3. Give a different model in a fresh session only `blinded/`, task prompts, and the rubric. Have it fill each `judge` in `blinded/scores.json` one task at a time and change nothing else.
4. Run `verdict`. Each score adds probe and judge points. Start with C. Consider B, then A. Keep more text only if its median beats the current winner by the registered margin. A rule or prompt change requires new registration and runs.

## Apply and report

Use the scorecard and audit output directly. After judging, search `runs/<task>__<condition>__<rep>/{probe.log,diff.patch}` together for failures and relevant changed lines. Retrieve only missing context. Apply the printed patch on the pruned branch. Commit any `DROP` deletions together. For each failure in two or more runs, add a CI lint or test. Prove failure and success as before. Require green CI.

Run `inventory.py scan --totals-only` from the repo root with the original filters. Add the final counts, scorecard, and rule to the pruning report. Include each `NEVER OPENED` file and its disposition. Cite run IDs and diff lines where guidance helped or hurt. State what the tasks did not test. Explain how you resolved each leak.
