---
title: Enforce Invariants With a Smart Constructor, Not a Public Constructor
impact: HIGH
impactDescription: makes constructing an invalid value a compile-time impossibility instead of a runtime bug
tags: [api-design, smart-constructors, validation, invariants]
---

# Enforce Invariants With a Smart Constructor, Not a Public Constructor [HIGH]

## Description
A type is only as trustworthy as its construction path: `final case class Email(value: String)` lets any caller write `Email("not-an-email")` and get back a perfectly well-typed, perfectly invalid value. Every function that later receives an `Email` then has to choose between trusting a type that doesn't actually guarantee anything, or re-validating the string itself — which defeats the point of having a dedicated type at all. A smart constructor closes that gap: make the primary constructor `private` so `new Email(...)` (and the case class's auto-generated `apply`) is unreachable from outside the type, and expose a companion method that validates the input and returns `Either[E, Email]` (`error-handling-either-for-domain-errors`) — `Left` for invalid input, `Right(email)` once the invariant genuinely holds.

Once construction is gated this way, holding a value of type `Email` anywhere in the codebase is itself proof the invariant was checked — there is no second, unvalidated way to produce one. This is what makes the type worth having: a function taking an `Email` parameter never needs to re-validate it, unlike a function taking a raw `String`. Reserve this pattern for types with a genuine invariant to enforce (well-formed input, a bounded numeric range, a non-empty collection) — a case class with no constraints on its fields gets nothing from a private constructor and just adds ceremony.

## Bad Example
```scala
final case class Email(value: String)

Email("not-an-email") // compiles: nothing enforces the invariant
```

## Good Example
```scala
final case class Email private (value: String):
  def domain: String = value.split("@").last

object Email:
  def parse(raw: String): Either[String, Email] =
    Either.cond(raw.contains("@"), new Email(raw), s"invalid email: $raw")

Email.parse("not-an-email") // Left("invalid email: not-an-email")
Email.parse("ada@example.com") // Right(Email(ada@example.com))
```

## Notes
- In Scala 3 (and Scala 2 with the flags below), marking a case class's primary constructor `private` also privatizes its compiler-generated companion `apply` — `Email(raw)` from outside the type no longer compiles, only `Email.parse(raw)` does.
- In Scala 3 the generated `copy` takes the constructor's access too, so `email.copy(value = "invalid")` no longer compiles outside the type. Scala 2.13 keeps `copy` and `apply` public unless compiled with `-Xsource:3` on 2.13.12 and earlier, `-Xsource:3-cross` on 2.13.13, or `-Xsource:3 -Xsource-features:case-apply-copy-access` (or `-Xsource:3-cross`) on 2.13.14+. Without those flags, define a private `copy` in the class body and a private `apply` in the companion (the compiler skips generating either once you've written your own).
- `api-design-opaque-types-for-domain-primitives` covers giving the wrapped value a distinct, zero-cost type; combine the two when a primitive needs both nominal distinctness and a validated invariant.
- Prefer this over throwing from a public constructor (`error-handling-no-throw-for-control-flow`) — an invalid `Email` should be an ordinary `Left`, not an exception the caller has to know to catch.

## References
- [Scala 3 Book — Case Classes](https://docs.scala-lang.org/scala3/book/domain-modeling-tools.html#case-classes)
