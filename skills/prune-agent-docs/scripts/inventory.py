#!/usr/bin/env python3
"""Inventory agent-facing text and track every claim in a ledger.

  scan   list agent-facing files with sizes and write ledger.tsv, one row per claim
  classify  set classes and check paths for groups of claim IDs
  check  fail until every row is classified (and, with --pruned, until the prose is gone)
"""
from __future__ import annotations

import argparse
import csv
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

# Loaded into context without the agent choosing to open them.
AUTO_LOADED = [
    "CLAUDE.md", "**/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "**/AGENTS.md",
    "GEMINI.md", ".cursorrules", ".windsurfrules", ".github/copilot-instructions.md",
    ".cursor/rules/**", ".github/instructions/**", ".clinerules", ".clinerules/**",
    ".claude/rules/**/*.md",
]
# Skill bodies: the description is always loaded, the body on invocation. Agent skill
# directories count whole (scripts included), so removing a skill is a text-only change.
SKILLS = [
    ".claude/skills/**", ".agents/skills/**", ".cursor/skills/**", ".codex/skills/**",
    "**/skills/**/*.md", ".claude/commands/**/*.md", ".claude/agents/**/*.md",
    ".cursor/commands/**/*.md", ".codex/prompts/**/*.md",
]
# Reached only when a pointer or the agent's own search leads there.
ON_DEMAND = [
    "docs/**/*.md", "doc/**/*.md", "**/ARCHITECTURE*.md", "**/SPEC*.md", "**/spec*/**/*.md",
    "**/adr/**/*.md", "**/decisions/**/*.md", "CONTRIBUTING.md", "**/CONTEXT.md",
    "**/GLOSSARY.md", "**/DESIGN*.md", "**/*.mdc",
]
CLASSES = {"restates", "enforce", "judgment"}
FIELDS = ["id", "path", "line", "loaded", "class", "enforced_by", "claim"]


def compile_globs(patterns: list[str]) -> re.Pattern[str]:
    """Match at any depth and let `**/` match zero directories."""
    if not patterns:
        return re.compile(r"(?!)")  # An empty list matches nothing.
    variants = {
        os.path.normcase(variant)
        for pattern in patterns
        for variant in (pattern, pattern.replace("**/", ""))
    }
    alternatives = "|".join(fnmatch.translate(v) for v in sorted(variants))
    # Share the optional `*/` prefix. Like fnmatch, * also matches slashes and newlines.
    separator = re.escape(os.path.normcase("/"))
    return re.compile(rf"(?s:.*{separator})?(?:{alternatives})")


AUTO_GLOBS = compile_globs(AUTO_LOADED)
SKILL_GLOBS = compile_globs(SKILLS)
ON_DEMAND_GLOBS = compile_globs(ON_DEMAND)


def loaded_kind(path: str) -> str | None:
    path = os.path.normcase(path)
    if AUTO_GLOBS.match(path):
        return "auto"
    if SKILL_GLOBS.match(path):
        return "skill"
    if ON_DEMAND_GLOBS.match(path):
        return "on-demand"
    return None


def list_files(root: Path) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard"],
            cwd=root, capture_output=True, text=True, check=True,
        ).stdout
        return sorted(set(out.splitlines()))
    except (subprocess.CalledProcessError, FileNotFoundError):
        return sorted(
            str(p.relative_to(root)) for p in root.rglob("*")
            if p.is_file() and ".git" not in p.parts and "node_modules" not in p.parts
        )


def agent_files(root: Path, include: list[str], exclude: list[str]) -> list[tuple[str, str]]:
    included = compile_globs(include)
    excluded = compile_globs(exclude)
    found = []
    for path in list_files(root):
        kind = "on-demand" if include and included.match(os.path.normcase(path)) else loaded_kind(path)
        if kind and not excluded.match(os.path.normcase(path)) and (root / path).is_file():
            found.append((path, kind))
    return found


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z`*_\[\"'(])")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def claims(text: str) -> list[tuple[int, str]]:
    """Split markdown into claims: list items, table rows, code blocks, sentences."""
    out: list[tuple[int, str]] = []
    lines = text.splitlines()
    i = 0
    para: list[str] = []
    para_line = 0

    def flush() -> None:
        nonlocal para
        if para:
            for sentence in SENTENCE_END.split(" ".join(para)):
                if normalize(sentence):
                    out.append((para_line, normalize(sentence)))
            para = []

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            flush()
            fence, start, block = stripped[:3], i + 1, [line]
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                block.append(lines[i])
                i += 1
            block.append(lines[i] if i < len(lines) else "")
            out.append((start, normalize("\n".join(block))))
            i += 1
            continue
        if not stripped or stripped.startswith("#") or stripped in {"---", "***"} or re.fullmatch(r"\|?[\s:|-]+\|?", stripped):
            flush()
        elif LIST_ITEM.match(line) or stripped.startswith("|"):
            flush()
            start, item = i + 1, [stripped]
            while (i + 1 < len(lines) and lines[i + 1].strip() and not lines[i + 1].strip().startswith(("#", "|", "```"))
                   and not LIST_ITEM.match(lines[i + 1]) and not stripped.startswith("|")):
                i += 1
                item.append(lines[i].strip())
            out.append((start, normalize(" ".join(item))))
        else:
            if not para:
                para_line = i + 1
            para.append(stripped)
        i += 1
    flush()
    return out


