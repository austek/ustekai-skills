---
name: typescript-testing
description: TypeScript and React test-writing practices covering behavior assertions, user events, async waits and mocking. Use when writing, reviewing, or refactoring TypeScript or JavaScript tests.
paths:
  - "**/*.test.ts"
  - "**/*.test.tsx"
  - "**/*.spec.ts"
  - "**/*.spec.tsx"
  - "**/*.test.js"
  - "**/*.test.jsx"
  - "**/*.spec.js"
  - "**/*.spec.jsx"
---

# TypeScript Testing

The repo's own test rules and runner win over this skill.

## Principles

- Assert what the user can observe, through roles and accessible names.
- Drive the component with user events, not direct handler calls.
- Wait on a condition, never on a fixed delay.
- Mock at the network or module boundary, with the real shape.

## Review
Use [review.md](review.md) to review changed tests.

## See Also
- [typescript-coding-standards](../typescript-coding-standards/SKILL.md)
