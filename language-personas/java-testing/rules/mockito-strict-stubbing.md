---
title: Rely on Mockito's Strict Stubbing
impact: HIGH
impactDescription: catches stale and copy-pasted stubs at test time instead of letting them mask silently
tags: [mockito, strict-stubbing, mockitoextension]
---

# Rely on Mockito's Strict Stubbing [HIGH]

## Description
`MockitoExtension` runs with `Strictness.STRICT_STUBS` by default. (`MockitoJUnitRunner` defaults to the weaker `Strict` mode, which reports unused stubs only; use `MockitoJUnitRunner.StrictStubs` for the full check.) Two checks come with it. First, any stub set up with `when(...).thenReturn(...)` that no test invocation actually consumes fails the test with `UnnecessaryStubbingException` — a leftover stub from a copy-pasted test, or one that no longer matches after a refactor, is reported instead of silently sitting there. Second, if the code under test calls a stubbed method with arguments that match none of its stubs, Mockito usually raises `PotentialStubbingProblem` rather than quietly returning the type's default value (`null`, `0`, empty `Optional`) and letting the test fail somewhere downstream with a confusing NPE. This check is a heuristic: it stays silent when a matching call already used the stub, and for calls made from the test's own source file.

Without strict stubbing (bare `Mockito.mock()` calls with no extension, or `Strictness.LENIENT`), unused and mismatched stubs are invisible. A test can pass while asserting nothing meaningful about the interaction it claims to cover, because the stub it depends on was never actually exercised. Strict stubbing turns that into an immediate, specific failure at the point of the mistake instead of a slow leak of test confidence.

Always wire mocks through `@ExtendWith(MockitoExtension.class)` with `@Mock` fields, not manual `Mockito.mock()` calls in `@BeforeEach`, to get this validation automatically. When a stub is genuinely shared across several tests and only some of them will consume it, either move it into the individual tests that need it, or opt one stub out explicitly with `lenient().when(...)` — a deliberate, visible exception, not a blanket downgrade of the whole test class's strictness.

## Bad Example
```java
class OrderServiceTest {
    OrderRepository repository = Mockito.mock(OrderRepository.class); // no extension: no strict checks

    @BeforeEach
    void setUp() {
        when(repository.findById("o-1")).thenReturn(Optional.of(order1));
        when(repository.findById("o-2")).thenReturn(Optional.of(order2)); // unused by most tests, never flagged
    }
}
```

## Good Example
```java
@ExtendWith(MockitoExtension.class)
class OrderServiceTest {
    @Mock OrderRepository repository;
    @InjectMocks OrderService service;

    @Test
    void loadsOrderById() {
        when(repository.findById("o-1")).thenReturn(Optional.of(order1));

        Order found = service.load("o-1");

        assertThat(found).isEqualTo(order1);
    }
}
```

## Notes
- `MockitoExtension` reports `UnnecessaryStubbingException` after each test, failing the test that left the stub unused; `MockitoJUnitRunner` reports it once per class, after all tests ran.
- `PotentialStubbingProblem` triggers only when a stubbed method is called with different arguments; a stubbed method that is never called surfaces via `UnnecessaryStubbingException` instead.
- Prefer fixing the test over reaching for `lenient()` — an unused stub is almost always a sign the test's arrange section drifted from what it actually exercises.

## References
- [Mockito — Strictness](https://javadoc.io/doc/org.mockito/mockito-core/latest/org/mockito/quality/Strictness.html)
- [Mockito JUnit 5 Extension — Javadoc](https://javadoc.io/doc/org.mockito/mockito-junit-jupiter/latest/org/mockito/junit/jupiter/MockitoExtension.html)