def write_ledger(path: str, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def scan(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    files = agent_files(root, args.include, args.exclude)
    rows, sizes = [], []
    for path, kind in files:
        text = (root / path).read_text(encoding="utf-8", errors="replace")
        size = len(text.encode("utf-8"))
        file_claims = claims(text)
        sizes.append((size, path, kind, len(file_claims)))
        if args.totals_only:
            continue
        if args.compact:
            print(f"{kind} {path}")
        for line, claim in file_claims:
            claim_id = f"c{len(rows) + 1}"
            if args.compact:
                print(f"{claim_id}:{line} {claim}")
            rows.append({"id": claim_id, "path": path, "line": line, "loaded": kind,
                         "class": "", "enforced_by": "", "claim": claim})
    if not args.totals_only:
        write_ledger(args.ledger, rows)
    total = sum(s[0] for s in sizes)
    if args.compact or args.totals_only:
        count = sum(s[3] for s in sizes)
        print(f"files={len(files)} claims={count} bytes={total} ~tokens={total // 4}")
        return 0
    print(f"{'bytes':>8} {'~tokens':>8} {'claims':>6}  {'loaded':<9} path")
    for size, path, kind, n in sorted(sizes, reverse=True):
        print(f"{size:>8} {size // 4:>8} {n:>6}  {kind:<9} {path}")
    print(f"{total:>8} {total // 4:>8} {len(rows):>6}  total     {len(sizes)} files -> {args.ledger}")
    return 0


def classify(args: argparse.Namespace) -> int:
    with open(args.ledger, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        rows = list(reader)
        if reader.fieldnames != FIELDS or any(None in row for row in rows):
            sys.exit("expected a ledger from scan")
    remaining = {row["id"]: row for row in rows}
    groups = [("restates", "", args.restates), ("judgment", "", args.judgment)]
    for path, *ids in args.enforce:
        if not ids:
            sys.exit("--enforce needs a check path followed by claim IDs")
        groups.append(("enforce", path, ids))
    for cls, path, ids in groups:
        for cid in ids:
            row = remaining.pop(cid, None)
            if row is None:
                sys.exit(f"unknown or repeated claim ID: {cid}")
            row["class"], row["enforced_by"] = cls, path
    write_ledger(args.ledger, rows)
    print(f"updated {len(rows) - len(remaining)} of {len(rows)} claims")
    return 0


def check(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    with open(args.ledger, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    problems = []
    # Deleted prose must be gone from every agent-facing file, whatever its list marker.
    paths = {path for path, _ in agent_files(root, args.include, args.exclude)}
    paths |= {r["path"] for r in rows if (root / r["path"]).is_file()}
    current = [normalize(" ".join(LIST_ITEM.sub("", l) for l in
                                  (root / path).read_text(encoding="utf-8", errors="replace").splitlines()))
               for path in sorted(paths)]
    for row in rows:
        cls = (row.get("class") or "").strip()
        where = f"{row['id']} {row['path']}:{row['line']}"
        if cls not in CLASSES:
            problems.append(f"{where}: class must be one of {sorted(CLASSES)}, got {cls!r}")
            continue
        if not args.pruned:
            continue
        if cls == "enforce":
            checks = [c.strip() for c in (row.get("enforced_by") or "").split(",") if c.strip()]
            if not checks:
                problems.append(f"{where}: enforce row needs enforced_by (path of the lint, type, or test)")
            for c in checks:
                if not (root / c.split(":")[0].split("::")[0]).exists():
                    problems.append(f"{where}: enforced_by {c!r} does not exist")
        if cls in {"restates", "enforce"} and any(normalize(LIST_ITEM.sub("", row["claim"])) in text for text in current):
            problems.append(f"{where}: {cls} prose is still in agent-facing text: {row['claim'][:80]!r}")
    counts = {c: sum(1 for r in rows if (r.get("class") or "").strip() == c) for c in sorted(CLASSES)}
    print(f"{len(rows)} claims: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    for p in problems[:50]:
        print("FAIL " + p)
    if len(problems) > 50:
        print(f"... and {len(problems) - 50} more")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="list agent-facing files and write the claim ledger")
    s.add_argument("--root", default=".")
    s.add_argument("--ledger", default="ledger.tsv")
    view = s.add_mutually_exclusive_group()
    view.add_argument("--compact", action="store_true", help="print claims by file as id:line text")
    view.add_argument("--totals-only", action="store_true", help="print totals without writing a ledger")
    s.add_argument("--include", action="append", default=[], help="extra glob to treat as agent-facing")
    s.add_argument("--exclude", action="append", default=[], help="glob to skip")
    group = sub.add_parser("classify", help="update ledger rows by claim ID")
    group.add_argument("ledger")
    group.add_argument("--restates", action="extend", nargs="+", default=[], metavar="ID")
    group.add_argument("--judgment", action="extend", nargs="+", default=[], metavar="ID")
    group.add_argument("--enforce", action="append", nargs="+", default=[], metavar=("PATH", "ID"),
                       help="check path followed by claim IDs, repeat for each check")
    c = sub.add_parser("check", help="verify every claim is classified")
    c.add_argument("ledger", nargs="?", default="ledger.tsv")
    c.add_argument("--root", default=".")
    c.add_argument("--include", action="append", default=[], help="same --include globs given to scan")
    c.add_argument("--exclude", action="append", default=[], help="same --exclude globs given to scan")
    c.add_argument("--pruned", action="store_true",
                   help="also require enforce rows to name an existing check and restates/enforce prose to be deleted")
    args = parser.parse_args(argv)
    return {"scan": scan, "classify": classify, "check": check}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
