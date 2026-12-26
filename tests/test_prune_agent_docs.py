from __future__ import annotations

import contextlib
import csv
import fnmatch
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills/prune-agent-docs/scripts"
sys.path.insert(0, str(SCRIPTS))
import ablate  # noqa: E402
import inventory  # noqa: E402

GIT_ENV = {**os.environ, **ablate.FIXED_GIT}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, capture_output=True, text=True, check=True).stdout


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args)
    return code, out.getvalue()


class InventoryTest(unittest.TestCase):
    def test_claims_split_items_sentences_and_code(self):
        text = textwrap.dedent("""\
            # Title
            Use pnpm. Never npm.

            - Run `pnpm test`
              before pushing.
            - Keep files small.

            ```sh
            pnpm lint
            ```
            | a | b |
            |---|---|
            | 1 | 2 |
            """)
        got = [c for _, c in inventory.claims(text)]
        self.assertEqual(got, [
            "Use pnpm.", "Never npm.", "- Run `pnpm test` before pushing.", "- Keep files small.",
            "```sh pnpm lint ```", "| a | b |", "| 1 | 2 |",
        ])

    def test_loaded_kinds(self):
        self.assertEqual(inventory.loaded_kind("AGENTS.md"), "auto")
        self.assertEqual(inventory.loaded_kind("pkg/api/CLAUDE.md"), "auto")
        self.assertEqual(inventory.loaded_kind(".cursor/rules/ts.mdc"), "auto")
        self.assertEqual(inventory.loaded_kind(".claude/skills/x/SKILL.md"), "skill")
        self.assertEqual(inventory.loaded_kind("docs/arch/overview.md"), "on-demand")
        self.assertIsNone(inventory.loaded_kind("src/index.ts"))
        self.assertIsNone(inventory.loaded_kind("README.md"))

    def test_globs_match_fnmatch_at_root_and_below(self):
        paths = [
            "AGENTS.md", "pkg/agents.md", "pkg\\AGENTS.md", "AGENTS.md.bak", "a\nb/AGENTS.md",
            "docs/api.md", "pkg/docs/a/b/api.md", "docs/abc.md", "docs/xyz.md",
            "skills/tools.md", "pkg/skills/a/tools.md", "pkg/skills/tools.md",
            "a+b/[draft].txt", "pkg/a+b/[draft].txt", "src/main.ts", "pkg/notdocs/api.md",
        ]
        for patterns in ([], ["AGENTS.md", "docs/**/[!x]??.md"], ["**/skills/**/*.md"], ["a+b/[[]draft].txt"]):
            compiled = inventory.compile_globs(patterns)
            for path in paths:
                with self.subTest(patterns=patterns, path=path):
                    expected = any(
                        fnmatch.fnmatch(path, v) or fnmatch.fnmatch(path, "*/" + v)
                        for pattern in patterns for v in (pattern, pattern.replace("**/", ""))
                    )
                    self.assertEqual(bool(compiled.match(os.path.normcase(path))), expected)

    def test_custom_globs_override_kind_and_exclude_before_writing_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "pkg").mkdir()
            for name in ("AGENTS.md", "pkg/AGENTS.md", "pkg/note1.txt", "pkg/note2.txt", "pkg/other.txt"):
                (root / name).write_text("Run tests.\n")
            ledger = root / "ledger.tsv"
            code, _ = quiet(inventory.main, [
                "scan", "--root", d, "--ledger", str(ledger),
                "--include", "AGENTS.md", "--include", "**/note[12].txt",
                "--exclude", "pkg/AGENTS.md", "--exclude", "note2.*",
            ])
            self.assertEqual(code, 0)
            with ledger.open() as f:
                rows = list(csv.DictReader(f, delimiter="\t"))
            self.assertEqual([(r["id"], r["loaded"], Path(r["path"])) for r in rows], [
                ("c1", "on-demand", Path("AGENTS.md")), ("c2", "on-demand", Path("pkg/note1.txt")),
            ])

    def test_compact_scan_groups_claims_and_preserves_the_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "AGENTS.md").write_text("# Build\nUse pnpm. Run tests.\n")
            (root / "docs").mkdir()
            (root / "docs/api.md").write_text("Keep old clients working.\n")
            ledger = root / "ledger.tsv"
            scan = ["scan", "--root", d, "--ledger", str(ledger)]
            _, table = quiet(inventory.main, scan)
            original = ledger.read_text()
            ledger.unlink()
            code, compact = quiet(inventory.main, [*scan, "--compact"])
            self.assertEqual(code, 0)
            self.assertEqual(ledger.read_text(), original)
            self.assertLess(len(compact), len(table) + len(original))
            self.assertEqual(compact.count("AGENTS.md"), 1)
            self.assertIn("auto AGENTS.md\nc1:2 Use pnpm.\nc2:2 Run tests.", compact)
            self.assertIn("on-demand docs/api.md\nc3:1 Keep old clients working.", compact)

    def test_totals_only_recounts_without_replacing_the_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ledger = root / "ledger.tsv"
            ledger.write_text("classified claims\n")
            (root / "AGENTS.md").write_text("Run tests.\n")
            code, out = quiet(inventory.main, ["scan", "--root", d, "--ledger", str(ledger), "--totals-only"])
            self.assertEqual(code, 0)
            self.assertEqual(out.strip(), "files=1 claims=1 bytes=11 ~tokens=2")
            self.assertEqual(ledger.read_text(), "classified claims\n")

    def test_classify_groups_by_id_without_rewriting_claims(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "AGENTS.md").write_text('Use "pnpm". Ask first. Run lint. Run tests.\n')
            ledger = root / "ledger.tsv"
            quiet(inventory.main, ["scan", "--root", d, "--ledger", str(ledger)])
            classify = ["classify", str(ledger)]
            quiet(inventory.main, [*classify, "--restates", "c1", "--judgment", "c2"])
            self.assertEqual(quiet(inventory.main, ["check", str(ledger), "--root", d])[0], 1)
            quiet(inventory.main, [*classify, "--enforce", "ci.sh", "c3", "c4"])
            with ledger.open() as f:
                rows = list(csv.DictReader(f, delimiter="\t"))
            self.assertEqual(rows[0]["claim"], 'Use "pnpm".')
            self.assertEqual([r["class"] for r in rows], ["restates", "judgment", "enforce", "enforce"])
            self.assertEqual([r["enforced_by"] for r in rows], ["", "", "ci.sh", "ci.sh"])
            self.assertEqual(quiet(inventory.main, ["check", str(ledger), "--root", d])[0], 0)

            saved = ledger.read_bytes()
            for invalid in (["--judgment", "c1", "c9"], ["--restates", "c2", "--judgment", "c2"]):
                with self.assertRaises(SystemExit):
                    quiet(inventory.main, [*classify, *invalid])
                self.assertEqual(ledger.read_bytes(), saved)

    def test_check_gates_classification_then_pruning(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "AGENTS.md").write_text("Use pnpm. Ask before deleting migrations.\n")
            (root / "lint.sh").write_text("#!/bin/sh\n")
            ledger = str(root / "ledger.tsv")
            quiet(inventory.main, ["scan", "--root", d, "--ledger", ledger])
            self.assertEqual(quiet(inventory.main, ["check", ledger, "--root", d])[0], 1)

            rows = Path(ledger).read_text().splitlines()
            rows[1] = rows[1].replace("\tauto\t\t\t", "\tauto\tenforce\tlint.sh\t")
            rows[2] = rows[2].replace("\tauto\t\t\t", "\tauto\tjudgment\t\t")
            Path(ledger).write_text("\n".join(rows) + "\n")
            self.assertEqual(quiet(inventory.main, ["check", ledger, "--root", d])[0], 0)

            code, out = quiet(inventory.main, ["check", ledger, "--root", d, "--pruned"])
            self.assertEqual(code, 1)
            self.assertIn("prose is still in agent-facing text", out)

            (root / "AGENTS.md").write_text("Ask before deleting migrations.\n")
            self.assertEqual(quiet(inventory.main, ["check", ledger, "--root", d, "--pruned"])[0], 0)

            (root / "docs").mkdir()
            (root / "docs/a.md").write_text("Then Use\n")  # claim split across two files is not a match
            (root / "docs/b.md").write_text("pnpm. Done.\n")
            self.assertEqual(quiet(inventory.main, ["check", ledger, "--root", d, "--pruned"])[0], 0)

            (root / "docs/tooling.md").write_text("* Use pnpm.\n")  # moved file, new list marker
            self.assertEqual(quiet(inventory.main, ["check", ledger, "--root", d, "--pruned"])[0], 1)


