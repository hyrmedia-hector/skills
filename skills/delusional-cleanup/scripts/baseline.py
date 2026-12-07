#!/usr/bin/env python3
"""Pin and check baseline LOC, historical bug-fix ledgers, and release benchmarks.

  snapshot    record baseline file count and LOC into baseline.json
  check-loc   compare current source LOC against baseline.json and a target ratio
  bugs        mine git history for bug-fix commits into bugs.tsv
  check-bugs  verify every live row in bugs.tsv is classified (and covered with --covered)
  bench-diff  compare before/after benchmark JSON files and print a speedup table
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {
    ".git", ".build", "build", "DerivedData", "node_modules", "dist", "target",
    "vendor", ".venv", "venv", "__pycache__", ".next", ".turbo", "Pods",
}
DEFAULT_EXTS = {
    ".swift", ".ts", ".tsx", ".js", ".jsx", ".py", ".rs", ".go",
    ".java", ".kt", ".c", ".cc", ".cpp", ".h", ".hpp", ".rb", ".cs",
}
BUG_SUBJECT = re.compile(
    r"\b(fix(?:e[ds]|ing)?|bug|crash(?:es|ed|ing)?|race|leak|regress(?:ion|ed)?|"
    r"prevent|avoid|guard|reject|clamp|dedup|stale|collision|overflow|deadlock|revert)\b",
    re.I,
)
BUG_CLASSES = {"property", "ui-only", "infra", "obsolete"}
BUG_FIELDS = ["sha", "date", "status", "class", "test_ref", "files", "subject", "notes"]


def count_tree(root: Path, paths: list[str], exts: set[str]) -> tuple[int, int, dict[str, int]]:
    files = 0
    lines = 0
    per_file: dict[str, int] = {}
    targets = [root / p for p in paths] if paths else [root]
    for target in targets:
        if not target.exists():
            continue
        if target.is_file():
            candidates = [target]
        else:
            candidates = []
            for dp, dns, fns in os.walk(target):
                dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
                for fn in sorted(fns):
                    candidates.append(Path(dp) / fn)
        for path in candidates:
            if exts and path.suffix not in exts:
                continue
            rel = path.relative_to(root).as_posix()
            if rel in per_file:
                continue
            n = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
            per_file[rel] = n
            files += 1
            lines += n
    return files, lines, per_file


def parse_exts(raw: str | None) -> set[str]:
    if not raw:
        return set(DEFAULT_EXTS)
    return {e if e.startswith(".") else "." + e for e in (s.strip() for s in raw.split(",")) if e}


def cmd_snapshot(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    paths = args.paths or []
    exts = parse_exts(args.ext)
    files, lines, _ = count_tree(root, paths, exts)
    if files == 0:
        print("FAIL no matching source files found")
        return 1
    payload = {
        "paths": paths,
        "extensions": sorted(exts),
        "files": files,
        "lines": lines,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Baseline pinned: {lines} lines across {files} files -> {out}")
    return 0


def cmd_check_loc(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    base = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    files, lines, _ = count_tree(root, base.get("paths", []), set(base.get("extensions", [])))
    base_lines = int(base["lines"])
    base_files = int(base["files"])
    limit = math.floor(base_lines * args.target_ratio)
    delta = lines - base_lines
    pct = 100.0 * (base_lines - lines) / base_lines if base_lines else 0.0
    print(f"Files: {base_files} -> {files} ({files - base_files:+d})")
    print(f"Lines: {base_lines} -> {lines} ({delta:+d}, -{pct:.1f}%) | target <= {limit} ({args.target_ratio:.0%})")
    if lines > limit:
        print(f"FAIL {lines - limit} lines above target")
        return 1
    print("OK target met")
    return 0


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True,
    ).stdout


def cmd_bugs(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    paths = args.paths or []
    git_args = ["log", "--no-merges", "--format=%x1e%h%x1f%cs%x1f%s", "--name-only"]
    if paths:
        git_args += ["--", *paths]
    raw = git(root, *git_args)
    rows: list[dict[str, str]] = []
    live_count = 0
    for chunk in raw.split("\x1e"):
        chunk = chunk.strip()
        if not chunk:
            continue
        chunk_lines = chunk.splitlines()
        parts = chunk_lines[0].split("\x1f", 2)
        if len(parts) != 3:
            continue
        sha, date, subject = parts
        if not BUG_SUBJECT.search(subject):
            continue
        touched = [f.strip() for f in chunk_lines[1:] if f.strip()]
        live_files = [f for f in touched if (root / f).exists()]
        status = "live" if live_files else "retired"
        if status == "live":
            live_count += 1
        rows.append({
            "sha": sha,
            "date": date,
            "status": status,
            "class": "" if status == "live" else "obsolete",
            "test_ref": "",
            "files": ",".join((live_files or touched)[:5]),
            "subject": subject.replace("\t", " "),
            "notes": "",
        })
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=BUG_FIELDS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"Mined {len(rows)} bug-fix commits ({live_count} live, {len(rows) - live_count} retired) -> {out}")
    return 0


def check_test_ref(root: Path, ref: str) -> str | None:
    if not ref.strip():
        return "missing test_ref"
    for item in [s.strip() for s in ref.split(",") if s.strip()]:
        if "::" in item:
            rel_path, symbol = item.split("::", 1)
        else:
            rel_path, symbol = item, ""
        p = root / rel_path
        if not p.is_file():
            return f"test file not found: {rel_path}"
        if symbol and symbol not in p.read_text(encoding="utf-8", errors="replace"):
            return f"symbol {symbol!r} not found in {rel_path}"
    return None


def cmd_check_bugs(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    ledger = Path(args.ledger)
    if not ledger.is_file():
        print(f"FAIL ledger not found: {ledger}")
        return 1
    errors: list[str] = []
    live_rows = 0
    covered_rows = 0
    with ledger.open("r", encoding="utf-8", newline="") as f:
        for idx, row in enumerate(csv.DictReader(f, delimiter="\t"), start=2):
            if row.get("status") != "live":
                continue
            live_rows += 1
            cls = (row.get("class") or "").strip()
            sha = (row.get("sha") or f"line {idx}").strip()
            if cls not in BUG_CLASSES:
                errors.append(f"{sha}: class must be one of {sorted(BUG_CLASSES)}, got {cls!r}")
                continue
            if args.covered and cls == "property":
                err = check_test_ref(root, row.get("test_ref") or "")
                if err:
                    errors.append(f"{sha}: {err}")
                else:
                    covered_rows += 1
    for e in errors[:40]:
        print("FAIL " + e)
    if len(errors) > 40:
        print(f"... and {len(errors) - 40} more errors")
    mode = "covered" if args.covered else "classified"
    print(f"Checked {live_rows} live bug rows ({mode}; {covered_rows} property-covered), {len(errors)} errors")
    return 1 if errors else 0


def load_bench(path: Path) -> dict[str, float]:
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = data.get("benchmarks", data) if isinstance(data, dict) else {}
    return {str(k): float(v) for k, v in raw.items()}


def cmd_bench_diff(args: argparse.Namespace) -> int:
    before = load_bench(Path(args.before))
    after = load_bench(Path(args.after))
    missing = sorted(set(before) - set(after))
    if missing:
        print("FAIL missing benchmarks in after file: " + ", ".join(missing))
        return 1
    if not before:
        print("FAIL before benchmark file has no entries")
        return 1
    print("| Benchmark | Before (ms) | After (ms) | Speedup |")
    print("|---|---:|---:|---:|")
    tot_b = 0.0
    tot_a = 0.0
    regressions: list[str] = []
    for name in before:
        b = before[name]
        a = after[name]
        tot_b += b
        tot_a += a
        ratio = b / a if a > 0 else float("inf")
        print(f"| `{name}` | {b:.3f} | {a:.3f} | {ratio:.1f}x |")
        if a > b * (1.0 + args.tolerance):
            regressions.append(f"{name} ({b:.3f} -> {a:.3f} ms)")
    tot_ratio = tot_b / tot_a if tot_a > 0 else float("inf")
    print(f"| **Total** | **{tot_b:.3f}** | **{tot_a:.3f}** | **{tot_ratio:.1f}x** |")
    if regressions and not args.allow_regression:
        print("FAIL benchmark regression: " + ", ".join(regressions))
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Baseline LOC, bug-history ledger, and benchmark tool.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("snapshot", help="Record baseline file count and LOC")
    sp.add_argument("--root", default=".", help="Repository root")
    sp.add_argument("--paths", nargs="*", help="Source directories or files to measure")
    sp.add_argument("--ext", help="Comma-separated file extensions (default: common source code)")
    sp.add_argument("--out", default="baseline.json", help="Output JSON path")
    sp.set_defaults(fn=cmd_snapshot)

    cl = sub.add_parser("check-loc", help="Check current LOC against baseline.json")
    cl.add_argument("baseline", help="Path to baseline.json")
    cl.add_argument("--root", default=".", help="Repository root")
    cl.add_argument("--target-ratio", type=float, default=0.50, help="Max allowed ratio of baseline LOC")
    cl.set_defaults(fn=cmd_check_loc)

    bg = sub.add_parser("bugs", help="Mine git history for bug-fix commits into a TSV ledger")
    bg.add_argument("--root", default=".", help="Repository root")
    bg.add_argument("--paths", nargs="*", help="Limit git log to these paths")
    bg.add_argument("--out", default="bugs.tsv", help="Output TSV path")
    bg.set_defaults(fn=cmd_bugs)

    cb = sub.add_parser("check-bugs", help="Verify bug ledger classification and property-test links")
    cb.add_argument("ledger", help="Path to bugs.tsv")
    cb.add_argument("--root", default=".", help="Repository root")
    cb.add_argument("--classified", action="store_true", help="Check every live row has a class")
    cb.add_argument("--covered", action="store_true", help="Also verify every property row's test_ref exists")
    cb.set_defaults(fn=cmd_check_bugs)

    bd = sub.add_parser("bench-diff", help="Compare before and after benchmark JSON files")
    bd.add_argument("before", help="Before benchmark JSON")
    bd.add_argument("after", help="After benchmark JSON")
    bd.add_argument("--tolerance", type=float, default=0.05, help="Allowed timing noise ratio (default 5%)")
    bd.add_argument("--allow-regression", action="store_true", help="Exit 0 even if a single benchmark regresses")
    bd.set_defaults(fn=cmd_bench_diff)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
