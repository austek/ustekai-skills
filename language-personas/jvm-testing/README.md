# JVM Testing

Test rules shared across JVM languages, designed for AI agents and LLMs.

## Overview

This skill provides 16 rules in 4 categories:

| Category | Prefix | Impact | Rules |
|----------|--------|--------|-------|
| JUnit 5 Structure | `junit5-structure-` | HIGH | 5 |
| AssertJ Assertions | `assertj-` | HIGH | 4 |
| Testcontainers | `testcontainers-` | HIGH | 3 |
| Parameterized Tests | `parametrized-` | MEDIUM | 4 |

## Rules

### JUnit 5 Structure (HIGH)
- `junit5-structure-aaa-pattern` - Structure tests with arrange-act-assert
- `junit5-structure-display-name` - Use @DisplayName for human-readable test names
- `junit5-structure-lifecycle-annotations` - Use lifecycle annotations for shared setup and teardown
- `junit5-structure-nested-test-classes` - Group related tests with @Nested
- `junit5-structure-one-assertion-concept` - Assert one behavioral concept per test

### AssertJ Assertions (HIGH)
- `assertj-assertthatthrownby` - Assert exceptions with assertThatThrownBy
- `assertj-extracting-for-collections` - Use extracting to assert on collection elements' fields
- `assertj-fluent-over-junit-asserts` - Prefer AssertJ's fluent assertions over JUnit's assertEquals
- `assertj-soft-assertions` - Use SoftAssertions to report every failure in one run

### Testcontainers (HIGH)
- `testcontainers-container-reuse` - Reuse containers across a test run instead of restarting per class
- `testcontainers-lifecycle-scope` - Match container lifecycle scope to what the container represents
- `testcontainers-wait-strategy-explicit` - Declare an explicit wait strategy for every container

### Parameterized Tests (MEDIUM)
- `parametrized-csv-source` - Use @CsvSource for compact scalar argument tables
- `parametrized-enum-source` - Use @EnumSource to cover a whole enum's cases
- `parametrized-method-source` - Use @MethodSource for complex parameterized arguments
- `parametrized-readable-display-names` - Give parameterized tests readable display names

## Structure

```
jvm-testing/
├── SKILL.md
├── metadata.json
├── README.md
├── review.md
└── rules/
    ├── _sections.md
    ├── _template.md
    └── <prefix>-<name>.md
```

## Applicability

The JUnit 5, AssertJ and parameterized-test rules apply to Java and Kotlin tests. The Testcontainers rules apply to any JVM test that starts a container. Framework wiring (Spring `@ServiceConnection`, Ktor `testApplication`) is covered in [spring-standards](../spring-standards/SKILL.md) and [ktor-standards](../ktor-standards/SKILL.md).

## Related

- [java-testing](../java-testing/SKILL.md), [kotlin-testing](../kotlin-testing/SKILL.md), [scala-testing](../scala-testing/SKILL.md)
