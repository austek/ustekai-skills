from __future__ import annotations

from collections import Counter
from html import escape

from auditlib.budget import Budget, BudgetUnit

BADGES = {"blocker": "sev-blocker", "high": "sev-major", "medium": "sev-medium", "low": "sev-low"}
SEVERITY_ORDER = {"blocker": 0, "high": 1, "medium": 2, "low": 3}
PRIORITY = {
    "blocker": "[P0 - Blocker]",
    "high": "[P1 - High]",
    "medium": "[P2 - Medium]",
    "low": "[P3 - Low]",
}
METRICS = (
    "Test Coverage (Line / Branch)",
    "Code Duplication",
    "Bugs / Blocker Issues",
    "Security Vulnerabilities (SAST/Deps)",
    "Linter / Compiler Warnings",
)
STANDARDS_PREFIXES = ("standards/", "arch/")


def status(items: list[dict]) -> str:
    severities = {i["severity"] for i in items}
    if "blocker" in severities:
        return "FAILED"
    return "WARNING" if "high" in severities else "PASSED"


def _ordered(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda i: (SEVERITY_ORDER[i["severity"]], -i["confidence"], i["file"]))


def _bullets(items: list[dict]) -> str:
    lines = [
        f"- `{i['file']}` ({i['severity']}, conf {i['confidence']:.2f}, effort {i['effort']}): {i['summary']}"
        for i in _ordered(items)
    ]
    return "\n".join(lines) or "- none"


def _matrix(metrics: dict) -> str:
    rows = "\n".join(f"| **{m}** | {metrics.get(m, 'not measured')} |" for m in METRICS)
    return "| Metric | Current Value |\n| :--- | :--- |\n" + rows


def _roadmap(items: list[dict]) -> str:
    lines = [
        f"{n}. `{PRIORITY[i['severity']]}` `{i['file']}`: {i['summary']}"
        for n, i in enumerate(_ordered(items), 1)
    ]
    return "\n".join(lines) or "1. nothing to remediate"


def _usage(spent: float, budget: Budget) -> str:
    if budget.unit is BudgetUnit.USD:
        return f"${spent:,.2f} / ${budget.amount:,.2f}"
    return f"{spent:,.0f} / {budget.amount:,.0f} tokens"


def _summary(items: list[dict], budget: Budget, spent: float) -> str:
    return (
        f"- **Overall Status**: `{status(items)}`\n"
        f"- **Findings**: {len(items)}\n"
        f"- **Budget used**: {_usage(spent, budget)}"
    )


def _table(head: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    """Cells are HTML: callers escape any finding or metric text."""
    header = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><tr>{header}</tr>{body}</table>"


def _finding_row(item: dict) -> tuple[str, ...]:
    severity = item["severity"]
    return (
        f'<span class="badge {BADGES[severity]}">{severity}</span>',
        f"<code>{escape(item['file'])}</code>",
        escape(item["rule"]),
        escape(str(item["summary"])),
        f"{item['confidence']:.2f}",
        escape(str(item["effort"])),
    )


FILTER_SCRIPT = """<script>
document.getElementById('severity-filter').addEventListener('change', (event) => {
  for (const badge of document.querySelectorAll('td .badge')) {
    if (badge.textContent === event.target.value) badge.closest('tr').hidden = !event.target.checked;
  }
});
</script>"""


def _severity_filter(items: list[dict]) -> str:
    counts = Counter(i["severity"] for i in items)
    boxes = " ".join(
        f'<label><input type="checkbox" value="{s}" checked autocomplete="off"> {s} ({counts[s]})</label>'
        for s in SEVERITY_ORDER
        if counts[s]
    )
    return f'<p id="severity-filter">Show: {boxes}</p>'


def _findings_html(items: list[dict]) -> str:
    if not items:
        return "<p>None.</p>"
    head = ("Severity", "File", "Rule", "Summary", "Confidence", "Effort")
    table = _table(head, [_finding_row(i) for i in _ordered(items)])
    return "\n".join((_severity_filter(items), table, FILTER_SCRIPT))


def render_html(items: list[dict], budget: Budget, spent: float, metrics: dict) -> str:
    """Return the report as an HTML body fragment, findings ordered and filterable by severity."""
    measured = [(escape(m), escape(str(metrics.get(m, "not measured")))) for m in METRICS]
    return "\n".join(
        [
            "<h1>Repository Health &amp; Quality Audit Report</h1>",
            (
                f'<div class="verdict"><strong>{status(items)}</strong>: {len(items)} findings. '
                f"Budget used: {escape(_usage(spent, budget))}.</div>"
            ),
            "<h2>Metrics</h2>",
            _table(("Metric", "Current value"), measured),
            "<h2>Findings</h2>",
            _findings_html(items),
        ]
    )


def render(items: list[dict], budget: Budget, spent: float, metrics: dict) -> str:
    standards = [i for i in items if i["rule"].startswith(STANDARDS_PREFIXES)]
    others = [i for i in items if i not in standards]
    summary = _summary(items, budget, spent)
    return "\n\n".join(
        [
            "# Repository Health & Quality Audit Report",
            "## 1. Executive Summary & Quality Gate\n\n" + summary,
            "## 2. Quantitative Metrics Matrix\n\n" + _matrix(metrics),
            "## 3. Custom Standards & Architectural Compliance\n\n" + _bullets(standards),
            "## 4. Correctness, Robustness & Edge-Case Findings\n\n" + _bullets(others),
            "## 5. Prioritized Remediation Roadmap\n\n" + _roadmap(items),
        ]
    )
