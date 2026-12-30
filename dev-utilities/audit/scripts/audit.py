#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from auditlib import (
    auditr,
    budget,
    cron,
    deps,
    findings,
    issues,
    ledger,
    model,
    plan,
    proc,
    report,
    stack,
    state,
)
from auditlib.budget import Budget
from auditlib.errors import AuditError, CronError, StateError, UsageError
from auditlib.model import AuditState, UnitMeta, UnitStatus

CONFIG_PATH = Path.home() / ".config" / "audit" / "config.json"
ALL_LANES = ("ci", "docs", "deps", "security", "arch", "tests")
LANES_HELP = "ci,docs,deps,security,arch,tests|all"
EXCLUDED_DIRS = (".audit/", ".auditor/")


def _read_json(path: Path, missing: object) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return missing
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise UsageError(f"cannot read {path}: {e}") from e


def load_config() -> dict:
    config = _read_json(CONFIG_PATH, {})
    if not isinstance(config, dict):
        raise UsageError(f"{CONFIG_PATH} must hold a JSON object")
    return config


def audit_dir(root: Path) -> Path:
    return root / ".audit"


def state_path(root: Path) -> Path:
    return audit_dir(root) / "state.json"


def _root(a: argparse.Namespace) -> Path:
    return Path(a.path).resolve()


def _load_state(root: Path) -> AuditState:
    st = state.load(state_path(root))
    if isinstance(st, StateError):
        raise st
    return st


def parse_lanes(text: str) -> list[str]:
    lanes = list(ALL_LANES) if text == "all" else [x for x in text.split(",") if x]
    unknown = [x for x in lanes if x not in ALL_LANES]
    if unknown:
        raise UsageError(f"unknown lanes: {unknown}; choose from {ALL_LANES} or all")
    return lanes


def parse_with(items: list[str]) -> dict[str, str]:
    pairs = [i.split("=", 1) for i in items]
    if any(len(p) != 2 for p in pairs):
        raise UsageError("--with expects skill=args")
    return {k: v for k, v in pairs}


def _account(a: argparse.Namespace) -> str:
    return budget.detect_account(os.environ) if a.account == "auto" else a.account


def _head_bytes(root: Path, rel: str) -> bytes:
    with (root / rel).open("rb") as fh:
        return fh.read(512)


def _is_source(root: Path, rel: str) -> bool:
    head = _head_bytes(root, rel)
    text = head.decode("utf-8", errors="ignore")
    return not plan.is_binary(head) and not plan.is_generated(text)


def _exclude_path(root: Path) -> Path:
    r = proc.run(["git", "-C", str(root), "rev-parse", "--git-path", "info/exclude"])
    return root / r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else root / ".git" / "info" / "exclude"


def ensure_git_excluded(root: Path) -> None:
    exclude = _exclude_path(root)
    if not exclude.parent.is_dir():
        return
    current = exclude.read_text() if exclude.exists() else ""
    missing = [e for e in EXCLUDED_DIRS if e not in current.splitlines()]
    if not missing:
        return
    sep = "" if not current or current.endswith("\n") else "\n"
    exclude.write_text(current + sep + "\n".join(missing) + "\n")


def _auditignore(root: Path) -> tuple:
    path = root / ".auditignore"
    try:
        return plan.ignore_rules(path.read_text(encoding="utf-8").splitlines())
    except FileNotFoundError:
        return ()
    except (OSError, UnicodeError) as e:
        raise UsageError(f"cannot read {path}: {e}") from e


def _eligible(root: Path, a: argparse.Namespace) -> list[tuple[str, int]]:
    rules = _auditignore(root)
    tracked = plan.tracked_files(root)
    files = [(p, s) for p, s in tracked if not plan.is_excluded(p, a.exclude) and not plan.is_ignored(p, rules)]
    files = [(p, s) for p, s in files if _is_source(root, p)]
    if a.since:
        changed = set(plan.changed_since(root, a.since))
        files = [x for x in files if x[0] in changed]
    return files


