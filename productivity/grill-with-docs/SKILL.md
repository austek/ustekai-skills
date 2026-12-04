---
name: grill-with-docs
description: >-
  Relentless interview to sharpen a plan/design, concurrently generating docs (ADRs/glossary). Use when
  the user types /grill-with-docs to be grilled and have resolved terms and decisions written down as
  they settle. Requires the architecture plugin.
disable-model-invocation: true
---

> Adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) — see `THIRD-PARTY-LICENSES.md`.

# Grill With Docs

Requires the `architecture` plugin for `architecture:domain-modeling`. If that skill is not available, stop and tell the user to enable `architecture` or run `/grill-me` instead.

Execute a `productivity:grilling` session while simultaneously applying the `architecture:domain-modeling` skill — capture resolved terms in the glossary files and layout that skill defines and offer ADRs inline as they surface, instead of batching documentation for after the interview.

These writes are the one exception to the `grilling` completion rule: record a term, or write an ADR the user accepts, once it is settled, even while other branches stay open. Everything else the plan calls for (code, tickets, other files) still waits until the frontier is empty and the user confirms shared understanding.
