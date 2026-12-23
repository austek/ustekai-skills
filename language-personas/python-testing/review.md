# Python test review checklist

For reviewing changed tests. Rules with examples: [SKILL.md](SKILL.md).

| When a test | Verify | Severity |
|---|---|---|
| Covers a fix or new behavior | It fails without the production change | Important |
| Patches a name | It patches where the code looks the name up | Important |
| Uses a mock without `autospec` or `spec` | A wrong signature or misspelled assert cannot pass | Important |
| Expects an exception | `pytest.raises` wraps only the failing call and matches the type or message | Important |
| Is `async` | The runner awaits it | Critical |
| Asserts inside a loop or callback | The assertion is certain to run | Important |
| Changes env, globals or files | A fixture restores them | Important |
| Uses a wide-scope fixture | Tests cannot leak state through it | Important |
| Mocks internal logic | The behavior under test is still exercised | Important |
| Depends on time, order or randomness | The value is fixed | Suggestion |
