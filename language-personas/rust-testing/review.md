# Rust test review checklist

For reviewing changed tests. Rules with examples: [SKILL.md](SKILL.md).

| When a test | Verify | Severity |
|---|---|---|
| Covers a fix or new behavior | It fails without the production change | Important |
| Uses `#[should_panic]` | `expected` pins the panic; it matches a substring, so setup cannot panic with that text | Important |
| Asserts `is_err()` | It checks which error | Important |
| Is async | It uses the async test attribute and awaits every future | Important |
| Waits for concurrent work | It joins or synchronizes, with no sleep | Important |
| Sets env vars or the current directory | It cannot race other tests in the same process | Important |
| Is `#[ignore]` or behind a feature or OS `cfg` | CI still runs it | Important |
| Sets mock expectations | Call counts are set where they matter | Suggestion |