def cmd_preflight(a: argparse.Namespace) -> int:
    root, account = _root(a), _account(a)
    resolved = budget.resolve_budget(a.budget, account, load_config())
    out = {
        "root": str(root),
        "stacks": stack.detect_stack(root),
        "account": account,
        "budget": resolved.to_json(),
        "budget_mismatch": resolved.mismatches(account),
        "lanes": parse_lanes(a.lanes),
    }
    print(json.dumps(out, indent=2))
    return 0


def _discard(directory: Path, pattern: str) -> None:
    for path in directory.glob(pattern):
        path.unlink()


def _discard_legacy(root: Path, st: AuditState, prefix: str, names: list[str]) -> None:
    """Remove each legacy ``<prefix>-<name>`` findings file that no shard unit owns."""
    units = {findings.slug(u) for u in st.units}
    for name in names:
        legacy = findings.slug(f"{prefix}-{name}")
        if legacy not in units:
            (audit_dir(root) / "findings" / f"{legacy}.json").unlink(missing_ok=True)


def _begin_results(root: Path, st: AuditState) -> AuditState:
    _discard(audit_dir(root) / "findings", "*.json")
    return replace(st, previous_findings=False)


def _before_new_results(root: Path, st: AuditState) -> AuditState:
    return _begin_results(root, st) if st.previous_findings else st


def _unit_meta(unit: dict) -> UnitMeta:
    return UnitMeta(tuple(unit["files"]), unit["est_cost"], unit["score"], unit["oversize"])


def _new_plan_state(root: Path, a: argparse.Namespace, units: list[dict], resolved: Budget) -> AuditState:
    return AuditState(
        budget=resolved,
        root=str(root),
        unit_per_token=resolved.unit_per_token(load_config()),
        units={u["unit"]: UnitStatus.PENDING for u in units},
        meta={u["unit"]: _unit_meta(u) for u in units},
        lanes=tuple(parse_lanes(a.lanes)),
        act=a.act,
        forwarded=parse_with(a.with_),
        stacks=tuple(stack.detect_stack(root)),
    )


def _with_requested_budget(existing: AuditState, a: argparse.Namespace) -> AuditState:
    if not a.budget:
        return existing
    config = load_config()
    resolved = budget.resolve_budget(a.budget, _account(a), config)
    per_token = resolved.unit_per_token(config)
    spent = existing.spent
    if resolved.unit is not existing.budget.unit:
        spent = spent / existing.unit_per_token * per_token
    return replace(existing, budget=resolved, unit_per_token=per_token, spent=spent)


def _resume_existing(root: Path, a: argparse.Namespace) -> bool:
    if not (a.resume and state_path(root).exists()):
        return False
    existing = _load_state(root)
    if not existing.pending():
        return False
    current = _with_requested_budget(existing, a)
    kept = replace(current, spent=0) if a.new_window else current
    state.save(state_path(root), kept)
    print(json.dumps({"resumed": True, "spent": kept.spent, "pending": len(kept.pending())}))
    return True


def _summary(units: list[dict], st: AuditState) -> dict:
    total = sum(u["est_cost"] for u in units) * st.unit_per_token
    return {"units": len(units), "estimated_cost": total, "budget": st.budget.to_json(),
            "fits_budget": total <= st.budget.amount}


def _fresh_plan(root: Path, a: argparse.Namespace) -> int:
    resolved = budget.resolve_budget(a.budget, _account(a), load_config())
    units = plan.build_plan(_eligible(root, a), plan.churn(root), a.small_repo_bytes)
    units = units[: a.max_shards] if a.max_shards else units
    st = _new_plan_state(root, a, units, resolved)
    _discard(audit_dir(root) / "auditr", "*.json")
    # A resumed replan may be followed straight by `act`, which still needs the old findings.
    st = replace(st, previous_findings=True) if a.resume else _begin_results(root, st)
    state.save(state_path(root), st)
    ensure_git_excluded(root)
    print(json.dumps(_summary(units, st), indent=2))
    return 0


