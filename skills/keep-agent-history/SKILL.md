---
name: keep-agent-history
description: Check the local configs of the coding agents on this machine (Claude Code, Codex, Antigravity, and others) and make sure each one keeps session history for at least 6 months. Report what changed and back up every config before editing it.
disable-model-invocation: true
---

# Keep agent history

Later audits of agent history only work if the history still exists. Make sure every coding agent on this machine keeps its session logs for at least 6 months (183 days).

1. Find the installed agents. Look for their config files and history folders, for example `~/.claude/settings.json` and `~/.claude/projects/`, `~/.codex/config.toml` and `~/.codex/sessions/`, and the Antigravity settings. Include any other coding agent that keeps local transcripts.
2. For each agent, find the setting that controls how long history is kept or when it is deleted. If an agent has no such setting, check whether something else deletes the logs, such as a cron job, a cleanup script, or a disk cleaner.
3. Copy each config file to `<file>.bak-<date>` before you change it. Change only the retention setting. Leave every other setting as it is.
4. If an agent cannot keep history for 6 months, or keeps none, say so and suggest a way to archive the logs instead. Do not install tools without asking.
5. Report one row per agent: the config path, the old value, the new value, and whether the change is in place. List any agent you could not check.

Do not delete history, and do not upload it anywhere.
