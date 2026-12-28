#!/usr/bin/env python3
"""Repo lint: every skill installs cleanly via `pnpm dlx skills` and as a Claude plugin."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def frontmatter(text: str) -> dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    fields = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip().strip("\"'")
    return fields


def main() -> int:
    errors: list[str] = []
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    if [p["name"] for p in market["plugins"]] != [plugin["name"]]:
        errors.append("marketplace.json must list exactly the root plugin by its plugin.json name")
    if any(p.get("source") != "./" for p in market["plugins"]):
        errors.append("marketplace.json plugin source must be './' (the repo root is the plugin)")
    readme = (ROOT / "README.md").read_text()
    skills = sorted(p.parent for p in (ROOT / "skills").glob("*/SKILL.md"))
    if not skills:
        errors.append("no skills/*/SKILL.md found")
    for skill in skills:
        rel = skill.relative_to(ROOT)
        fm = frontmatter((skill / "SKILL.md").read_text())
        if fm.get("name") != skill.name:
            errors.append(f"{rel}/SKILL.md: frontmatter name {fm.get('name')!r} must equal directory {skill.name!r}")
        if not NAME.match(skill.name) or len(skill.name) > 64:
            errors.append(f"{rel}: name must be kebab-case, at most 64 chars")
        desc = fm.get("description", "")
        if not desc or len(desc) > 1024:
            errors.append(f"{rel}/SKILL.md: description must be 1..1024 chars, got {len(desc)}")
        if f"`{skill.name}`" not in readme:
            errors.append(f"README.md must list `{skill.name}`")
        for md in skill.rglob("*.md"):
            for target in LINK.findall(md.read_text()):
                if "://" not in target and not (md.parent / target).exists():
                    errors.append(f"{md.relative_to(ROOT)}: broken link {target}")
        for script in skill.rglob("*.py"):
            try:
                compile(script.read_text(), str(script), "exec")
            except SyntaxError as e:
                errors.append(f"{script.relative_to(ROOT)}: {e}")
    for e in errors:
        print("FAIL " + e)
    print(f"{len(skills)} skills checked, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
