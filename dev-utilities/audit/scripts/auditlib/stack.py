from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

MARKERS = {
    "node": ("package.json",),
    "jvm": ("pom.xml", "build.gradle", "build.gradle.kts", "gradlew"),
    "scala": ("build.sbt",),
    "python": ("pyproject.toml", "setup.cfg", "requirements.txt", "Pipfile"),
    "rust": ("Cargo.toml",),
    "c": ("CMakeLists.txt", "configure.ac", "configure"),
}
_SKIP_DIRS = {"node_modules", "vendor", "target", "build", "dist"}


def _scan_dirs(root: Path) -> list[Path]:
    kids = [p for p in root.iterdir() if p.is_dir()]
    return [root, *(p for p in kids if not p.name.startswith(".") and p.name not in _SKIP_DIRS)]


@dataclass(frozen=True)
class Stack:
    kind: str
    root: Path


def _kinds(directory: Path) -> list[str]:
    names = {child.name for child in directory.iterdir()}
    return [k for k, marks in MARKERS.items() if names.intersection(marks)]


def locate(root: Path) -> list[Stack]:
    """Return one stack per kind and directory that holds its manifest, the repo root first."""
    return [Stack(kind, d) for d in _scan_dirs(root) for kind in _kinds(d)]


def detect_stack(root: Path) -> list[str]:
    return sorted({s.kind for s in locate(root)})
