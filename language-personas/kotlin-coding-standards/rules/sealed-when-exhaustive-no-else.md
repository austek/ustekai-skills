---
title: Use Exhaustive when Over Sealed Types With No else Branch
impact: HIGH
impactDescription: adding a variant becomes a compile error at every unhandled site
tags: [sealed, when, type-safety]
---

# Use Exhaustive when Over Sealed Types With No else Branch [HIGH]

## Description
A `when` over a `sealed` class, interface, `enum` or `Boolean` must cover every case, as an expression and, since Kotlin 1.7, as a statement too. An `else` branch hides new variants. Omit it so the compiler flags every site when a direct subtype is added. The guarantee covers only subtypes the compiler can tell apart: an `is A` branch for an open or non-sealed subtype `A` also matches any future subtype of `A`, so adding one raises no error.

## Bad Example
```kotlin
sealed interface UiState {
    data object Loading : UiState
    data class Success(val data: String) : UiState
    data class Failure(val error: Throwable) : UiState
}

fun label(state: UiState): String = when (state) {
    is UiState.Loading -> "loading"
    else -> "other" // new variants silently land here
}
```

## Good Example
```kotlin
sealed interface UiState {
    data object Loading : UiState
    data class Success(val data: String) : UiState
    data class Failure(val error: Throwable) : UiState
}

fun label(state: UiState): String = when (state) {
    UiState.Loading -> "loading"
    is UiState.Success -> "ready"
    is UiState.Failure -> "failed"
}
```

## Notes
- Use `data object` for stateless variants.
- A `when` over an open type, `Int` or `String` cannot be exhaustive, so as an expression it needs `else` (a statement needs none); model the subject as a sealed type or enum to get the compile-time check.

## References
- [Sealed classes and interfaces](https://kotlinlang.org/docs/sealed-classes.html)
