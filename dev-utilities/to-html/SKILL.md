---
name: to-html
description: Use when the user asks to turn content into an HTML page, such as an answer, report, table, comparison or notes ("to html", "make this an HTML page"), or when another skill needs a themed, self-contained page. The page follows the system light or dark setting and has a theme toggle.
argument-hint: "[what to convert: a file path or a description; default: the last answer]"
---

# to-html

Turn content into one self-contained HTML page. The script owns the page shell and the theme: write only the body.

## 1. Pick the content

Use the argument (a file or a description). Without one, use the last substantial answer in this conversation. When there is none, ask.

Convert what is there. Do not add findings, claims or sections that the source does not have.

## 2. Write the body

Write an HTML fragment (no `<html>`, `<head>` or `<body>`) to a new file in a temp directory.

- Start with one `<h1>`, then `<p class="subtitle">` for the date and source.
- HTML-escape code, command output and any text from a third party (PR titles, ticket text, web pages).
- No external scripts, styles, fonts or images. Draw diagrams with the classes below or inline SVG.
- Do not set colours. Where SVG or an inline style needs one, use a theme variable such as `var(--ink)`.

| Need | Markup |
|---|---|
| Comparison or list of records | `<table>` |
| Note, warning, success | `<div class="callout">`, `callout warn`, `callout good` |
| One finding or item | `<div class="card sev-major"><h4>…</h4><p>…</p></div>` (`sev-blocker`, `sev-major`, `sev-medium`, `sev-low`, `res-pass`, `res-fail`) |
| Label | `<span class="badge sev-major">Major</span>` |
| Bottom line | `<div class="verdict">` |
| Flow or before/after | `<div class="diagram"><div class="flow"><span class="box old">…</span><span class="arrow"></span><span class="box new">…</span></div></div>` |

## 3. Build

```bash
python3 -I <skill-dir>/scripts/render.py page --title '<title>' \
  --out "${TO_HTML_DIR:-$HOME/notes/html}/<YYYY-MM-DD>-<slug>.html" <body.html>
```

Titles, meta values and branch names can come from other people, and the shell runs `$(…)` inside double quotes. Single-quote `--title` and `--meta`, writing each `'` inside as `'\''`. Keep `<slug>` to `A-Za-z0-9._-`.

Keep the output outside the code repo. Ask before replacing an existing page. Tell the user the path the script prints; open it with `xdg-open` (`open` on macOS) only when the user asks.

## Called by another skill

The caller supplies the title, the body content and the output path, and may supply `<meta>` values. Skip §1. Write the body as in §2 with the caller's structure, then run §3 with the caller's `--out` path, adding `--meta name=value` for each value. The caller decides whether to open the page or replace an existing one.

A skill in another plugin calls this one through the Skill tool as `dev-utilities:to-html`, because plugins install separately and cannot reach each other's files.

Extra classes for architecture diagrams: `.cols` (side-by-side columns), `.band` (stacked layers), and `.deep`, `.seam`, `.leak` on a `.box` or `.band`.

## Templates in this plugin

A skill in `dev-utilities` that has its own template adds the same theme in place:

```bash
python3 -I <skill-dir>/../to-html/scripts/render.py theme <page.html>
```

The theme goes ahead of the page's own `<style>`, so page rules override it. Page rules use the theme variables, never fixed colours.
