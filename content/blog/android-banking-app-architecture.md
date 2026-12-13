---
title: "Android banking app architecture with Kotlin and MVVM"
searchTitle: "Android Banking App Architecture with Kotlin"
date: 2026-12-13
category: Architecture
slug: android-banking-app-architecture
description: "A digital banking Android team lead walks through a statement screen, Gradle module boundaries and a Kotlin test for empty, failed and successful reads."
tags: [Android app architecture, Kotlin, MVVM, digital banking, fintech, multi-module Android]
cover:
  type: image
  src: assets/banking-android-modules.png
  alt: "The statements UI and data modules depend on a small contract. The Android app supplies the concrete implementation."
---

A customer opens a bank statement and sees an empty list. There are two plausible explanations. The account has no entries for this period, or the app failed to load them. If a data layer turns both outcomes into `emptyList()`, the Android developer building the screen has no way to tell them apart.

I led Android development on NAP, Bank Maskan’s digital banking app at Navaco, from the initial design through internal beta. I mentored two developers and worked with a multi-module codebase using Clean Architecture and MVVM.

What follows is a small teaching example of how I would divide a feature among a team. The names, sample data and code here are illustrative. They describe a design decision without exposing any bank source code or internal APIs.

## Which module owns a bank statement?

Start with one decision the UI needs to make. Did the read succeed? A successful statement can contain any number of rows, including zero. A failed read needs its own outcome, even if a particular endpoint happens to respond with no body.

I would agree on that distinction before splitting the implementation between developers. It gives the UI developer a fake to work with and the data developer a clear mapping to implement.

| Gradle module | Owns | Can depend on |
| --- | --- | --- |
| `:statements:contract` | Rows, read outcomes and the reader interface | Kotlin |
| `:statements:data` | Adapt a response to the contract | Contract and network client |
| `:statements:ui` | ViewModel and screen states | Contract and Android UI libraries |
| `:app` | Create the reader and connect it to the UI | Data and UI modules |

The arrows in the diagram show source dependencies. At runtime a screen asks the reader for a statement. At compile time the screen only knows the interface. Replacing the response format should usually change one adapter, leaving the screen and its tests alone.

## A small contract in Kotlin

This sample uses an opaque row label and a period. A real statement reader also needs an account and a session. Assume the reader below is already bound to the selected account.

```kotlin title="StatementReader.kt"
data class Row(val label: String)

sealed interface Read {
    data class Success(val rows: List<Row>) : Read
    data object Unavailable : Read
}

fun interface StatementReader {
    suspend fun load(period: String): Read
}
```

Keep the decision about how to present an empty period in the UI module. For instance, the app may offer to open the previous month when there is no activity. A service failure needs a retry for the current month.

```kotlin title="StatementUi.kt"
sealed interface StatementUi {
    data object Loading : StatementUi
    data object EmptyPeriod : StatementUi
    data object Retry : StatementUi
    data class Content(val rows: List<Row>) : StatementUi
}

fun Read.toUi(): StatementUi = when (this) {
    Read.Unavailable -> StatementUi.Retry
    is Read.Success -> if (rows.isEmpty()) {
        StatementUi.EmptyPeriod
    } else {
        StatementUi.Content(rows)
    }
}
```

The ViewModel can publish `Loading` when the user chooses a period, call the reader and then publish the mapped result. A Compose screen or an existing XML view can render those same states. Keep request ordering in the state owner if the user can change months quickly. The [crypto balance demo](/blog/android-crypto-app-ui-state/) shows why that matters.

## A test you can run before the API exists

Paste all three blocks into one Kotlin file. The test only needs the Kotlin standard library. If someone later changes the mapping to return an empty statement for a failed read, the second check fails.

```kotlin title="StatementExample.kt"
fun main() {
    val none = Read.Success(emptyList())
    val rows = listOf(Row("Example entry"))

    check(none.toUi() == StatementUi.EmptyPeriod)
    check(Read.Unavailable.toUi() == StatementUi.Retry)
    check(Read.Success(rows).toUi() == StatementUi.Content(rows))
}
```

What does this leave untested? An adapter could still turn a network failure into `Success(emptyList())`. That would make the UI tests pass while the product is broken. Add a separate adapter test using a failing fake service, and verify that the reader returns `Unavailable`. Another useful test sends a successful response with no rows. Those two cases should travel different paths all the way to the screen.

## When is another Gradle module worth it?

For a small team, the cost of a new module includes its build script, dependency wiring and the extra work of moving a type after the first design changes. I would keep UI and data in separate packages within one feature until there is a concrete reason to enforce the boundary.

Here is a review I use for the example. Ask one developer to change how the service names its fields. Ask another to replace the empty screen with a link to the previous period. If both need to edit the same model, look at the contract. If they can ship the changes independently, the boundary is doing useful work.

For a public Kotlin project with real Gradle files, compare [KmpBase’s module list](https://github.com/ehsankolivand/KmpBase/blob/5ab5a5e292717b76934b5f218d103118e0b6f761/settings.gradle.kts) with the [Android modularization guide](https://developer.android.com/topic/modularization/patterns). KmpBase groups several shared responsibilities under `core`. The four modules above show a feature-first option for the statement example. Both choices get easier to review once you can name the change that should stay local.

## More notes

- [[android-crypto-app-ui-state]]
- [[agentic-ai-android-development]]
