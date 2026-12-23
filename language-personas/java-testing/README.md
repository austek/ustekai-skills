# Java Testing

Test-writing best practices for Mockito, fixtures and test doubles, designed for AI agents and LLMs to write readable, maintainable, and trustworthy tests.

## Overview

This skill provides 13 rules across 3 categories. JUnit 5, AssertJ, parameterized-test and Testcontainers rules live in [jvm-testing](../jvm-testing/SKILL.md).

| Category | Prefix | Impact | Rules |
|----------|--------|--------|-------|
| Mockito | `mockito-` | HIGH | 6 |
| Fixtures | `fixtures-` | HIGH | 4 |
| Test Doubles | `test-doubles-` | MEDIUM | 3 |

## Structure

```
skills/java-testing/
├── SKILL.md              # Skill overview with all rule summaries
├── metadata.json         # Metadata (version, description)
├── README.md             # This file
└── rules/
    ├── _sections.md      # Section definitions
    ├── _template.md      # Rule template
    ├── mockito-*.md        # Mockito rules
    ├── fixtures-*.md       # Fixtures rules
    └── test-doubles-*.md   # Test Doubles rules
```

## Rules

### Mockito (HIGH)
- `mockito-argument-captor` - Use ArgumentCaptor to inspect call arguments
- `mockito-avoid-mocking-value-objects` - Never mock value objects
- `mockito-mock-boundaries-only` - Mock only architectural boundaries
- `mockito-spy-sparingly` - Use @Spy sparingly
- `mockito-strict-stubbing` - Rely on Mockito's strict stubbing
- `mockito-verify-behavior-not-implementation` - Verify behavior, not implementation

### Fixtures (HIGH)
- `fixtures-avoid-shared-mutable-fixtures` - Avoid shared mutable fixtures
- `fixtures-builder-for-test-data` - Use a test-data builder instead of telescoping constructors
- `fixtures-extension-for-shared-setup` - Extract cross-cutting setup into a JUnit extension
- `fixtures-test-instance-per-method-default` - Leave test instance lifecycle at per-method default

### Test Doubles (MEDIUM)
- `test-doubles-dummy-stub-mock-distinction` - Know the difference between dummy, stub, and mock
- `test-doubles-fake-over-mock` - Prefer a fake over a mock for stateful collaborators
- `test-doubles-no-mocking-what-you-dont-own` - Don't mock types you don't own

## Related

- [java-coding-standards](../java-coding-standards/README.md) - General Java coding standards and best practices
- [java-tooling](../java-tooling/README.md) - Static analysis, CI quality gate, and formatting rules

## Usage

This skill is automatically applied when working with test files (`src/test/**`, `*Test.java`, `*Tests.java`).
