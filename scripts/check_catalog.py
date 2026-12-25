#!/usr/bin/env python3
"""Fail when docs/catalog.md and the marketplace disagree.

Missing: a plugin, skill or command has no backtick-quoted mention in the catalog.
Stale: a table's first column names something the marketplace no longer has.
Names joined by commas or slashes inside one code span count as separate mentions.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PANE_COMMAND = re.compile(r"^const \w+_COMMAND = '([^']+)'", re.MULTILINE)
CODE_SPAN = re.compile(r"`([^`\n]+)`")


def skill_names(plugin: dict) -> set[str]:
    return {Path(s).name for s in plugin.get("skills", [])}


def command_names(plugin: dict) -> set[str]:
    listed = plugin.get("commands")
    paths = map(Path, listed) if listed else (ROOT / plugin["source"] / "commands").glob("*.md")
    return {p.stem for p in paths}


def pane_command_names(register_source: str) -> set[str]:
    return set(PANE_COMMAND.findall(register_source))


def hooks_modules(plugin: dict) -> list[Path]:
    """The hooks modules a plugin's `hooks/hooks.json` lists under `modules`; none when it has no such file."""
    hooks = ROOT / plugin["source"] / "hooks" / "hooks.json"
    if not hooks.is_file():
        return []
    return [hooks.parent / module for module in json.loads(hooks.read_text(encoding="utf-8")).get("modules", [])]


def missing_modules(plugins: list[dict]) -> list[str]:
    return sorted(str(path.relative_to(ROOT)) for plugin in plugins for path in hooks_modules(plugin) if not path.is_file())


def mod_command_names(plugins: list[dict]) -> set[str]:
    sources = (path.read_text(encoding="utf-8") for plugin in plugins for path in hooks_modules(plugin))
    return set().union(*(pane_command_names(source) for source in sources))


def mismatched_skill_lists(plugins: list[dict]) -> list[str]:
    """Names of plugins whose `plugin.json` lists other skills than their marketplace entry."""
    manifests = ((p, ROOT / p["source"] / ".claude-plugin" / "plugin.json") for p in plugins)
    return sorted(
        plugin["name"]
        for plugin, manifest in manifests
        if manifest.is_file()
        and set(map(Path, json.loads(manifest.read_text(encoding="utf-8")).get("skills", [])))
        != set(map(Path, plugin.get("skills", [])))
    )


def expected_names(plugins: list[dict], pane_commands: set[str]) -> set[str]:
    names = {p["name"] for p in plugins} | pane_commands
    for plugin in plugins:
        names |= skill_names(plugin) | command_names(plugin)
    return names


def tokens(text: str) -> set[str]:
    return {
        part.strip().lstrip("/")
        for span in CODE_SPAN.findall(text)
        for part in re.split(r"[,/]\s*", span)
        if part.strip()
    }


def first_column_tokens(text: str) -> set[str]:
    cells = (line.split("|")[1] for line in text.splitlines() if line.startswith("|"))
    return set().union(*(tokens(cell) for cell in cells))


def check(expected: set[str], catalog: str) -> list[str]:
    missing = sorted(expected - tokens(catalog))
    stale = sorted(first_column_tokens(catalog) - expected)
    problems = {
        "missing from docs/catalog.md": missing,
        "in docs/catalog.md but not in the marketplace": stale,
    }
    return [f"{label}: {', '.join(names)}" for label, names in problems.items() if names]


def main() -> int:
    plugins = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))["plugins"]
    missing = missing_modules(plugins)
    if missing:
        print(f"hooks/hooks.json lists modules that do not exist: {', '.join(missing)}")
        return 1
    mismatched = mismatched_skill_lists(plugins)
    if mismatched:
        print(f"plugin.json and marketplace.json list different skills: {', '.join(mismatched)}")
        return 1
    pane_commands = mod_command_names(plugins)
    if not pane_commands:
        print("no *_COMMAND constants found in any hooks module listed by a plugin's hooks/hooks.json")
        return 1
    problems = check(expected_names(plugins, pane_commands), (ROOT / "docs" / "catalog.md").read_text(encoding="utf-8"))
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
