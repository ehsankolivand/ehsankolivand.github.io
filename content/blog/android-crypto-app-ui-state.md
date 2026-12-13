---
title: "How to handle stale balances in Android crypto apps"
searchTitle: "Handling Stale Balances in Android Crypto Apps"
date: 2026-12-13
category: Crypto
slug: android-crypto-app-ui-state
description: "Try a delayed balance response in a crypto app demo. Use a Kotlin reducer to protect Jetpack Compose UI state during refreshes and account changes."
tags: [Android, crypto app development, Kotlin, Jetpack Compose, MVI, DeFi]
cover:
  type: image
  src: assets/crypto-balance-state.png
  alt: "Two balance requests return out of order. Response 2 updates the screen and the older response 1 is ignored."
---

The screen says **0.00**. Did the account return a zero balance, did the network fail, or did the user just switch accounts? Those three situations deserve three different screens.

At Nobitex I was the sole Android engineer on the Nobifi DeFi suite for nearly two years. My work covered loans, credit, cards, staking and yield farming. I also worked on the exchange app’s migration from XML and RxJava to Jetpack Compose and MVI.

Here is a small example of the kind of UI problem that matters in a crypto app. It uses fictional balances and a local simulation. The code is written for this article and contains no exchange code or customer data.

## Try two replies in the wrong order

Imagine two refreshes for account A. Request 1 starts first, request 2 completes first and the screen shows **2.50**. Now the old response arrives with **1.25**. A screen that assigns every successful response to its balance will quietly go backwards.

The rule for this demo is simple. **Only a response for the active account and its latest pending request may update the screen.** Once a request finishes, a duplicate response for it does nothing.

<!--BALANCE-DEMO-->

| Event | Visible balance | Reason |
| --- | --- | --- |
| Open account A and start request 1 | Loading | No response yet |
| Refresh A with request 2 | Loading | Request 2 takes priority |
| Request 2 returns 2.50 | 2.50 | Current request succeeds |
| Request 1 returns 1.25 | 2.50 | Older response ignored |
| Switch to account B | Loading | Clear A immediately |
| B returns 0.00 | 0.00 | The server explicitly reported zero |

The hardest case is often **A → B → A**. Checking just the account lets the very first A response through after the return trip. A request identifier that survives account changes closes that gap.

## A Kotlin reducer for balance UI state

This example stores a formatted string to keep the lesson about ordering. It never uses the value for arithmetic. Each read gets a unique ID over the lifetime of a single state owner. Process these events serially, for example in a screen’s ViewModel on the main thread.

```kotlin title="Balance.kt"
data class Request(val account: String, val id: Long)

data class Balance(
    val account: String,
    val pending: Request? = null,
    val display: String? = null,
    val failed: Boolean = false
) {
    fun begin(next: Request) = Balance(
        account = next.account,
        pending = next,
        display = display.takeIf { account == next.account }
    )

    fun finish(reply: Request, value: String?): Balance {
        if (reply != pending || reply.account != account) return this
        return copy(
            pending = null,
            display = value ?: display,
            failed = value == null
        )
    }
}
```

Here `null` means the request failed. The string `"0.00"` is a valid result. Starting a refresh of the same account keeps its previous value, so the layout can show it alongside a refresh indicator. Starting a different account clears that value in the same state transition.

## Test a return to the original account

Run this together with the previous block in a Kotlin file. The late reply belongs to the right account and carries the wrong request ID.

```kotlin title="BalanceExample.kt"
fun main() {
    val first = Request("A", 1)
    val next = Request("A", 2)
    val other = Request("B", 3)
    val back = Request("A", 4)

    var state = Balance("A").begin(first).begin(next)
    state = state.finish(next, "2.50")
    check(state.finish(first, "1.25") == state)
    check(state.finish(next, "9.99") == state)

    state = state.begin(other)
    check(state.display == null)
    state = state.begin(back)
    check(state.finish(first, "1.25") == state)
    check(state.finish(other, null) == state)

    state = state.finish(back, "0.00")
    check(state.display == "0.00" && !state.failed)
    val retry = Request("A", 5)
    state = state.begin(retry).finish(retry, null)
    check(state.failed && state.display == "0.00")
}
```

## What the Compose screen should show

Give the composable a single state value. Keep the network request outside the composable so a recomposition only redraws the current snapshot. These are the cases I would put in Compose previews.

- **No value, request pending.** Show a loading indicator with a text label.
- **Value present, request pending.** Keep the value visible and label it “Refreshing”.
- **No value, request failed.** Show “Balance unavailable” and a retry action.
- **Value present, refresh failed.** Mark it “Last known balance” and offer a retry. Avoid presenting a cached number as current.
- **Value present, request finished.** Display the amount, including an explicit zero.

If the screen has multiple assets, networks or signed-in sessions, include those identities in the request key. Clear the state on sign-out. Cancelling obsolete work can reduce wasted network traffic, but this reducer still checks what arrives.

One limit is worth a test of its own. A newer request can receive an older server snapshot. Request IDs only tell you the order in which the client asked. If the service provides a version for the same account and asset, compare that too. Without one, this example cannot promise server-side freshness.

For a migration, I would exercise the reducer with both the existing View and the new Compose screen. Android’s [incremental Compose migration guide](https://developer.android.com/develop/ui/compose/migrate/strategy) and [UI layer guide](https://developer.android.com/topic/architecture/ui-layer) describe the two pieces. For the surrounding module boundaries, see [a digital banking app architecture example](/blog/android-banking-app-architecture/).

## More notes

- [[android-banking-app-architecture]]
- [[compose-multiplatform-1-12-ios-fixes]]
