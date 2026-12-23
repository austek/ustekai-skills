---
name: java-testing
description: Java test-writing best practices covering Mockito, fixtures and test doubles, used with jvm-testing for JUnit 5, AssertJ, parameterized tests and Testcontainers. Use when writing, reviewing, or refactoring Java tests, adding test coverage, or working under src/test.
paths:
  - "src/test/**"
  - "**/*Test.java"
  - "**/*Tests.java"
---

# Java Testing

Java test-writing best practices for Mockito, fixtures and test doubles. Load with [jvm-testing](../jvm-testing/SKILL.md) for JUnit 5 structure, AssertJ, parameterized-test and Testcontainers rules.

## Categories

### Mockito [HIGH]
Mock only architectural boundaries, with strict, verifiable stubbing.

| Rule | Description |
|------|-------------|
| [mockito-argument-captor](rules/mockito-argument-captor.md) | Use ArgumentCaptor to inspect call arguments |
| [mockito-avoid-mocking-value-objects](rules/mockito-avoid-mocking-value-objects.md) | Never mock value objects |
| [mockito-mock-boundaries-only](rules/mockito-mock-boundaries-only.md) | Mock only architectural boundaries |
| [mockito-spy-sparingly](rules/mockito-spy-sparingly.md) | Use @Spy sparingly |
| [mockito-strict-stubbing](rules/mockito-strict-stubbing.md) | Rely on Mockito's strict stubbing |
| [mockito-verify-behavior-not-implementation](rules/mockito-verify-behavior-not-implementation.md) | Verify behavior, not implementation |

### Fixtures [HIGH]
Build and share test data and setup without hidden shared mutable state.

| Rule | Description |
|------|-------------|
| [fixtures-avoid-shared-mutable-fixtures](rules/fixtures-avoid-shared-mutable-fixtures.md) | Avoid shared mutable fixtures |
| [fixtures-builder-for-test-data](rules/fixtures-builder-for-test-data.md) | Use a test-data builder instead of telescoping constructors |
| [fixtures-extension-for-shared-setup](rules/fixtures-extension-for-shared-setup.md) | Extract cross-cutting setup into a JUnit extension |
| [fixtures-test-instance-per-method-default](rules/fixtures-test-instance-per-method-default.md) | Leave test instance lifecycle at per-method default |

### Test Doubles [MEDIUM]
Choose the right test double for the job and avoid mocking types you don't own.

| Rule | Description |
|------|-------------|
| [test-doubles-dummy-stub-mock-distinction](rules/test-doubles-dummy-stub-mock-distinction.md) | Know the difference between dummy, stub, and mock |
| [test-doubles-fake-over-mock](rules/test-doubles-fake-over-mock.md) | Prefer a fake over a mock for stateful collaborators |
| [test-doubles-no-mocking-what-you-dont-own](rules/test-doubles-no-mocking-what-you-dont-own.md) | Don't mock types you don't own |

## Quick Reference

### Mockito
```java
@ExtendWith(MockitoExtension.class)
class OrderServiceTest {
    @Mock PaymentGateway paymentGateway;   // real boundary: external HTTP call
    @InjectMocks OrderService service;

    @Test
    void appliesDiscountToRealOrder() {
        Order order = new Order(List.of(new LineItem("sku-1", Money.of("100.00"))));

        Order discounted = service.applyDiscount(order, Percentage.of(10));

        assertThat(discounted.total()).isEqualTo(Money.of("90.00"));
    }
}
```

### Fixtures
```java
@Test
void appliesDiscountToEligibleOrder() {
    Order order = anOrder().withTotal("100.00").withCustomerTier(Tier.GOLD).build();

    Order discounted = service.applyDiscount(order);

    assertThat(discounted.total()).isEqualByComparingTo("90.00");
}
```

### Test Doubles
```java
class InMemoryOrderRepository implements OrderRepository {
    private final Map<String, Order> store = new HashMap<>();

    @Override public void save(Order order) { store.put(order.id(), order); }
    @Override public Optional<Order> findById(String id) { return Optional.ofNullable(store.get(id)); }
}
```

## See Also
- [Review checklist](../jvm-testing/review.md): use it to review changed tests
- [java-coding-standards](../java-coding-standards/SKILL.md) - General Java coding standards and best practices
- [java-tooling](../java-tooling/SKILL.md) - Static analysis, CI quality gate, and formatting rules
