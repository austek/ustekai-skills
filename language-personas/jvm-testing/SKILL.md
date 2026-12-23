---
name: jvm-testing
description: JVM test practices covering JUnit 5 structure, AssertJ assertions and parameterized tests for Java and Kotlin, plus Testcontainers lifecycle, container reuse and wait strategies for every JVM language. Use alongside java-testing, kotlin-testing or scala-testing when writing, reviewing, or refactoring JVM tests, or when the user asks about integration-test infrastructure on the JVM.
paths:
  - "src/test/**"
  - "src/integrationTest/**"
  - "**/*Test.java"
  - "**/*Tests.java"
  - "**/*Test.kt"
  - "**/*Spec.kt"
---

# JVM Testing

Test rules shared across JVM languages. Load together with the language testing skill. The JUnit 5, AssertJ and parameterized-test categories apply to Java and Kotlin.

## Categories

### JUnit 5 Structure [HIGH]
Structure JUnit 5 tests for clarity: one behavior per test, explicit lifecycle, readable names.

| Rule | Description |
|------|-------------|
| [junit5-structure-aaa-pattern](rules/junit5-structure-aaa-pattern.md) | Structure tests with arrange-act-assert |
| [junit5-structure-display-name](rules/junit5-structure-display-name.md) | Use @DisplayName for human-readable test names |
| [junit5-structure-lifecycle-annotations](rules/junit5-structure-lifecycle-annotations.md) | Use lifecycle annotations for shared setup and teardown |
| [junit5-structure-nested-test-classes](rules/junit5-structure-nested-test-classes.md) | Group related tests with @Nested |
| [junit5-structure-one-assertion-concept](rules/junit5-structure-one-assertion-concept.md) | Assert one behavioral concept per test |

### AssertJ Assertions [HIGH]
Write fluent, complete AssertJ assertions instead of terse JUnit asserts.

| Rule | Description |
|------|-------------|
| [assertj-assertthatthrownby](rules/assertj-assertthatthrownby.md) | Assert exceptions with assertThatThrownBy |
| [assertj-extracting-for-collections](rules/assertj-extracting-for-collections.md) | Use extracting to assert on collection elements' fields |
| [assertj-fluent-over-junit-asserts](rules/assertj-fluent-over-junit-asserts.md) | Prefer AssertJ's fluent assertions over JUnit's assertEquals |
| [assertj-soft-assertions](rules/assertj-soft-assertions.md) | Use SoftAssertions to report every failure in one run |

### Testcontainers [HIGH]
Run real dependencies in tests with correctly scoped container lifecycle and explicit wait strategies.

| Rule | Description |
|------|-------------|
| [testcontainers-container-reuse](rules/testcontainers-container-reuse.md) | Reuse containers across a test run instead of restarting per class |
| [testcontainers-lifecycle-scope](rules/testcontainers-lifecycle-scope.md) | Match container lifecycle scope to what the container represents |
| [testcontainers-wait-strategy-explicit](rules/testcontainers-wait-strategy-explicit.md) | Declare an explicit wait strategy for every container |

### Parameterized Tests [MEDIUM]
Replace duplicated test methods with parameterized sources and readable case names.

| Rule | Description |
|------|-------------|
| [parametrized-csv-source](rules/parametrized-csv-source.md) | Use @CsvSource for compact scalar argument tables |
| [parametrized-enum-source](rules/parametrized-enum-source.md) | Use @EnumSource to cover a whole enum's cases |
| [parametrized-method-source](rules/parametrized-method-source.md) | Use @MethodSource for complex parameterized arguments |
| [parametrized-readable-display-names](rules/parametrized-readable-display-names.md) | Give parameterized tests readable display names |

## Quick Reference

### JUnit 5 Structure
```java
@Test
void discountAppliesToEligibleOrder() {
    Order order = new Order(customerId, List.of(item1, item2));

    order.applyDiscount(discountPolicy);

    assertThat(order.total()).isEqualByComparingTo("90.00");
}
```

### AssertJ Assertions
```java
@Test
void orderTotalsCorrectly() {
    assertThat(order.items()).hasSize(2).extracting(LineItem::sku).contains("sku-1");
    assertThat(order.total()).isEqualByComparingTo("90.00");
}
```

### Testcontainers
```java
GenericContainer<?> app = new GenericContainer<>("my-app:latest")
    .withExposedPorts(8080)
    .waitingFor(Wait.forHttp("/health")
        .forStatusCode(200)
        .withStartupTimeout(Duration.ofSeconds(60)));
app.start(); // blocks until /health actually returns 200
```

### Parameterized Tests
```java
@ParameterizedTest
@CsvSource({
    "100.00, 0.20, 120.00",
    "50.00,  0.10, 55.00"
})
void computesVat(BigDecimal net, BigDecimal rate, BigDecimal expected) {
    assertThat(service.applyVat(net, rate)).isEqualByComparingTo(expected);
}
```

## See Also
- [Review checklist](review.md): use it to review changed tests
- [java-testing](../java-testing/SKILL.md), [kotlin-testing](../kotlin-testing/SKILL.md), [scala-testing](../scala-testing/SKILL.md)
- [jvm-coding-standards](../jvm-coding-standards/SKILL.md)