class PickWinnerTest(unittest.TestCase):
    def test_larger_text_needs_margin(self):
        self.assertEqual(ablate.pick_winner([("A", 14.5), ("B", 14), ("C", 13)], 2), "C")
        self.assertEqual(ablate.pick_winner([("A", 15), ("B", 14), ("C", 13)], 2), "A")
        self.assertEqual(ablate.pick_winner([("A", 15), ("B", 14), ("C", 12)], 2), "B")
        self.assertEqual(ablate.pick_winner([("A", 18), ("B", 14), ("C", 12)], 2), "A")
        self.assertEqual(ablate.pick_winner([("A", 10), ("B", 16), ("C", 12)], 2), "B")


FAKE_AGENT = textwrap.dedent("""\
    import json, os, sys
    print(json.dumps({"type": "system", "subtype": "init", "plugins": [], "mcp_servers": [],
                      "agents": ["general-purpose"], "skills": []}))
    has_doc = os.path.exists("docs/style.md")
    if has_doc:
        print(json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read", "input": {"file_path": os.path.abspath("docs/style.md")}}]}}))
    print(json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Write", "input": {"file_path": os.path.abspath("docs/never.md")}}]}}))
    with open("out.txt", "w") as f:
        f.write("good\\n" if has_doc else "ok\\n")
    os.system("git add -A && git commit -qm solution")
    """)
