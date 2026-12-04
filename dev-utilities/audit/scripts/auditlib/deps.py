from __future__ import annotations

import json
import posixpath
from collections.abc import Callable
from pathlib import Path

from auditlib import proc
from auditlib.errors import ToolError
from auditlib.stack import Stack

_NPM_SEVERITY = {"critical": "blocker", "high": "high", "moderate": "medium", "low": "low", "info": "low"}
COMMANDS = {
    "node": ["npm", "audit", "--json"],
    "python": ["pip-audit", "--format", "json"],
    "rust": ["cargo", "audit", "--json"],
}


def _finding(rule: str, file: str, anchor: str, severity: str, fixable: bool, summary: str) -> dict:
    return {
        "rule": rule,
        "file": file,
        "anchor": anchor,
        "severity": severity,
        "confidence": 0.9,
        "effort": "S" if fixable else "M",
        "fixable": fixable,
        "summary": summary,
    }


def parse_npm_audit(text: str, manifest: str = "package.json") -> list[dict]:
    vulns = json.loads(text)["vulnerabilities"]
    return [
        _finding(
            "deps/npm-advisory",
            manifest,
            name,
            _NPM_SEVERITY.get(v.get("severity", "low"), "low"),
            bool(v.get("fixAvailable")),
            f"{name} {v.get('severity', '')}: {v.get('range', '')}".strip(),
        )
        for name, v in vulns.items()
    ]


def parse_pip_audit(text: str, manifest: str = "requirements.txt") -> list[dict]:
    packages = json.loads(text)["dependencies"]
    return [
        _finding(
            "deps/pip-advisory",
            manifest,
            f"{p['name']}:{v['id']}",
            "medium",
            bool(v.get("fix_versions")),
            f"{p['name']} {p['version']} affected by {v['id']}",
        )
        for p in packages
        for v in p.get("vulns", [])
    ]


def parse_cargo_audit(text: str, manifest: str = "Cargo.toml") -> list[dict]:
    listed = json.loads(text)["vulnerabilities"]["list"]
    return [
        _finding(
            "deps/cargo-advisory",
            manifest,
            f"{v['package']['name']}:{v['advisory']['id']}",
            "high",
            False,
            f"{v['package']['name']} {v['package']['version']}: {v['advisory']['title']}",
        )
        for v in listed
    ]


def command_for(stack: str, root: Path) -> list[str]:
    if stack != "python":
        return COMMANDS[stack]
    target = ["-r", "requirements.txt"] if (root / "requirements.txt").is_file() else ["."]
    return ["pip-audit", *target, "--format", "json"]


Parser = Callable[[str, str], list[dict]]
PARSERS: dict[str, tuple[Parser, str]] = {
    "node": (parse_npm_audit, "package.json"),
    "python": (parse_pip_audit, "requirements.txt"),
    "rust": (parse_cargo_audit, "Cargo.toml"),
}


def _relative(stack: Stack, repo: Path) -> str:
    return stack.root.relative_to(repo).as_posix()


def label(stack: Stack, repo: Path) -> str:
    where = _relative(stack, repo)
    return stack.kind if where == "." else f"{stack.kind}:{where}"


def _run_one(stack: Stack, repo: Path, runner: proc.Runner) -> list[dict] | None:
    if stack.kind not in PARSERS:
        return None
    parse, manifest = PARSERS[stack.kind]
    try:
        out = runner(command_for(stack.kind, stack.root), cwd=stack.root).stdout
        return parse(out, posixpath.join(_relative(stack, repo), manifest))
    except (ToolError, json.JSONDecodeError, KeyError, TypeError):
        return None


def run_deps(stacks: list[Stack], repo: Path, runner: proc.Runner = proc.run) -> tuple[list[dict], list[str]]:
    """Audit each stack in its own directory; return the findings and the labels of stacks that could not be audited."""
    results = [(s, _run_one(s, repo, runner)) for s in stacks]
    found = [f for _, items in results if items is not None for f in items]
    skipped = [label(s, repo) for s, items in results if items is None]
    return found, skipped
