---
name: improve-codebase-architecture
model: opus
description: Use when asked to improve a codebase's architecture or find refactoring candidates. Scans for deepening opportunities, presents a visual HTML report, and grills the user on the selection.
disable-model-invocation: true
---

> Adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) — see `THIRD-PARTY-LICENSES.md`.

# Improve Codebase Architecture

Propose **deepening opportunities** to turn shallow modules into deep ones.
- **Vocab (`/architecture:codebase-design`)**: module, interface, depth, seam, adapter, leverage, locality. NO substitutions (e.g., API, component, service).
- **Domain (`CONTEXT.md`, or each context's via `CONTEXT-MAP.md`)**: Use exact domain names.
- **ADRs**: Respect `docs/adr/` (per context when `CONTEXT-MAP.md` exists) and `docs/decisions/`.

## 1. Explore
- **Scope**: Target user-specified areas OR git commit hot spots.
- **Scan**: Find shallow modules, leaky seams, scattered complexity, and untested parts.
- **Test**: Apply "deletion test" (does deleting the module concentrate or just move complexity?).

## 2. HTML Report
- **Output**: Write single-file HTML to `<tmpdir>/architecture-review-<timestamp>.html` (`$TMPDIR`, `/tmp`, or `%TEMP%`).
- **Open**: Auto-open via `xdg-open <path>`, `open <path>`, or `start <path>`. Print absolute path.
- **Content**: See `HTML-REPORT.md` for the body structure, the build step and diagram patterns.
- **Cards**: Include Files, Problem, Solution, Benefits, Before/After diagram, Recommendation badge.
- **ADRs**: Call out conflicts only if friction justifies reopening.
- **Next**: Do NOT propose interfaces. Ask: "Which of these would you like to explore?"

## 3. Grilling Loop
User picks candidate -> run `/productivity:grilling`. It needs the `productivity` plugin; if that is not installed, interview the user one question at a time until the design is settled.
- **Domain Modeling**: Run `/architecture:domain-modeling` inline to add/sharpen terms in `CONTEXT.md`.
- **ADRs**: If user rejects candidate for load-bearing reasons, offer to record an ADR.
- **Interfaces**: To explore alternative interfaces, run `/architecture:codebase-design` (design-it-twice pattern).
