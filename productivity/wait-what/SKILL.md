---
name: wait-what
description: >-
  Re-pitch the last response in simplified language. Use when the user types /wait-what because they did
  not understand the previous answer.
disable-model-invocation: true
---

> Adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) — see `THIRD-PARTY-LICENSES.md`.

Stop. I do not understand your last response. Re-pitch it: provide context, use ASD-STE100 Simplified Technical English, and, if the project has a `CONTEXT.md`, apply its ubiquitous language; with a `CONTEXT-MAP.md`, use the `CONTEXT.md` of the context it points to.
