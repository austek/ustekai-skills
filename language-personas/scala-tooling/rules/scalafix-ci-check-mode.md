---
title: Run scalafixAll --check on CI, Never Write Mode
impact: HIGH
impactDescription: a scalafix violation fails the visible PR diff instead of being silently auto-fixed and merged as-is by the CI job itself
tags: [scalafix, ci, sbt-scalafix, check-mode]
---

# Run scalafixAll --check on CI, Never Write Mode [HIGH]

## Description
`sbt scalafixAll` applies every configured rule's fixes in place and exits `0` regardless of whether it changed anything — the same asymmetry as running plain `scalafmt` on CI (see [`scalafmt-ci-check-mode`](scalafmt-ci-check-mode.md)). `sbt "scalafixAll --check"` instead reports what would change and exits non-zero if anything would, without touching any file, which is what turns a scalafix violation into a build failure a reviewer actually sees on the PR.

Semantic rules need SemanticDB output from a real compile (see [`scalafix-semantic-rules-require-semanticdb`](scalafix-semantic-rules-require-semanticdb.md)). sbt-scalafix triggers that compile itself, with `-Xfatal-warnings` relaxed, before it runs semantic rules, so no separate `sbt compile` step is required. A SemanticDB error on CI means `semanticdbEnabled` is not set for the build, not that a compile step is missing — it has nothing to do with an actual rule violation and is easy to misread as "scalafix is broken."

## Bad Example
```yaml
# CI — mutates in place and always exits 0; violations merge silently
- run: sbt scalafixAll
```

## Good Example
```yaml
# CI
- run: sbt "scalafixAll --check"
```

## Notes
- `scalafixAll` covers both `Compile` and `Test` sources in one invocation; `scalafix` alone targets a single configuration.
- Keep a local pre-commit or pre-push hook running `sbt scalafixAll` (write mode) so violations are fixed before CI's check mode ever sees them.
- Running `sbt compile` in an earlier CI step is still useful to report compile errors separately from scalafix violations; it is an ordering choice, not a requirement.

## References
- [Scalafix — Continuous Integration](https://scalacenter.github.io/scalafix/docs/users/installation.html#sbt)
