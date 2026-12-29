# skills

Agent skills by [@hyrmedia-hector](https://github.com/hyrmedia-hector). Each skill is a folder under [`skills/`](skills) with a `SKILL.md`, so it works with any agent that reads the [Agent Skills](https://agentskills.io) format.

## Install

**Any agent** (Claude Code, Cursor, Codex, OpenCode, and others), with the [`skills` CLI](https://github.com/vercel-labs/skills):

```sh
pnpm dlx skills add hyrmedia-hector/skills                          # pick skills interactively
pnpm dlx skills add hyrmedia-hector/skills --skill prune-agent-docs # one skill
```

**Claude Code plugin**:

```text
/plugin marketplace add hyrmedia-hector/skills
/plugin install hyr-skills@hyrmedia-hector
```

Plugin skills are namespaced: `/hyr-skills:prune-agent-docs`.

## Skills

| Skill | What it does |
|---|---|
| [`delusional-cleanup`](skills/delusional-cleanup/SKILL.md) | Audits a codebase across four verifiable passes: proves implicit invariants with Z3 (fixing every counterexample), accelerates release-mode hot paths, turns historical bug fixes into shrinking property tests, and cuts source LOC in half without regressions. User-invoked: type `/delusional-cleanup`. Needs `python3` (3.9+), `git`, and `z3`. |
| [`prune-agent-docs`](skills/prune-agent-docs/SKILL.md) | Run `/prune-agent-docs` to replace enforceable rules with checks and test the remaining guidance by blinded ablation. Each task uses three conditions, three runs per condition, and a separate judge. The verdict determines which guidance to remove. Requires Python 3.9+ and Git. The default runner uses Claude Code (`claude -p`). |
| [`ci-wins`](skills/ci-wins/SKILL.md) | Makes CI faster and cheaper by parallelizing jobs, removing repeated work, and comparing runner options. Opens one PR per win, labeled "CI Win", with the measured improvement, estimated 30-day savings, and risk. |
| [`compute-wins`](skills/compute-wins/SKILL.md) | Audits past agent sessions for CPU, RAM, and compute bottlenecks, then opens one PR per fix. Each PR description starts with "COMPUTE WINS", and the PRs are ranked by size of win and risk. |
| [`cost-and-perf-wins`](skills/cost-and-perf-wins/SKILL.md) | Finds what costs money or makes users wait, has a separate agent challenge each idea, and ships each surviving win as its own small PR with before and after numbers. |
| [`history-to-evals`](skills/history-to-evals/SKILL.md) | Turns agent failures that recur in past sessions into evals, confirms each case still fails, then iterates on prompts, skills, and tools to raise the score. |
| [`keep-agent-history`](skills/keep-agent-history/SKILL.md) | Checks the local configs of coding agents such as Claude Code, Codex, and Antigravity, and makes sure each keeps session history for at least 6 months. Backs up each config before editing it. |
| [`prune-useless-tests`](skills/prune-useless-tests/SKILL.md) | Measures test time and flakiness, finds the tests that caught real bugs, and removes or trims tests that add no value. Delivers one PR with before and after numbers. |
| [`slop-audit`](skills/slop-audit/SKILL.md) | Audits every source and test file for low-value code that agents tend to add, has a second reviewer challenge each finding, and reports without changing code. |
| [`ten-x-win-hunt`](skills/ten-x-win-hunt/SKILL.md) | Hunts for large performance wins by measuring startup, rendering, network, database, memory, and background work. Each win gets a PR labeled "10WH (10x Win Hunt)", ranked by size of win and risk. |
| [`tool-call-wins`](skills/tool-call-wins/SKILL.md) | Audits past agent sessions for slow tool calls and measures time spent waiting, then opens one PR per speedup. Each PR description starts with "TOOL CALL WINS". |
| [`triage-open-prs-issues`](skills/triage-open-prs-issues/SKILL.md) | Reviews every open PR and issue, proposes which to close as fixed, duplicate, stale, out of scope, or too small, and shows the list for approval. Closes nothing until the owner approves. |

## Credits

- `delusional-cleanup` was inspired by [a post](https://x.com/poteto/status/2126754224843473374) by Lauren Tan ([@poteto](https://x.com/poteto)) on X.
- `prune-agent-docs` started from [a prompt](https://x.com/poteto/status/2128595523787431957) that Lauren Tan ([@poteto](https://x.com/poteto)) posted on X.
- `ci-wins`, `compute-wins`, `cost-and-perf-wins`, `history-to-evals`, `keep-agent-history`, `prune-useless-tests`, `slop-audit`, `ten-x-win-hunt`, `tool-call-wins`, and `triage-open-prs-issues` were adapted from [a thread of prompts](https://x.com/theo/status/2136193752117252340) that Theo ([@theo](https://x.com/theo)) posted on X.

## Develop

```sh
python3 scripts/check_repo.py              # skill frontmatter, links, manifests, README rows
python3 -m unittest discover -s tests      # script tests
claude plugin validate .                   # Claude plugin + marketplace manifests
pnpm dlx skills add . --list                    # skills CLI discovery
```

CI runs all four on every push.
