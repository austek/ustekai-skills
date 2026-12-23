# Section Definitions

## Mockito (mockito)
**Impact:** HIGH

Mock only architectural boundaries, with strict, verifiable stubbing.

**Rules:**
- `mockito-argument-captor` - Use ArgumentCaptor to inspect call arguments
- `mockito-avoid-mocking-value-objects` - Never mock value objects
- `mockito-mock-boundaries-only` - Mock only architectural boundaries
- `mockito-spy-sparingly` - Use @Spy sparingly
- `mockito-strict-stubbing` - Rely on Mockito's strict stubbing
- `mockito-verify-behavior-not-implementation` - Verify behavior, not implementation

## Fixtures (fixtures)
**Impact:** HIGH

Build and share test data and setup without hidden shared mutable state.

**Rules:**
- `fixtures-avoid-shared-mutable-fixtures` - Avoid shared mutable fixtures
- `fixtures-builder-for-test-data` - Use a test-data builder instead of telescoping constructors
- `fixtures-extension-for-shared-setup` - Extract cross-cutting setup into a JUnit extension
- `fixtures-test-instance-per-method-default` - Leave test instance lifecycle at per-method default

## Test Doubles (test-doubles)
**Impact:** MEDIUM

Choose the right test double for the job and avoid mocking types you don't own.

**Rules:**
- `test-doubles-dummy-stub-mock-distinction` - Know the difference between dummy, stub, and mock
- `test-doubles-fake-over-mock` - Prefer a fake over a mock for stateful collaborators
- `test-doubles-no-mocking-what-you-dont-own` - Don't mock types you don't own
