#!/usr/bin/env python3
"""Blinded ablation eval for agent-facing text. Every subcommand reads prereg.json.

  verify  conditions differ only in agent-facing text, ordered largest first
  run     run every missing replicate (task x condition x rep) in a fresh, history-free copy
  audit   which text files each run opened, which skills it invoked, and init-surface leaks
  blind   copy diffs and probe results under random ids; write scores.json for the judge
  verdict apply the pre-registered prune rule to the filled scores.json
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inventory import loaded_kind  # noqa: E402

DEFAULT_AGENT = [
    "claude", "-p", "{prompt}", "--model", "{model}", "--output-format", "stream-json", "--verbose",
    "--setting-sources", "project,local", "--strict-mcp-config", "--no-session-persistence",
    "--permission-mode", "bypassPermissions",
]
FIXED_GIT = {
    "GIT_AUTHOR_NAME": "ablate", "GIT_AUTHOR_EMAIL": "ablate@localhost",
    "GIT_COMMITTER_NAME": "ablate", "GIT_COMMITTER_EMAIL": "ablate@localhost",
    "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z",
}
SHA = re.compile(r"\b[0-9a-f]{7,40}\b")
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}


class Prereg:
    def __init__(self, path: str):
        self.path = Path(path).resolve()
        self.dir = self.path.parent
        raw = self.path.read_bytes()
        data = json.loads(raw)
        self.repo = (self.dir / data.get("repo", ".")).resolve()
        self.conditions: list[dict] = data["conditions"]
        self.tasks: list[dict] = data["tasks"]
        self.prompts = {t["id"]: (self.dir / t["prompt"]).read_text(encoding="utf-8") for t in self.tasks}
        self.sha256 = hashlib.sha256(raw + json.dumps(self.prompts).encode()).hexdigest()
        self.replicates: int = int(data.get("replicates", 3))
        self.model: str = data.get("model", "sonnet")
        self.agent: list[str] = data.get("agent", DEFAULT_AGENT)
        self.setup: str | None = data.get("setup")
        self.timeout: int = int(data.get("timeout_seconds", 1800))
        self.margin: float = float(data["rule"]["margin"])
        self.judge_max: float = float(data["rule"].get("judge_max", 10))
        self.probe_max: float = float(data["rule"].get("probe_max", 10))
        names = [c["name"] for c in self.conditions]
        if len(set(names)) != len(names) or len(names) < 2:
            sys.exit("prereg: need at least two uniquely named conditions")
        if not all(FULL_SHA.match(c["ref"]) for c in self.conditions):
            sys.exit("prereg: each condition ref must be a full 40-char commit SHA, so the hash pins the code")
        if data["rule"].get("metric", "median") != "median":
            sys.exit("prereg: only rule.metric=median is supported")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, check=True).stdout

    def require_unchanged(self, recorded: set) -> None:
        """Every recorded digest must match the current prereg.json and prompts."""
        stale = sorted(recorded - {self.sha256}, key=str)
        if stale:
            sys.exit(f"prereg.json or a task prompt changed after runs started (hash {self.sha256[:12]} vs "
                     f"{[str(s)[:12] for s in stale]}); the result is not pre-registered. "
                     "Restore the registered files, or use a new --out directory")


def text_bytes(p: Prereg, ref: str) -> dict[str, int]:
    files = {}
    for path in p.git("ls-tree", "-r", "--name-only", ref).splitlines():
        if loaded_kind(path):
            files[path] = int(p.git("cat-file", "-s", f"{ref}:{path}"))
    return files


def materialize(p: Prereg, ref: str, env: dict) -> Path:
    """Fresh, history-free copy of ref: no branch names, no SHAs, no log to read."""
    work = Path(tempfile.mkdtemp(prefix="ablate-")) / "repo"
    work.mkdir()
    archive = subprocess.run(["git", "archive", ref], cwd=p.repo, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x"], cwd=work, input=archive, check=True)
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "init"]):
        subprocess.run(["git", *args], cwd=work, env=env, check=True, capture_output=True)
    if p.setup:
        subprocess.run(p.setup, shell=True, cwd=work, env=env, check=True, capture_output=True)
    return work


def parse_probe(stdout: str) -> dict | None:
    """The last nonblank stdout line must be {"passed": int, "total": int} with 0 <= passed <= total and total > 0."""
    try:
        record = json.loads(stdout.rstrip().rpartition("\n")[2])
        passed, total = record["passed"], record["total"]
    except (ValueError, KeyError, TypeError):
        return None
    if type(passed) is not int or type(total) is not int or total < 1 or not 0 <= passed <= total:
        return None
    return {"passed": passed, "total": total}


def run_probe(p: Prereg, task: dict, work: Path, artifacts: Path, env: dict) -> tuple[dict | None, int, str]:
    artifacts = artifacts.resolve()
    artifacts.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(task["probe"], shell=True, cwd=p.dir, capture_output=True, text=True,
                         env={**env, "ABLATE_WORKTREE": str(work), "ABLATE_ARTIFACTS": str(artifacts)},
                         timeout=p.timeout)
    return parse_probe(res.stdout), res.returncode, res.stdout + res.stderr


def cmd_verify(p: Prereg, _args: argparse.Namespace) -> int:
    problems = []
    sizes = []
    refs = [c["ref"] for c in p.conditions]
    for c in p.conditions:
        sizes.append(sum(text_bytes(p, c["ref"]).values()))
        print(f"{c['name']:<6} {c['ref']:<24} {p.git('rev-parse', c['ref']).strip()[:12]}  {sizes[-1]:>8} text bytes")
    for a, b in zip(refs, refs[1:]):
        for path in filter(None, p.git("diff", "--name-only", "--no-renames", "-z", a, b).split("\0")):
            if not loaded_kind(path):
                problems.append(f"{a}..{b} changes non-text file {path}")
    for (a, sa), (b, sb) in zip(zip(refs, sizes), zip(refs[1:], sizes[1:])):
        if sa <= sb:
            problems.append(f"conditions must be ordered largest text first: {a} ({sa}) <= {b} ({sb})")
    if p.dir == p.repo or p.repo in p.dir.parents:
        problems.append(f"{p.dir} is inside the repo; keep prereg, prompts, and probes where agents cannot read them")
    env = {**os.environ, **FIXED_GIT}
    for t in p.tasks:
        for c in p.conditions if t.get("probe") else []:
            work = materialize(p, c["ref"], env)
            probe, probe_exit, log = run_probe(p, t, work, work.parent / "artifacts", env)
            shutil.rmtree(work.parent, ignore_errors=True)
            if probe is None:
                problems.append(f"task {t['id']} probe gave no valid result on {c['name']} (exit {probe_exit}); "
                                f"its last stdout line must be the JSON record: {log.strip()[-300:]}")
            elif probe["passed"] == probe["total"]:
                problems.append(f"task {t['id']} probe already passes on {c['name']} before any agent runs; "
                                "build conditions on a snapshot from before the task's fix")
    for msg in problems:
        print("FAIL " + msg)
    if not problems:
        print(f"OK registration sha256 {p.sha256} (prereg.json and task prompts)")
    return 1 if problems else 0


def run_one(p: Prereg, task: dict, cond: dict, rep: int, out: Path) -> tuple[bool, str]:
    run_dir = out / f"{task['id']}__{cond['name']}__{rep}"
    if (run_dir / "meta.json").exists():
        return True, f"skip {run_dir.name}"
    shutil.rmtree(run_dir, ignore_errors=True)  # an unfinished attempt must not leave artifacts for the judge
    run_dir.mkdir(parents=True)
    env = {**os.environ, **FIXED_GIT}
    work = materialize(p, cond["ref"], env)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, text=True, check=True).stdout.strip()
    argv = [a.replace("{prompt}", p.prompts[task["id"]]).replace("{model}", p.model) for a in p.agent]
    started = time.time()
    with open(run_dir / "transcript.jsonl", "w") as so, open(run_dir / "stderr.txt", "w") as se:
        try:
            code = subprocess.run(argv, cwd=work, stdin=subprocess.DEVNULL, stdout=so, stderr=se,
                                  timeout=p.timeout, env=env).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
    seconds = round(time.time() - started, 1)
    subprocess.run(["git", "add", "-A"], cwd=work, env=env, check=True)
    diff = subprocess.run(["git", "diff", "--cached", base], cwd=work, capture_output=True, text=True).stdout
    (run_dir / "diff.patch").write_text(diff)
    artifacts = run_dir / "artifacts"
    artifacts.mkdir(exist_ok=True)
    probe, probe_exit = {"passed": 0, "total": 1}, None
    if task.get("probe"):
        probe, probe_exit, log = run_probe(p, task, work, artifacts, env)
        (run_dir / "probe.log").write_text(log)
        if probe is None:
            shutil.rmtree(work.parent, ignore_errors=True)
            return False, (f"FAIL {run_dir.name} probe gave no valid result (exit {probe_exit}); "
                           f"see {run_dir / 'probe.log'}, repair the probe, "
                           "and run all replicates again with a new --out")
    (run_dir / "probe.json").write_text(json.dumps({**probe, "exit": probe_exit}))
    meta = {"task": task["id"], "condition": cond["name"], "ref": cond["ref"], "rep": rep,
            "ref_sha": p.git("rev-parse", cond["ref"]).strip(), "prereg_sha256": p.sha256,
            "agent_exit": code, "seconds": seconds}
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    shutil.rmtree(work.parent, ignore_errors=True)
    return True, f"done {run_dir.name} exit={code} probe={probe['passed']}/{probe['total']} {seconds}s"


def cmd_run(p: Prereg, args: argparse.Namespace) -> int:
    out = Path(args.out)
    p.require_unchanged({m["prereg_sha256"] for _, m in load_runs(out)})
    jobs = [(t, c, r) for t in p.tasks for c in p.conditions for r in range(1, p.replicates + 1)]
    random.Random(p.sha256).shuffle(jobs)  # interleave conditions so drift over time hits all equally
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        complete = True
        for ok, line in pool.map(lambda j: run_one(p, *j, out), jobs):
            complete = complete and ok
            print(line, flush=True)
    return 0 if complete else 1


def load_runs(out: Path) -> list[tuple[Path, dict]]:
    return [(m.parent, json.loads(m.read_text())) for m in sorted(out.glob("*/meta.json"))]


def transcript_events(path: Path) -> list[dict]:
    events = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    return events


def tool_uses(events: list[dict]) -> list[dict]:
    uses = []
    for e in events:
        content = (e.get("message") or {}).get("content") if e.get("type") == "assistant" else None
        for item in content or []:
            if isinstance(item, dict) and item.get("type") == "tool_use":
                uses.append(item)
    return uses


def cmd_audit(p: Prereg, args: argparse.Namespace) -> int:
    out = Path(args.out)
    runs = load_runs(out)
    largest, smallest = p.conditions[0]["ref"], p.conditions[-1]["ref"]
    under_test = sorted(set(p.git("diff", "--name-only", smallest, largest).splitlines()) |
                        {f for f in text_bytes(p, smallest)})
    present = {c["name"]: set(text_bytes(p, c["ref"])) for c in p.conditions}
    surfaces: dict[str, dict[str, set]] = {}
    report = {"runs": {}, "files": {}, "leaks": []}
    for run_dir, meta in runs:
        events = transcript_events(run_dir / "transcript.jsonl")
        uses = tool_uses(events)
        haystack = json.dumps([u.get("input") for u in uses if u.get("name") not in WRITE_TOOLS]) if uses else (run_dir / "transcript.jsonl").read_text(errors="replace")
        opened = sorted(f for f in under_test if f in haystack)
        skills = sorted({u["input"].get("skill", "") for u in uses if u.get("name") == "Skill"} - {""})
        init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
        surface = {
            "plugins": sorted(x.get("name", str(x)) if isinstance(x, dict) else str(x) for x in init.get("plugins", [])),
            "mcp_servers": sorted(x.get("name", str(x)) if isinstance(x, dict) else str(x) for x in init.get("mcp_servers", [])),
            "agents": sorted(init.get("agents", [])),
            "skills": sorted(init.get("skills", [])),
        }
        cond = meta["condition"]
        for key, vals in surface.items():
            surfaces.setdefault(cond, {}).setdefault(key, set()).add(tuple(vals))
        report["runs"][run_dir.name] = {"opened": opened, "skills_invoked": skills, "surface": surface}
    for cond, keys in surfaces.items():
        for key, variants in keys.items():
            if len(variants) > 1:
                report["leaks"].append(f"{cond}: {key} differs between replicates of the same condition")
    names = list(surfaces)
    for key in ("plugins", "mcp_servers", "agents"):
        values = {n: surfaces[n][key] for n in names if key in surfaces[n]}
        if len({frozenset(v) for v in values.values()}) > 1:
            report["leaks"].append(f"{key} differ between conditions: " +
                                   "; ".join(f"{n}={sorted(v)}" for n, v in values.items()))
    if args.compact:
        print(f"{len(runs)} runs, {len(under_test)} files, {len(report['leaks'])} leaks. Details in {out / 'audit.json'}")
    else:
        print(f"{'file':<48} {'loaded':<9} opened-in (runs of conditions that contain it)")
    for f in under_test:
        holders = [m["condition"] for _, m in runs if f in present[m["condition"]]]
        hits = sum(1 for d, m in runs if f in present[m["condition"]] and f in report["runs"][d.name]["opened"])
        report["files"][f] = {"loaded": loaded_kind(f), "opened": hits, "eligible_runs": len(holders)}
        unopened = hits == 0 and loaded_kind(f) != "auto"
        if not args.compact:
            flag = "  NEVER OPENED" if unopened else ""
            print(f"{f:<48} {loaded_kind(f) or '-':<9} {hits}/{len(holders)}{flag}")
        elif unopened:
            print(f"NEVER OPENED {f}")
    for d, _m in runs:
        r = report["runs"][d.name]
        if not args.compact and r["skills_invoked"]:
            print(f"{d.name}: invoked {', '.join(r['skills_invoked'])}")
    for leak in report["leaks"]:
        print("LEAK " + leak)
    (out / "audit.json").write_text(json.dumps(report, indent=2))
    return 1 if report["leaks"] else 0


def scrub(text: str, secrets_to_strip: list[str]) -> str:
    for s in sorted(secrets_to_strip, key=len, reverse=True):
        if s:
            text = text.replace(s, "<redacted>")
    return SHA.sub("<sha>", text)


def probe_points(p: Prereg, run_dir: Path) -> float:
    probe = json.loads((run_dir / "probe.json").read_text())
    return round(p.probe_max * probe["passed"] / probe["total"], 2)


def cmd_blind(p: Prereg, args: argparse.Namespace) -> int:
    out, blinded = Path(args.out), Path(args.blinded)
    if blinded.exists() and any(blinded.iterdir()):
        sys.exit(f"{blinded} is not empty; blind once per prereg")
    runs = load_runs(out)
    if not runs:
        sys.exit(f"no runs in {out}")
    strip = [c["name"] for c in p.conditions if len(c["name"]) > 2] + [c["ref"] for c in p.conditions]
    strip += [m["ref_sha"] for _, m in runs] + [d.name for d, _ in runs]
    key, scores = {}, {}
    for run_dir, meta in sorted(runs, key=lambda _: secrets.randbits(32)):
        bid = "r" + secrets.token_hex(3)
        dest = blinded / meta["task"] / bid
        dest.mkdir(parents=True)
        (dest / "diff.patch").write_text(scrub((run_dir / "diff.patch").read_text(errors="replace"), strip))
        probe = json.loads((run_dir / "probe.json").read_text())
        (dest / "probe.json").write_text(json.dumps({"passed": probe["passed"], "total": probe["total"]}))
        if (run_dir / "artifacts").is_dir():
            shutil.copytree(run_dir / "artifacts", dest / "artifacts")
            for f in (dest / "artifacts").rglob("*"):
                try:
                    f.is_file() and f.write_text(scrub(f.read_text(encoding="utf-8"), strip))
                except UnicodeDecodeError:
                    pass  # binary artifact: judged as built
        key[bid] = run_dir.name
        scores[bid] = {"task": meta["task"], "probe": probe_points(p, run_dir), "judge": None}
    (out / "key.json").write_text(json.dumps(key, indent=2))
    (blinded / "scores.json").write_text(json.dumps({"prereg_sha256": p.sha256, "judge_max": p.judge_max,
                                                     "scores": scores}, indent=2))
    print(f"blinded {len(key)} runs into {blinded}; key at {out / 'key.json'} (keep it from the judge)")
    return 0


def pick_winner(medians: list[tuple[str, float]], margin: float) -> str:
    """medians ordered largest text first. Larger text survives only by beating the current pick by margin."""
    winner, best = medians[-1]
    for name, score in reversed(medians[:-1]):
        if score - best >= margin:
            winner, best = name, score
    return winner


def cmd_verdict(p: Prereg, args: argparse.Namespace) -> int:
    out = Path(args.out)
    key = json.loads((out / "key.json").read_text())
    data = json.loads(Path(args.scores).read_text())
    metas = {d.name: m for d, m in load_runs(out)}
    p.require_unchanged({m["prereg_sha256"] for m in metas.values()} | {data.get("prereg_sha256")})
    totals: dict[str, dict[str, list[float]]] = {}
    for bid, s in data["scores"].items():
        if s.get("judge") is None:
            sys.exit(f"{bid}: judge score missing")
        if not 0 <= float(s["judge"]) <= p.judge_max:
            sys.exit(f"{bid}: judge score {s['judge']} outside 0..{p.judge_max}")
        points = probe_points(p, out / key[bid])
        if s.get("probe") != points:
            sys.exit(f"{bid}: probe points {s.get('probe')} differ from the recorded run ({points}); "
                     "restore them, the judge may fill only judge")
        m = metas[key[bid]]
        totals.setdefault(m["condition"], {}).setdefault(m["task"], []).append(points + float(s["judge"]))
    for c in p.conditions:
        for t in p.tasks:
            n = len(totals.get(c["name"], {}).get(t["id"], []))
            if n != p.replicates:
                sys.exit(f"{c['name']}/{t['id']}: {n} scored runs, prereg requires {p.replicates}")
    medians = [(c["name"], statistics.median([x for xs in totals[c["name"]].values() for x in xs]))
               for c in p.conditions]
    winner = pick_winner(medians, p.margin)
    print(f"| condition | text bytes | " + " | ".join(t["id"] for t in p.tasks) + " | median | verdict |")
    print("|---|---:|" + "---:|" * len(p.tasks) + "---:|---|")
    keep = False
    for (name, med), c in zip(medians, p.conditions):
        keep = keep or name == winner
        per_task = " | ".join(f"{statistics.median(totals[name][t['id']]):.1f} ({', '.join(f'{x:.1f}' for x in totals[name][t['id']])})"
                              for t in p.tasks)
        size = sum(text_bytes(p, c["ref"]).values())
        verdict = "WINNER" if name == winner else ("keep (subset of winner)" if keep else "DROP extra text")
        print(f"| {name} | {size} | {per_task} | {med:.1f} | {verdict} |")
    print(f"\nrule: larger text set kept only if its median beats the smaller winner by >= {p.margin}")
    win_ref = next(c["ref"] for c in p.conditions if c["name"] == winner)
    largest = p.conditions[0]["ref"]
    drop = p.git("diff", "--stat", largest, win_ref).strip()
    print(f"winner: {winner}. Text in {p.conditions[0]['name']} that fails the rule:\n{drop or '(none)'}")
    if drop:
        print(f"apply on the pruned branch: git diff --binary --no-textconv {largest} {win_ref} | git apply")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prereg", default="prereg.json")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify")
    r = sub.add_parser("run")
    r.add_argument("--out", default="runs")
    r.add_argument("--jobs", type=int, default=3)
    a = sub.add_parser("audit")
    a.add_argument("--out", default="runs")
    a.add_argument("--compact", action="store_true", help="print only totals, unopened files, and leaks")
    b = sub.add_parser("blind")
    b.add_argument("--out", default="runs")
    b.add_argument("--blinded", default="blinded")
    v = sub.add_parser("verdict")
    v.add_argument("--out", default="runs")
    v.add_argument("--scores", default="blinded/scores.json")
    args = parser.parse_args(argv)
    p = Prereg(args.prereg)
    return {"verify": cmd_verify, "run": cmd_run, "audit": cmd_audit, "blind": cmd_blind,
            "verdict": cmd_verdict}[args.cmd](p, args)


if __name__ == "__main__":
    sys.exit(main())
