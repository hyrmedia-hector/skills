#!/usr/bin/env python3
"""Run and verify Z3 SMT-LIB2 invariant proofs and counterexample witnesses.

  init  scaffold an invariants.json template
  run   execute every SMT-LIB2 proof in invariants.json and verify expected outcomes
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VALID_KINDS = {"proven", "counterexample", "asymmetry"}
# (get-value ...) prints "((x 1))"; (get-model) prints "((define-fun ...))" or, in old Z3, "(model (define-fun ...))".
WITNESS = re.compile(r"\(\s*(?:model\s*)?\(")

TEMPLATE = {
    "invariants": [
        {
            "id": "INV-01",
            "component": "BoundedCache",
            "claim": "Cache count never exceeds capacity >= 1",
            "kind": "proven",
            "smt": (
                "(set-logic QF_LIA)\n"
                "(declare-const cap Int)\n"
                "(declare-const count Int)\n"
                "(assert (>= cap 1))\n"
                "(assert (and (>= count 0) (<= count cap)))\n"
                "(assert (> (ite (< count cap) (+ count 1) cap) cap))\n"
                "(check-sat)\n"
            ),
        },
        {
            "id": "INV-02",
            "component": "ClampLimit",
            "claim": "Effective limit stays >= 1 for any requested limit",
            "kind": "counterexample",
            "original_smt": (
                "(set-logic QF_LIA)\n"
                "(declare-const limit Int)\n"
                "(assert (< limit 1))\n"
                "(check-sat)\n"
                "(get-value (limit))\n"
            ),
            "fixed_smt": (
                "(set-logic QF_LIA)\n"
                "(declare-const limit Int)\n"
                "(define-fun eff () Int (ite (< limit 1) 1 limit))\n"
                "(assert (< eff 1))\n"
                "(check-sat)\n"
            ),
        },
    ]
}


def find_z3(explicit: str | None) -> str | None:
    if explicit:
        return explicit if Path(explicit).is_file() or shutil.which(explicit) else None
    env = os.environ.get("Z3_BIN")
    if env and (Path(env).is_file() or shutil.which(env)):
        return env
    found = shutil.which("z3")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/z3", "/usr/local/bin/z3", "/usr/bin/z3"):
        if Path(candidate).is_file():
            return candidate
    return None


def solve(z3_bin: str, smt: str, timeout: int) -> tuple[str, str]:
    try:
        proc = subprocess.run(
            [z3_bin, "-in", f"-T:{timeout}"],
            input=smt,
            capture_output=True,
            text=True,
            timeout=timeout + 2,
        )
    except subprocess.TimeoutExpired:
        return "timeout", ""
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    lines = [line.strip() for line in out.splitlines() if line.strip() and not line.strip().startswith(";")]
    if proc.returncode != 0 or any(line.startswith("(error") for line in lines):
        return "error", " ".join([f"exit {proc.returncode}:", *lines, err]).strip()
    if not lines:
        return "error", err or "empty solver output"
    return lines[0], " ".join(lines[1:])


def load_smt(spec_dir: Path, entry: dict, key: str) -> str:
    val = entry.get(key)
    if val:
        return str(val)
    file_key = f"{key}_file"
    if entry.get(file_key):
        return (spec_dir / entry[file_key]).read_text(encoding="utf-8")
    return ""


def cmd_init(args: argparse.Namespace) -> int:
    out = Path(args.out)
    if out.exists() and not args.force:
        print(f"FAIL {out} already exists (pass --force to overwrite)")
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(TEMPLATE, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote starter invariant spec -> {out}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve()
    if not spec_path.is_file():
        print(f"FAIL spec not found: {spec_path}")
        return 1
    z3_bin = find_z3(args.z3)
    if not z3_bin:
        print("FAIL z3 binary not found (install z3 or pass --z3 /path/to/z3)")
        return 1
    data = json.loads(spec_path.read_text(encoding="utf-8"))
    entries = data.get("invariants", [])
    if not entries:
        print("FAIL no invariants listed in spec")
        return 1

    counts = {"proven": 0, "counterexample": 0, "asymmetry": 0, "failed": 0}
    spec_dir = spec_path.parent
    for entry in entries:
        inv_id = str(entry.get("id", "?"))
        comp = str(entry.get("component", "?"))
        claim = str(entry.get("claim", ""))
        kind = str(entry.get("kind", ""))
        if kind not in VALID_KINDS:
            print(f"[{inv_id:<7}] FAIL (invalid kind {kind!r}) | {comp:<24} | {claim}")
            counts["failed"] += 1
            continue

        if kind == "proven":
            smt = load_smt(spec_dir, entry, "smt")
            status, detail = solve(z3_bin, smt, args.timeout)
            if status == "unsat":
                print(f"[{inv_id:<7}] PROVEN (unsat)             | {comp:<24} | {claim}")
                counts["proven"] += 1
            else:
                print(f"[{inv_id:<7}] FAIL (expected unsat, got {status}) | {comp:<24} | {claim}")
                if detail:
                    print(f"          Detail: {detail}")
                counts["failed"] += 1

        elif kind == "counterexample":
            orig_smt = load_smt(spec_dir, entry, "original_smt")
            fix_smt = load_smt(spec_dir, entry, "fixed_smt")
            orig_status, witness = solve(z3_bin, orig_smt, args.timeout)
            fix_status, fix_detail = solve(z3_bin, fix_smt, args.timeout)
            has_witness = orig_status == "sat" and bool(WITNESS.search(witness))
            if has_witness and fix_status == "unsat":
                print(f"[{inv_id:<7}] CE FOUND -> FIX PROVEN     | {comp:<24} | {claim}")
                print(f"          Witness: {witness}")
                counts["counterexample"] += 1
            else:
                print(
                    f"[{inv_id:<7}] FAIL (orig={orig_status}, witness={has_witness}, fix={fix_status})"
                    f" | {comp:<24} | {claim}"
                )
                for detail in filter(None, (witness, fix_detail)):
                    print(f"          Detail: {detail}")
                counts["failed"] += 1

        elif kind == "asymmetry":
            smt = load_smt(spec_dir, entry, "smt")
            status, witness = solve(z3_bin, smt, args.timeout)
            if status == "sat" and WITNESS.search(witness):
                print(f"[{inv_id:<7}] DOCUMENTED ASYMMETRY (sat) | {comp:<24} | {claim}")
                print(f"          Witness: {witness}")
                counts["asymmetry"] += 1
            else:
                print(f"[{inv_id:<7}] FAIL (expected sat+witness, got {status}) | {comp:<24} | {claim}")
                if witness:
                    print(f"          Detail: {witness}")
                counts["failed"] += 1

    print("=" * 96)
    print(
        f"Summary: {len(entries)} invariants checked | {counts['proven']} proven as-is | "
        f"{counts['counterexample']} counterexamples fixed & proven | "
        f"{counts['asymmetry']} documented asymmetries | {counts['failed']} failures"
    )
    return 1 if counts["failed"] else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Z3 SMT-LIB2 invariant verifier.")
    sub = p.add_subparsers(dest="cmd", required=True)

    si = sub.add_parser("init", help="Write a starter invariants.json file")
    si.add_argument("--out", default="invariants.json", help="Output JSON path")
    si.add_argument("--force", action="store_true", help="Overwrite existing file")
    si.set_defaults(fn=cmd_init)

    sr = sub.add_parser("run", help="Verify all invariants in a JSON spec with Z3")
    sr.add_argument("spec", help="Path to invariants.json")
    sr.add_argument("--z3", help="Explicit path to z3 executable")
    sr.add_argument("--timeout", type=int, default=10, help="Per-proof solver timeout in seconds")
    sr.set_defaults(fn=cmd_run)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