def cmd_plan(a: argparse.Namespace) -> int:
    root = _root(a)
    if a.shard != "dir":
        raise UsageError("only --shard dir is implemented in v1")
    if _resume_existing(root, a):
        return 0
    return _fresh_plan(root, a)


def _ratio(st: AuditState) -> float:
    return sum(st.ratios) / len(st.ratios) if st.ratios else 1.0


def _estimates(st: AuditState) -> dict[str, float]:
    scale = _ratio(st) * st.unit_per_token
    return {u: m.est_cost * scale for u, m in st.meta.items()}


def _candidates(root: Path, unit: str) -> list[dict]:
    found = _read_json(audit_dir(root) / "auditr" / f"{findings.slug(unit)}.json", [])
    return found if isinstance(found, list) else []


def _shard_view(root: Path, st: AuditState, unit: str) -> dict:
    meta = st.meta.get(unit)
    return {
        "unit": unit,
        "files": list(meta.files) if meta else [],
        "candidates": _candidates(root, unit) if unit else [],
        "with": dict(st.forwarded),
    }


def _progress_view(st: AuditState) -> dict:
    amount = st.budget.amount
    return {
        "spent": st.spent,
        "budget": st.budget.to_json(),
        "budget_left": amount - st.spent,
        "lane_ok": st.spent < amount * model.SOFT_LIMIT,
        "lanes_pending": st.lanes_pending(),
    }


def cmd_next(a: argparse.Namespace) -> int:
    root = _root(a)
    st = _load_state(root)
    verdict, unit = model.next_unit(st, _estimates(st))
    print(json.dumps({"verdict": verdict.value, **_shard_view(root, st, unit), **_progress_view(st)}))
    return 0


def _ratios_after(st: AuditState, a: argparse.Namespace) -> tuple[float, ...]:
    if a.status != UnitStatus.DONE.value:
        return st.ratios
    return (*st.ratios, a.spent / max(1, st.meta[a.unit].est_cost))


def _read_findings(path: str) -> list[dict] | None:
    return findings.read_array(Path(path)) if path else None


def cmd_record(a: argparse.Namespace) -> int:
    root = _root(a)
    st = _load_state(root)
    if a.unit not in st.meta:
        raise UsageError(f"unknown unit {a.unit!r}")
    incoming = _read_findings(a.findings)
    st = _before_new_results(root, st)
    if incoming is not None:
        findings.write_unit(audit_dir(root) / "findings", a.unit, incoming)
    updated = st.mark(a.unit, UnitStatus(a.status), a.spent * st.unit_per_token)
    state.save(state_path(root), replace(updated, ratios=_ratios_after(st, a)))
    print(json.dumps({"spent": updated.spent}))
    return 0


def cmd_record_lane(a: argparse.Namespace) -> int:
    root = _root(a)
    st = _load_state(root)
    if a.lane not in st.lanes:
        raise UsageError(f"lane {a.lane!r} is not in the plan: {list(st.lanes)}")
    incoming = _read_findings(a.findings)
    st = _before_new_results(root, st)
    _discard_legacy(root, st, "lane", [a.lane])
    if incoming is not None:
        findings.write_unit(audit_dir(root) / "findings", a.lane, incoming, kind="lane")
    updated = st.mark_lane(a.lane, a.spent * st.unit_per_token)
    state.save(state_path(root), updated)
    print(json.dumps({"spent": updated.spent, "lanes_done": list(updated.lanes_done)}))
    return 0


def cmd_deps(a: argparse.Namespace) -> int:
    root = _root(a)
    st = _load_state(root)
    found, skipped = deps.run_deps(stack.locate(root), root)
    st = _before_new_results(root, st)
    _discard_legacy(root, st, "lane", ["deps"])
    findings.write_unit(audit_dir(root) / "findings", "deps", found, kind="lane")
    marked = st.mark_lane("deps", 0) if "deps" in st.lanes else st
    state.save(state_path(root), marked)
    print(json.dumps({"findings": len(found), "skipped": skipped}))
    return 0


