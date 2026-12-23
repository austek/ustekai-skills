# JVM integration test review checklist

For reviewing tests that start real dependencies. Rules with examples: [SKILL.md](SKILL.md).

| When a test | Verify | Severity |
|---|---|---|
| Starts a container | An explicit wait strategy proves readiness, not only an open port | Important |
| Shares a container across tests | Each test cleans up or isolates its data | Important |
| Binds a port or a name | It is dynamic, so parallel runs do not collide | Important |
| Pins an image | The tag is fixed and matches production's major version | Suggestion |
| Is skipped when Docker is missing | CI still runs it | Important |