PROBE = textwrap.dedent("""\
    import json, os
    os.chdir(os.environ["ABLATE_WORKTREE"])
    open(os.path.join(os.environ["ABLATE_ARTIFACTS"], "report.txt"), "w").write("ok")
    text = open("out.txt").read() if os.path.exists("out.txt") else ""
    print(json.dumps({"passed": ["", "ok\\n", "good\\n"].index(text), "total": 2}))
    """)


class AblateEndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo, self.ws = base / "repo", base / "ws"
        self.repo.mkdir()
        self.ws.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "src.txt").write_text("code\n")
        (self.repo / "AGENTS.md").write_text("Run tests.\n")
        (self.repo / "docs").mkdir()
        (self.repo / "docs/style.md").write_text("Write good.\n" * 20)
        (self.repo / "docs/never.md").write_text("Unread.\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "full")
        git(self.repo, "branch", "cond-full")
        git(self.repo, "rm", "-q", "docs/style.md")
        git(self.repo, "commit", "-q", "-m", "min")
        git(self.repo, "branch", "cond-min")
        (self.ws / "agent.py").write_text(FAKE_AGENT)
        (self.ws / "probe.py").write_text(PROBE)
        (self.ws / "t1.md").write_text("Write out.txt\n")
        self.prereg = self.ws / "prereg.json"
        self.prereg.write_text(json.dumps({
            "repo": "../repo",
            "conditions": [{"name": "full", "ref": git(self.repo, "rev-parse", "cond-full").strip()},
                           {"name": "min", "ref": git(self.repo, "rev-parse", "cond-min").strip()}],
            "tasks": [{"id": "t1", "prompt": "t1.md", "probe": f"{sys.executable} probe.py"}],
            "replicates": 3,
            "agent": [sys.executable, str(self.ws / "agent.py"), "{prompt}"],
            "rule": {"metric": "median", "margin": 2},
        }))
        self.runs, self.blinded = str(self.ws / "runs"), str(self.ws / "blinded")
        self.cwd = os.getcwd()

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def ab(self, *args: str):
        return quiet(ablate.main, ["--prereg", str(self.prereg), *args])

    def test_full_pipeline(self):
        os.chdir(self.ws)
        self.runs = "runs"  # relative, as by default; the probe chdirs before writing artifacts
        code, out = self.ab("verify")
        self.assertEqual(code, 0, out)

        code, out = self.ab("run", "--out", self.runs, "--jobs", "2")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("done "), 6)
        self.assertEqual(self.ab("run", "--out", self.runs)[1].count("skip "), 6)

        code, out = self.ab("audit", "--out", self.runs)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"docs/style.md\s+on-demand\s+3/3")
        self.assertRegex(out, r"AGENTS.md\s+auto\s+0/6")
        self.assertRegex(out, r"docs/never.md\s+on-demand\s+0/6\s+NEVER OPENED")
        self.assertIn("+good", (next(Path(self.runs).glob("t1__full__1")) / "diff.patch").read_text())

        report = Path(self.runs) / "audit.json"
        full = report.read_bytes()
        code, compact = self.ab("audit", "--compact", "--out", self.runs)
        self.assertEqual(code, 0, compact)
        self.assertEqual(report.read_bytes(), full)
        self.assertIn("NEVER OPENED docs/never.md", compact)
        self.assertNotIn("docs/style.md", compact)
        self.assertNotIn("AGENTS.md", compact)
        self.assertLess(len(compact), len(out))

        code, out = self.ab("blind", "--out", self.runs, "--blinded", self.blinded)
        self.assertEqual(code, 0)
        scores_path = Path(self.blinded) / "scores.json"
        scores = json.loads(scores_path.read_text())
        blob = "".join(p.read_text() for p in Path(self.blinded).rglob("*") if p.is_file())
        for secret in ("full", "__", *(c["ref"][:7] for c in json.loads(self.prereg.read_text())["conditions"])):
            self.assertNotIn(secret, blob)
        probes = sorted(s["probe"] for s in scores["scores"].values())
        self.assertEqual(probes, [5.0, 5.0, 5.0, 10.0, 10.0, 10.0])

        for s in scores["scores"].values():
            s["judge"] = 5
        scores_path.write_text(json.dumps(scores))
        code, out = self.ab("verdict", "--out", self.runs, "--scores", str(scores_path))
        self.assertEqual(code, 0)
        self.assertRegex(out, r"\| full \| \d+ \| .* \| 15.0 \| WINNER \|")

        for s in scores["scores"].values():
            s["judge"] = 9 if s["probe"] == 5.0 else 5
        scores_path.write_text(json.dumps(scores))
        code, out = self.ab("verdict", "--out", self.runs, "--scores", str(scores_path))
        self.assertIn("| full |", out)
        self.assertIn("DROP extra text", out)
        self.assertIn("docs/style.md", out)
        self.assertIn("| git apply", out)

    def test_verdict_refuses_edited_prereg(self):
        self.ab("run", "--out", self.runs)
        self.ab("blind", "--out", self.runs, "--blinded", self.blinded)
        data = json.loads(self.prereg.read_text())
        data["rule"]["margin"] = 0
        self.prereg.write_text(json.dumps(data))
        with self.assertRaises(SystemExit) as ctx:
            self.ab("verdict", "--out", self.runs, "--scores", str(Path(self.blinded) / "scores.json"))
        self.assertIn("not pre-registered", str(ctx.exception))

    def test_edited_prompt_blocks_resume_and_verdict(self):
        self.ab("run", "--out", self.runs)
        self.ab("blind", "--out", self.runs, "--blinded", self.blinded)
        scores_path = Path(self.blinded) / "scores.json"
        scores = json.loads(scores_path.read_text())
        for s in scores["scores"].values():
            s["judge"] = 5
        scores_path.write_text(json.dumps(scores))
        missing = Path(self.runs) / "t1__min__1"
        shutil.rmtree(missing)
        (self.ws / "t1.md").write_text("Write something else\n")
        for args in (("run", "--out", self.runs), ("verdict", "--out", self.runs, "--scores", str(scores_path))):
            with self.subTest(args[0]):
                with self.assertRaises(SystemExit) as ctx:
                    self.ab(*args)
                self.assertIn("not pre-registered", str(ctx.exception))
                self.assertFalse(missing.exists())

        (self.ws / "t1.md").write_text("Write out.txt\n")
        code, out = self.ab("run", "--out", self.runs)
        self.assertEqual((code, out.count("skip "), out.count("done ")), (0, 5, 1), out)
        self.assertEqual(self.ab("verdict", "--out", self.runs, "--scores", str(scores_path))[0], 0)

    def test_verdict_refuses_edited_probe_points(self):
        self.ab("run", "--out", self.runs)
        self.ab("blind", "--out", self.runs, "--blinded", self.blinded)
        scores_path = Path(self.blinded) / "scores.json"
        scores = json.loads(scores_path.read_text())
        for s in scores["scores"].values():
            s["judge"] = 5
        bid, edited = next((b, s) for b, s in scores["scores"].items() if s["probe"] == 5.0)
        for value in (10, None):
            with self.subTest(value):
                edited["probe"] = value
                scores_path.write_text(json.dumps(scores))
                with self.assertRaises(SystemExit) as ctx:
                    self.ab("verdict", "--out", self.runs, "--scores", str(scores_path))
                self.assertIn(f"{bid}: probe points {value} differ from the recorded run (5.0)", str(ctx.exception))

    def test_prereg_rejects_movable_refs(self):
        data = json.loads(self.prereg.read_text())
        data["conditions"][0]["ref"] = "cond-full"
        self.prereg.write_text(json.dumps(data))
        with self.assertRaises(SystemExit) as ctx:
            self.ab("verify")
        self.assertIn("40-char commit SHA", str(ctx.exception))

    def test_verify_rejects_task_already_solved_in_snapshot(self):
        (self.ws / "probe.py").write_text("print('{\"passed\": 2, \"total\": 2}')\n")
        code, out = self.ab("verify")
        self.assertEqual(code, 1)
        self.assertIn("probe already passes", out)

    def set_probe_output(self, stdout: str, exit_code: int = 0):
        (self.ws / "probe.py").write_text(f"import sys\nsys.stdout.write({stdout!r})\nsys.exit({exit_code})\n")

    def test_verify_rejects_probe_that_cannot_run(self):
        data = json.loads(self.prereg.read_text())
        data["tasks"][0]["probe"] = "ablate-no-such-command"
        self.prereg.write_text(json.dumps(data))
        code, out = self.ab("verify")
        self.assertEqual(code, 1, out)
        self.assertIn("task t1 probe gave no valid result on full (exit 127)", out)

    def test_run_records_only_valid_probe_results(self):
        for i, stdout in enumerate(("", "all good\n", "{\n", "[1, 2]\n", '{"passed": 1}\n', '{"passed": 3, "total": 2}\n',
                       '{"passed": -1, "total": 2}\n', '{"passed": 0, "total": 0}\n',
                       '{"passed": 1.5, "total": 2}\n', '{"passed": true, "total": 2}\n',
                       '{"passed": "1", "total": 2}\n', '{"passed": 1, "total": 2}\nTraceback\n')):
            with self.subTest(stdout):
                runs = str(self.ws / f"runs{i}")
                self.set_probe_output(stdout)
                code, out = self.ab("run", "--out", runs)
                self.assertEqual(code, 1, out)
                self.assertEqual(out.count("probe gave no valid result (exit 0)"), 6, out)
                self.assertEqual(out.count("repair the probe, and run all replicates again with a new --out"), 6, out)
                self.assertEqual(list(Path(runs).glob("*/meta.json")), [])

        self.set_probe_output('checking\n{"passed": 1, "total": 2}\n\n', exit_code=1)
        code, out = self.ab("run", "--out", runs)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("probe=1/2"), 6, out)

    def test_verify_rejects_code_moved_into_skill_dir(self):
        git(self.repo, "checkout", "-q", "cond-min")
        (self.repo / ".claude/skills/x").mkdir(parents=True)
        git(self.repo, "mv", "docs/never.md", "docs/n\u00e9ver.md")  # quoted path, still text-only
        git(self.repo, "mv", "src.txt", ".claude/skills/x/src.txt")
        git(self.repo, "commit", "-qm", "move code")
        data = json.loads(self.prereg.read_text())
        data["conditions"][1]["ref"] = git(self.repo, "rev-parse", "HEAD").strip()
        self.prereg.write_text(json.dumps(data))
        code, out = self.ab("verify")
        self.assertEqual(code, 1)
        self.assertIn("non-text file src.txt", out)
        self.assertEqual(out.count("non-text file"), 1, out)

    def test_verify_rejects_code_differences_and_workspace_in_repo(self):
        git(self.repo, "checkout", "-q", "cond-min")
        (self.repo / "src.txt").write_text("changed\n")
        git(self.repo, "commit", "-qam", "code change")
        data = json.loads(self.prereg.read_text())
        data["conditions"][1]["ref"] = git(self.repo, "rev-parse", "HEAD").strip()
        self.prereg.write_text(json.dumps(data))
        code, out = self.ab("verify")
        self.assertEqual(code, 1)
        self.assertIn("non-text file src.txt", out)

    def test_audit_flags_surface_leak(self):
        self.ab("run", "--out", self.runs)
        t = next(Path(self.runs).glob("t1__min__1")) / "transcript.jsonl"
        lines = t.read_text().splitlines()
        init = json.loads(lines[0])
        init["plugins"] = [{"name": "user-plugin"}]
        t.write_text("\n".join([json.dumps(init), *lines[1:]]) + "\n")
        code, out = self.ab("audit", "--out", self.runs)
        self.assertEqual(code, 1)
        self.assertIn("LEAK", out)
        code, compact = self.ab("audit", "--compact", "--out", self.runs)
        self.assertEqual(code, 1)
        self.assertEqual([line for line in compact.splitlines() if line.startswith("LEAK")],
                         [line for line in out.splitlines() if line.startswith("LEAK")])


if __name__ == "__main__":
    unittest.main()