def _by_unit(st: AuditState, items: list[dict]) -> dict[str, list[dict]]:
    owner = st.owner()
    grouped: dict[str, list[dict]] = {}
    for item in items:
        if item["file"] in owner:
            grouped.setdefault(owner[item["file"]], []).append(item)
    return grouped


def _write_auditr(root: Path, st: AuditState, items: list[dict]) -> None:
    _discard(audit_dir(root) / "findings", "auditr+*.json")
    _discard_legacy(root, st, "auditr", list(st.units))
    _discard(audit_dir(root) / "auditr", "*.json")
    auto, candidates = auditr.split_judged(items)
    for unit, group in _by_unit(st, auto).items():
        findings.write_unit(audit_dir(root) / "findings", unit, group, kind="auditr")
    for unit, group in _by_unit(st, candidates).items():
        findings.write_unit(audit_dir(root) / "auditr", unit, group)


def cmd_auditr(a: argparse.Namespace) -> int:
    root = _root(a)
    st = _load_state(root)
    if not auditr.available():
        print(json.dumps({"available": False, "findings": 0}))
        return 0
    try:
        items = auditr.scan(root)
    except auditr.AuditrUnavailable as e:
        print(json.dumps({"available": False, "findings": 0, "error": str(e)}))
        return 0
    st = _before_new_results(root, st)
    state.save(state_path(root), st)
    _write_auditr(root, st, items)
    auto, candidates = auditr.split_judged(items)
    print(json.dumps({"available": True, "findings": len(auto), "candidates": len(candidates)}))
    return 0


def _remote(root: Path) -> str:
    r = proc.run(["git", "-C", str(root), "remote", "get-url", "origin"])
    return r.stdout.strip() if r.returncode == 0 else ""


def _drafts(groups: dict[str, list[dict]]) -> list[dict]:
    return [issues.render(unit, items).to_json() for unit, items in groups.items()]


def cmd_act(a: argparse.Namespace) -> int:
    root = _root(a)
    st = _load_state(root)
    groups = issues.group(findings.load_all(audit_dir(root) / "findings"), st.owner())
    tracker = issues.detect_tracker(_remote(root)) if a.tracker == "auto" else a.tracker
    name = "issues.jira.json" if tracker == "jira" else "issues.drafts.json"
    (audit_dir(root) / name).write_text(json.dumps(_drafts(groups), indent=2))
    if tracker == "jira":
        print(f"jira drafts written to {audit_dir(root) / name}; file them with the collibra-jira-ticket skill")
        return 0
    return _file_github(root, groups, a)


def _file_github(root: Path, groups: dict[str, list[dict]], a: argparse.Namespace) -> int:
    gh = issues.GitHub(cwd=root)
    actions = issues.plan_actions(groups, gh, a.max_issues)
    print(json.dumps([x.summary() for x in actions], indent=2))
    if a.confirm:
        issues.apply_actions(actions, gh)
    else:
        print("dry run: pass --confirm to file", file=sys.stderr)
    return 0


def _metrics(root: Path) -> dict:
    metrics = _read_json(audit_dir(root) / "metrics.json", {})
    if not isinstance(metrics, dict):
        raise UsageError(f"{audit_dir(root) / 'metrics.json'} must hold a JSON object")
    return metrics


