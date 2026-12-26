from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills/delusional-cleanup/scripts"
sys.path.insert(0, str(SCRIPTS))
import baseline  # noqa: E402
import invariants  # noqa: E402

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, env=GIT_ENV, capture_output=True, text=True, check=True,
    ).stdout


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args)
    return code, out.getvalue()


class BaselineLocTest(unittest.TestCase):
    def test_snapshot_and_check_loc_enforce_target_ratio(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "src").mkdir()
            (root / "src/app.py").write_text("\n".join(f"x{i} = {i}" for i in range(100)) + "\n")
            (root / "build").mkdir()
            (root / "build/ignored.py").write_text("ignored = 1\n" * 50)
            snap = str(root / "baseline.json")

            code, out = quiet(baseline.main, ["snapshot", "--root", d, "--paths", "src", "--out", snap])
            self.assertEqual(code, 0, out)
            self.assertIn("100 lines across 1 files", out)

            # Still 100 lines -> fails 50% target
            code, out = quiet(baseline.main, ["check-loc", snap, "--root", d, "--target-ratio", "0.50"])
            self.assertEqual(code, 1, out)
            self.assertIn("50 lines above target", out)

            # Cut to 50 lines -> passes 50% target
            (root / "src/app.py").write_text("\n".join(f"x{i} = {i}" for i in range(50)) + "\n")
            code, out = quiet(baseline.main, ["check-loc", snap, "--root", d, "--target-ratio", "0.50"])
            self.assertEqual(code, 0, out)
            self.assertIn("-50.0%", out)


class BugLedgerTest(unittest.TestCase):
    def test_mine_classify_and_verify_property_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            git(root, "init", "-q", "-b", "main")

            (root / "src/live.py").write_text("def parse(x): return x\n")
            (root / "src/old.py").write_text("def dead(): pass\n")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "Initial import")

            (root / "src/live.py").write_text("def parse(x): return x.strip()\n")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "Fix whitespace collision in parse")

            (root / "src/old.py").write_text("def dead(): return 1\n")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "Fix crash in legacy helper")

            git(root, "rm", "-q", "src/old.py")
            git(root, "commit", "-q", "-m", "Remove legacy helper")

            ledger = root / "bugs.tsv"
            code, out = quiet(baseline.main, ["bugs", "--root", d, "--paths", "src", "--out", str(ledger)])
            self.assertEqual(code, 0, out)
            self.assertIn("1 live, 1 retired", out)

            # Unclassified live row fails --classified
            code, _ = quiet(baseline.main, ["check-bugs", str(ledger), "--root", d, "--classified"])
            self.assertEqual(code, 1)

            # Classify live row as property without test_ref -> passes --classified, fails --covered
            rows = ledger.read_text().splitlines()
            updated = []
            for r in rows:
                if "\tlive\t\t" in r:
                    r = r.replace("\tlive\t\t\t", "\tlive\tproperty\t\t", 1)
                updated.append(r)
            ledger.write_text("\n".join(updated) + "\n")
            self.assertEqual(quiet(baseline.main, ["check-bugs", str(ledger), "--root", d, "--classified"])[0], 0)
            self.assertEqual(quiet(baseline.main, ["check-bugs", str(ledger), "--root", d, "--covered"])[0], 1)

            # Point to an existing test file and symbol -> passes --covered
            (root / "tests/test_props.py").write_text("def test_parse_idempotent(): pass\n")
            ledger.write_text(
                ledger.read_text().replace(
                    "\tlive\tproperty\t\t",
                    "\tlive\tproperty\ttests/test_props.py::test_parse_idempotent\t",
                )
            )
            code, out = quiet(baseline.main, ["check-bugs", str(ledger), "--root", d, "--covered"])
            self.assertEqual(code, 0, out)
            self.assertIn("1 property-covered", out)

            # Missing symbol fails --covered
            ledger.write_text(ledger.read_text().replace("test_parse_idempotent", "nonexistent_fn"))
            code, out = quiet(baseline.main, ["check-bugs", str(ledger), "--root", d, "--covered"])
            self.assertEqual(code, 1, out)
            self.assertIn("not found", out)


