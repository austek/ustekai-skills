---
title: Fail the Build on Unused Imports with -Wunused, Not the Legacy -Ywarn-unused Name
impact: MEDIUM
impactDescription: dead imports fail compilation immediately on Scala 3, instead of a stale -Ywarn-unused flag being ignored
tags: [compiler-flags, wunused, scala3, unused-imports]
---

# Fail the Build on Unused Imports with -Wunused, Not the Legacy -Ywarn-unused Name [MEDIUM]

## Description
The unused-code warning family is `-Wunused` on both Scala 2.13 and Scala 3: Scala 2.13 renamed Scala 2.12's `-Ywarn-unused`/`-Ywarn-unused:imports,privates,locals,params` to `-Wunused` and keeps the old spelling only as a deprecated alias, and Scala 3 (from 3.3.0) accepts only `-Wunused`, with the same per-category granularity: `-Wunused:imports`, `-Wunused:privates`, `-Wunused:locals`, `-Wunused:params`, `-Wunused:implicits`, and the shorthand `-Wunused:all` enabling every category at once. A project migrated to Scala 3 that kept the old `-Ywarn-unused` flag name in `scalacOptions` gets only `bad option '-Ywarn-unused:imports' was ignored` in the build output, and the unused-import check does not run.

`-Wunused:imports` alone only warns; combine it with `-Xfatal-warnings` (see [`compiler-flags-xfatal-warnings`](compiler-flags-xfatal-warnings.md)) — or the narrower `-Wconf:cat=unused:e` if other warning categories should stay non-fatal — to actually fail the build on a dead import rather than merely reporting it. `RemoveUnused` in Scalafix reads these same diagnostics to decide what it's allowed to delete (see [`scalafix-removeunused-rule`](scalafix-removeunused-rule.md)), so this flag isn't only a warning source — it's also a prerequisite for that rule's automated pruning.

## Bad Example
```scala
// build.sbt — legacy flag name on a Scala 3 project; ignored with a "bad option" warning, no unused-import check
scalacOptions += "-Ywarn-unused:imports"
```

## Good Example
```scala
// build.sbt
scalacOptions ++= Seq("-Wunused:imports", "-Xfatal-warnings")
```

## Notes
- `-Wunused:all` (available since Scala 3.3.0) enables every unused-code category in one flag, equivalent to listing `imports,privates,locals,params,implicits` explicitly.
- Verify any flag copied from an older Scala 2 build against the current Scala 3 options reference before assuming it still applies — several `-Y`-prefixed flags were renamed to `-W`-prefixed ones, not merely carried over.
- A build cross-compiling 2.13 and 3.x (see [`build-cross-scala-version-support`](build-cross-scala-version-support.md)) can share `-Wunused:imports`, since both versions accept it; scope only the flags whose names differ per Scala version.

## References
- [Scala 3 — Compiler Options: Scala 2 vs Scala 3](https://docs.scala-lang.org/scala3/guides/migration/options-lookup.html)
