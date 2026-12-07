# skills

Agent skills by [@hyrmedia-hector](https://github.com/hyrmedia-hector). Each skill is a folder under [`skills/`](skills) with a `SKILL.md`, so it works with any agent that reads the [Agent Skills](https://agentskills.io) format.

## Install

**Any agent** (Claude Code, Cursor, Codex, OpenCode, and others), with the [`skills` CLI](https://github.com/vercel-labs/skills):

```sh
npx skills add hyrmedia-hector/skills                          # pick skills interactively
npx skills add hyrmedia-hector/skills --skill prune-agent-docs # one skill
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
| [`prune-agent-docs`](skills/prune-agent-docs/SKILL.md) | Audits `AGENTS.md`, `CLAUDE.md`, skills, cursor rules, and spec docs. Moves every enforceable rule into lints, types, and tests, then runs a pre-registered, blinded ablation eval (3 conditions x 3 replicates) and deletes the text that does not earn its context window. User-invoked: type `/prune-agent-docs`. Needs `python3` (3.9+) and `git`; the default eval runner is Claude Code headless (`claude -p`). |

## Credits

- `delusional-cleanup` was inspired by [a post](https://x.com/poteto/status/2126754224843473374) by Lauren Tan ([@poteto](https://x.com/poteto)) on X.
- `prune-agent-docs` started from [a prompt](https://x.com/poteto/status/2128595523787431957) that Lauren Tan ([@poteto](https://x.com/poteto)) posted on X.

## Develop

```sh
python3 scripts/check_repo.py              # skill frontmatter, links, manifests, README rows
python3 -m unittest discover -s tests      # script tests
claude plugin validate .                   # Claude plugin + marketplace manifests
npx skills add . --list                    # skills CLI discovery
```

CI runs all four on every push.