def _page_builder():
    """Return to-html's `build`. Assumes to-html ships in the same plugin."""
    path = Path(__file__).resolve().parents[2] / "to-html" / "scripts" / "render.py"
    spec = importlib.util.spec_from_file_location("to_html_render", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build


def cmd_report(a: argparse.Namespace) -> int:
    root = _root(a)
    st = _load_state(root)
    items = findings.load_all(audit_dir(root) / "findings")
    data = (items, st.budget, st.spent, _metrics(root))
    out = audit_dir(root) / "report.md"
    out.write_text(report.render(*data))
    print(out)
    if a.html:
        page = audit_dir(root) / "report.html"
        page.write_text(_page_builder()("Repository audit", report.render_html(*data)), encoding="utf-8")
        print(page)
    return 0


def cmd_usage(a: argparse.Namespace) -> int:
    paths = [Path(p) for p in a.transcripts]
    files = [f for p in paths for f in ([p] if p.is_file() else sorted(p.rglob("*.jsonl")))]
    print(ledger.usage_tokens(files))
    return 0


def cmd_reset(a: argparse.Namespace) -> int:
    found = ledger.find_reset(a.message, datetime.now().astimezone())
    print(found[0].isoformat() if found else "")
    return 0 if found else 1


def _entry(a: argparse.Namespace, root: Path) -> str:
    found = shutil.which("claude")
    # abspath, not realpath: resolving npm's symlink would leave its bin directory.
    claude = os.path.abspath(found) if found else None
    node = shutil.which("node")
    if a.install and not claude:
        raise CronError("claude not found on PATH; the scheduled run could not start it")
    return cron.build_entry(
        a.cron, str(root), a.budget, a.act,
        claude=claude or "claude", node=os.path.abspath(node) if node else None,
    )


def cmd_schedule(a: argparse.Namespace) -> int:
    root = _root(a)
    entry = _entry(a, root)
    if not a.install:
        print(entry)
        return 0
    current = proc.run(["crontab", "-l"])
    existing = current.stdout if current.returncode == 0 else ""
    proc.output(["crontab", "-"], stdin=cron.merge(existing, entry, str(root)))
    print(f"installed: {entry}")
    return 0


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("path", nargs="?", default=".", help="repo root (default: .)")


def _add_budget(p: argparse.ArgumentParser) -> None:
    p.add_argument("--budget", default="", metavar="2M|500k|30%|$5",
                   help="spend cap: tokens, percent of plan ceiling, or USD needing usd_per_mtok in config "
                        "(default: 25%% of plan_ceiling_tokens, else 2M tokens; enterprise: default_usd)")
    p.add_argument("--account", default="auto", choices=["auto", "subscription", "enterprise"],
                   help="how to interpret the budget (default: auto-detect from env)")


def _add_plan_selection(p: argparse.ArgumentParser) -> None:
    p.add_argument("--since", default="", metavar="REF", help="delta mode: only files changed since REF")
    p.add_argument("--max-shards", type=int, default=0, metavar="N", help="cap shard count (default: no cap)")
    p.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                   help="extra exclude glob, repeatable; .auditignore is also read, with .gitignore rules")
    p.add_argument("--small-repo-bytes", type=int, default=plan.SMALL_REPO_BYTES, metavar="BYTES",
                   help="below this total size the repo is one shard")


def _add_plan_scope(p: argparse.ArgumentParser) -> None:
    p.add_argument("--act", default="report", choices=["report", "issues", "fix", "pr"],
                   help="autonomy level (default: report)")
    p.add_argument("--lanes", default="deps", metavar=LANES_HELP, help="repo-wide lanes to run (default: deps)")
    p.add_argument("--shard", default="dir", metavar="dir", help="shard axis; only dir is implemented in v1")
    p.add_argument("--with", dest="with_", action="append", default=[], metavar="skill=args",
                   help="forward args to a sub-skill, repeatable (e.g. code-review=high)")


def _build_plan_parser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("plan", help="shard the repo, rank by churn x size, write .audit/state.json")
    _add_common(p)
    _add_budget(p)
    _add_plan_selection(p)
    _add_plan_scope(p)
    p.add_argument("--resume", action="store_true",
                   help="continue pending shards from .audit/state.json; replans when none are pending")
    p.add_argument("--new-window", action="store_true",
                   help="with --resume: reset spend to 0 for a new budget window, keeping shard progress")
    p.set_defaults(handler=cmd_plan)