class BenchDiffTest(unittest.TestCase):
    def test_bench_diff_reports_speedup_and_catches_regression(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            before = root / "before.json"
            after = root / "after.json"
            before.write_text(json.dumps({"benchmarks": {"lru": 1000.0, "search": 100.0}}))
            after.write_text(json.dumps({"benchmarks": {"lru": 10.0, "search": 10.0}}))

            code, out = quiet(baseline.main, ["bench-diff", str(before), str(after)])
            self.assertEqual(code, 0, out)
            self.assertIn("100.0x", out)
            self.assertIn("**55.0x**", out)

            # Regression fails by default, passes with --allow-regression
            after.write_text(json.dumps({"benchmarks": {"lru": 10.0, "search": 150.0}}))
            code, out = quiet(baseline.main, ["bench-diff", str(before), str(after)])
            self.assertEqual(code, 1, out)
            self.assertIn("regression", out)
            code, _ = quiet(baseline.main, ["bench-diff", str(before), str(after), "--allow-regression"])
            self.assertEqual(code, 0)


FAKE_Z3 = textwrap.dedent("""\
    #!/usr/bin/env python3
    import sys
    smt = sys.stdin.read()
    if "FORCE_UNSAT" in smt:
        print("unsat")
    elif "FORCE_SAT_NO_WITNESS" in smt:
        print("sat")
    elif "FORCE_SAT_THEN_ERROR" in smt:
        print("sat")
        print('(error "line 4 column 13: unknown constant y")')
        sys.exit(0 if "EXIT_ZERO" in smt else 1)
    elif "FORCE_SAT_THEN_CRASH" in smt:
        print("sat")
        print("((x 42))")
        sys.exit(139)
    elif "FORCE_SAT_UNSUPPORTED" in smt:
        print("sat")
        print("unsupported")
    elif "FORCE_SAT_EMPTY_MODEL" in smt:
        print("sat")
        print("(")
        print(")")
    elif "FORCE_SAT_MODEL" in smt:
        print("sat")
        print("(")
        print("  ;; universe for A:")
        print("  (define-fun x () Int")
        print("    42)")
        print(")")
    elif "FORCE_SAT" in smt:
        print("sat")
        print("((x 42))")
    elif "FORCE_UNKNOWN" in smt:
        print("unknown")
    else:
        print("unsat")
    """)


class InvariantsRunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.z3 = self.root / "fake-z3"
        self.z3.write_text(FAKE_Z3)
        self.z3.chmod(self.z3.stat().st_mode | stat.S_IXUSR)

    def tearDown(self):
        self.tmp.cleanup()

    def test_init_and_run_all_kinds(self):
        spec = self.root / "invariants.json"
        code, _ = quiet(invariants.main, ["init", "--out", str(spec)])
        self.assertEqual(code, 0)
        self.assertTrue(spec.is_file())
        # Refuses overwrite without --force
        self.assertEqual(quiet(invariants.main, ["init", "--out", str(spec)])[0], 1)

        spec.write_text(json.dumps({
            "invariants": [
                {"id": "INV-01", "component": "Cache", "claim": "bounded", "kind": "proven", "smt": "; FORCE_UNSAT\n"},
                {
                    "id": "INV-02", "component": "Clamp", "claim": "limit >= 1", "kind": "counterexample",
                    "original_smt": "; FORCE_SAT\n", "fixed_smt": "; FORCE_UNSAT\n",
                },
                {"id": "INV-03", "component": "Band", "claim": "boundary", "kind": "asymmetry", "smt": "; FORCE_SAT\n"},
            ]
        }))
        code, out = quiet(invariants.main, ["run", str(spec), "--z3", str(self.z3)])
        self.assertEqual(code, 0, out)
        self.assertIn("1 proven as-is | 1 counterexamples fixed & proven | 1 documented asymmetries | 0 failures", out)
        self.assertIn("Witness: ((x 42))", out)

    def test_run_fails_on_unfixed_counterexample_or_missing_witness(self):
        spec = self.root / "bad.json"
        spec.write_text(json.dumps({
            "invariants": [
                {
                    "id": "INV-01", "component": "Broken", "claim": "fix still sat", "kind": "counterexample",
                    "original_smt": "; FORCE_SAT\n", "fixed_smt": "; FORCE_SAT\n",
                },
                {
                    "id": "INV-02", "component": "NoWitness", "claim": "missing get-value", "kind": "counterexample",
                    "original_smt": "; FORCE_SAT_NO_WITNESS\n", "fixed_smt": "; FORCE_UNSAT\n",
                },
                {"id": "INV-03", "component": "Stalled", "claim": "unknown", "kind": "proven", "smt": "; FORCE_UNKNOWN\n"},
            ]
        }))
        code, out = quiet(invariants.main, ["run", str(spec), "--z3", str(self.z3)])
        self.assertEqual(code, 1, out)
        self.assertIn("3 failures", out)

    def run_witness(self, marker: str) -> tuple[int, str]:
        spec = self.root / "witness.json"
        spec.write_text(json.dumps({
            "invariants": [
                {"id": "INV-01", "component": "Band", "claim": "boundary", "kind": "asymmetry", "smt": f"; {marker}\n"},
                {
                    "id": "INV-02", "component": "Clamp", "claim": "limit >= 1", "kind": "counterexample",
                    "original_smt": f"; {marker}\n", "fixed_smt": "; FORCE_UNSAT\n",
                },
            ]
        }))
        return quiet(invariants.main, ["run", str(spec), "--z3", str(self.z3)])

    def test_run_rejects_solver_output_that_is_not_a_witness(self):
        for marker in ("FORCE_SAT_THEN_ERROR", "FORCE_SAT_THEN_ERROR EXIT_ZERO", "FORCE_SAT_THEN_CRASH",
                       "FORCE_SAT_UNSUPPORTED", "FORCE_SAT_EMPTY_MODEL"):
            with self.subTest(marker):
                code, out = self.run_witness(marker)
                self.assertEqual(code, 1, out)
                self.assertIn("2 failures", out)
        self.assertEqual(self.run_witness("FORCE_SAT_THEN_ERROR")[1].count("unknown constant y"), 2)

    def test_run_accepts_a_model_as_witness(self):
        code, out = self.run_witness("FORCE_SAT_MODEL")
        self.assertEqual(code, 0, out)
        self.assertIn("(define-fun x () Int 42)", out)


if __name__ == "__main__":
    unittest.main()
