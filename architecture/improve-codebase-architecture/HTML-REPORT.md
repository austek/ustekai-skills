# HTML Report Format

One self-contained HTML file in the OS temp dir. No CDN, external script, stylesheet, font or image.

## Build

Call the `dev-utilities:to-html` skill with the title, the body below and the output path. It adds the theme and the light/dark toggle.

When that skill is not installed, write a self-contained page yourself: inline CSS with `color-scheme: light dark` and `light-dark()` colours, inline SVG, no network.

## Body

```html
<h1><!-- Repo name --></h1>
<p class="subtitle"><!-- Date and a compact legend --></p>
<section id="candidates"><!-- One <article class="card"> per candidate --></section>
<section id="top-recommendation"><!-- One <div class="verdict"> --></section>
```

HTML-escape file paths, code and any text quoted from the repo. Do not set colours: use the theme classes, and theme variables such as `var(--ink)` inside SVG.

## Candidate Card (`<article>`)
- **Title**: Short (e.g., "Collapse Order intake").
- **Badge row**: Strength (Strong=`badge res-pass`, Worth exploring=`badge sev-medium`, Speculative=`badge sev-low`) + dependency category.
- **Files**: In `<code>`.
- **Before/After Diagram**: Side-by-side columns (`<div class="cols">`, each a `.diagram`).
- **Problem/Solution**: 1 sentence each.
- **Wins**: Bullets, ≤6 words each. Use glossary terms (locality, leverage).
- **ADR callout**: `callout warn` if applicable.

## Diagram Patterns
Mix patterns.
- **Dependency graph**: `.flow` of `.box` elements, or inline SVG when edges cross. On a `.box`, mark a leak with `.leak`, a deep module with `.deep`, a seam with `.seam`. SVG ignores these classes: use `stroke="var(--red)"`, `stroke-width="3"` and `stroke-dasharray="6 4"`.
- **Cross-section**: Stacked `.band` layers (thin layers consolidating into one `.band deep`).
- **Mass Diagram**: Inline SVG rectangles for interface size vs. implementation size (shallow = equal; deep = tall implementation).
- **Call-graph Collapse**: Nested list collapsed into a single `.box deep`.

## Style & Tone
- **Visuals**: Editorial, generous whitespace, sparing colour.
- **Tone**: Plain English. Strict Glossary: module, interface, implementation, depth, seam, adapter, leverage, locality. (Never: component, service, API, boundary).
- **Top recommendation**: 1 `.verdict` block, candidate name, 1 sentence rationale, anchor link.