def _build_basic_parsers(sub: argparse._SubParsersAction) -> None:
    pre = sub.add_parser("preflight", help="detect stack, account and budget; print summary")
    _add_common(pre)
    _add_budget(pre)
    pre.add_argument("--lanes", default="deps", metavar=LANES_HELP, help="lanes to validate")
    pre.set_defaults(handler=cmd_preflight)
    for name, handler, text in (("next", cmd_next, "print the next shard to run, or why to stop"),
                                ("deps", cmd_deps, "run the deps lane and write findings"),
                                ("auditr", cmd_auditr, "optional zero-token pre-pass: run auditr, split per shard"),
                                ("report", cmd_report, "render .audit/report.md")):
        p = sub.add_parser(name, help=text)
        _add_common(p)
        p.set_defaults(handler=handler)
        if name == "report":
            p.add_argument("--html", action="store_true", help="also write .audit/report.html")


def _build_record_parsers(sub: argparse._SubParsersAction) -> None:
    rec = sub.add_parser("record", help="record a finished shard and its spend")
    _add_common(rec)
    rec.add_argument("--unit", required=True, help="shard name from `next`")
    rec.add_argument("--status", default="done", choices=["done", "failed"], help="shard outcome")
    rec.add_argument("--spent", type=float, required=True,
                     help="tokens spent, including on failure (converted to the budget unit)")
    rec.add_argument("--findings", default="", metavar="FILE", help="JSON array of findings for this shard")
    rec.set_defaults(handler=cmd_record)
    lane = sub.add_parser("record-lane", help="record a finished lane, its findings and spend")
    _add_common(lane)
    lane.add_argument("--lane", required=True, choices=ALL_LANES, help="lane name from `next.lanes_pending`")
    lane.add_argument("--spent", type=float, default=0, help="tokens spent (converted to the budget unit)")
    lane.add_argument("--findings", default="", metavar="FILE", help="JSON array of findings for this lane")
    lane.set_defaults(handler=cmd_record_lane)


def _build_act_parser(sub: argparse._SubParsersAction) -> None:
    act = sub.add_parser("act", help="turn findings into issues (dry-run unless --confirm)")
    _add_common(act)
    act.add_argument("--tracker", default="auto", choices=["auto", "github", "jira"], help="auto: jira for collibra remotes")
    act.add_argument("--confirm", action="store_true", help="actually file issues")
    act.add_argument("--max-issues", type=int, default=10, metavar="N",
                     help="cap on issues created or updated per run (default: 10)")
    act.set_defaults(handler=cmd_act)


def _build_util_parsers(sub: argparse._SubParsersAction) -> None:
    usage = sub.add_parser("usage", help="sum token usage from transcript files or directories")
    usage.add_argument("transcripts", nargs="+", metavar="PATH")
    usage.set_defaults(handler=cmd_usage)
    reset = sub.add_parser("reset", help="parse a rate-limit message into the reset time")
    reset.add_argument("--message", required=True)
    reset.set_defaults(handler=cmd_reset)


def _build_schedule_parser(sub: argparse._SubParsersAction) -> None:
    sched = sub.add_parser("schedule", help="print or install a read-only cron entry")
    _add_common(sched)
    sched.add_argument("--cron", required=True, metavar='"0 3 * * *"', help="five-field cron schedule")
    sched.add_argument("--budget", default="2M", metavar="2M|$5", help="budget passed to each scheduled run")
    sched.add_argument("--act", default="report", choices=["report", "issues"], help="scheduled runs never fix or open PRs")
    sched.add_argument("--install", action="store_true", help="merge into the user crontab")
    sched.set_defaults(handler=cmd_schedule)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="audit", description="Budgeted, sharded repo audit.")
    sub = parser.add_subparsers(dest="command", required=True)
    _build_plan_parser(sub)
    _build_basic_parsers(sub)
    _build_record_parsers(sub)
    _build_act_parser(sub)
    _build_util_parsers(sub)
    _build_schedule_parser(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one subcommand; every ``AuditError`` becomes one stderr line and exit status 2."""
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except AuditError as e:
        print(f"audit: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
