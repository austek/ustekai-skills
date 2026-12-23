# Section Definitions

## JUnit 5 Structure (junit5-structure)
**Impact:** HIGH

Structure JUnit 5 tests for clarity: one behavior per test, explicit lifecycle, readable names.

**Rules:**
- `junit5-structure-aaa-pattern` - Structure tests with arrange-act-assert
- `junit5-structure-display-name` - Use @DisplayName for human-readable test names
- `junit5-structure-lifecycle-annotations` - Use lifecycle annotations for shared setup and teardown
- `junit5-structure-nested-test-classes` - Group related tests with @Nested
- `junit5-structure-one-assertion-concept` - Assert one behavioral concept per test

## AssertJ Assertions (assertj)
**Impact:** HIGH

Write fluent, complete AssertJ assertions instead of terse JUnit asserts.

**Rules:**
- `assertj-assertthatthrownby` - Assert exceptions with assertThatThrownBy
- `assertj-extracting-for-collections` - Use extracting to assert on collection elements' fields
- `assertj-fluent-over-junit-asserts` - Prefer AssertJ's fluent assertions over JUnit's assertEquals
- `assertj-soft-assertions` - Use SoftAssertions to report every failure in one run

## Testcontainers (testcontainers)
**Impact:** HIGH

Run real dependencies in tests with correctly scoped container lifecycle and explicit wait strategies.

**Rules:**
- `testcontainers-container-reuse` - Reuse containers across a test run instead of restarting per class
- `testcontainers-lifecycle-scope` - Match container lifecycle scope to what the container represents
- `testcontainers-wait-strategy-explicit` - Declare an explicit wait strategy for every container

## Parameterized Tests (parametrized)
**Impact:** MEDIUM

Replace duplicated test methods with parameterized sources and readable case names.

**Rules:**
- `parametrized-csv-source` - Use @CsvSource for compact scalar argument tables
- `parametrized-enum-source` - Use @EnumSource to cover a whole enum's cases
- `parametrized-method-source` - Use @MethodSource for complex parameterized arguments
- `parametrized-readable-display-names` - Give parameterized tests readable display names
