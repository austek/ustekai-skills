---
name: typescript-coding-standards
description: TypeScript and React coding standards covering type safety at boundaries, effects and state, data fetching, events and accessibility. Use when writing, reviewing, or refactoring TypeScript, JavaScript or React code.
paths:
  - "**/*.ts"
  - "**/*.tsx"
  - "**/*.js"
  - "**/*.jsx"
---

# TypeScript Coding Standards

The repo's own rules and linter config win over this skill.

## Principles

- **Types:** narrow with checks instead of casting. Validate data at trust boundaries. Make invalid states unrepresentable with discriminated unions, and switch over them exhaustively.
- **React:** compute derived values instead of storing them. Use effects only to synchronize with something outside React, and always clean up.
- **Data:** handle loading, error and empty states. Put every input of a request in its cache key.
- **Events and accessibility:** prefer native elements. Keep mouse, keyboard and assistive-technology behavior the same, and manage focus on purpose.

## Review
Use [review.md](review.md) to review a diff.

## See Also
- [typescript-testing](../typescript-testing/SKILL.md)
