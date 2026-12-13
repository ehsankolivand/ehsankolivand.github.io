---
title: "Agentic AI for Android developers with Kotlin Multiplatform"
searchTitle: "Agentic AI for Android Developers"
date: 2026-12-13
category: Tooling
slug: agentic-ai-android-development
description: "Trace a Kotlin change across eight files in KmpBase. See the task brief, the two files an AI coding agent can edit and the test that proves the change."
tags: [Agentic AI, Android development, Kotlin Multiplatform, coding agents, context engineering]
cover:
  type: image
  src: assets/agentic-android-scope.png
  alt: "Eight Kotlin files grouped by role. Two are candidates for edits, two define clock behavior and four verify platform wiring."
---

A search for a clock in my Kotlin Multiplatform project turns up eight files. For the change below, I would allow an AI coding agent to edit two. The other six explain why the change is safe to keep small.

At Radib I work on Android tooling, module structure and code generation. For this walkthrough I’m using [a fixed revision of my public KmpBase project](https://github.com/ehsankolivand/KmpBase/tree/5ab5a5e292717b76934b5f218d103118e0b6f761). You can inspect the same files, try the task with a coding agent, and review its diff against the same criteria.

## The change in one sentence

Let a test simulate a change of time zone while the instant on the clock stays the same.

Imagine testing the date on a statement. At 00:30 UTC on January 1, the same instant still falls on December 31 in a zone five hours behind UTC. Advancing a clock to test this would change two things at once. The test needs to control them independently.

The public [ClockSeam interface](https://github.com/ehsankolivand/KmpBase/blob/5ab5a5e292717b76934b5f218d103118e0b6f761/core/platform/src/commonMain/kotlin/io/github/ehsankolivand/kmpbase/core/platform/ClockSeam.kt) already exposes `now()` and `currentZone()`. Its production implementation asks the system for both. The [test clock](https://github.com/ehsankolivand/KmpBase/blob/5ab5a5e292717b76934b5f218d103118e0b6f761/core/testing/src/commonMain/kotlin/io/github/ehsankolivand/kmpbase/core/testing/TestClock.kt) lets a test change the instant but takes its zone as a read-only constructor property.

That last detail decides the scope. Only tests need a new way to set the zone.

## How to build a context map for a coding agent

Run this from the root of the pinned checkout. It lists files, so multiple matches inside one file count once.

```bash
git grep -lE 'ClockSeam|TestClock|[.]now\(|currentZone\(' -- '*.kt'
```

Group the results by the decision each file helps you make.

| Files | Question | Action |
| --- | --- | --- |
| ClockSeam.kt and DefaultClockSeam.kt | Can the app already read a zone? | Read both |
| TestClock.kt and FakesTest.kt | Where can a test change it and check the result? | Edit these two |
| PlatformModule.kt in androidMain, iosMain and jvmMain | Does each target bind the production clock? | Inspect the bindings |
| AppModulesVerificationTest.kt | Is the interface part of dependency injection checks? | Leave the check intact |

The three platform files share a name. Handing an agent just `PlatformModule.kt` drops the most useful part of the path. Include the source set whenever names repeat. A file search is a starting point, too. It can miss aliases or include unrelated calls to `now()`. Open the matches before assigning permissions.

## A task brief you can reuse

Here is the complete instruction I would give the agent after reviewing that map. It works as a one-off task in an Android project, independent of the agent you use.

```text
Goal
  Simulate a time zone change without advancing the clock.

Scope
  Read ClockSeam and DefaultClockSeam in core/platform.
  Change only TestClock and FakesTest in core/testing.
  Keep the constructor compatible, including the UTC default.
  Leave production code and platform bindings unchanged.

Evidence
  Write a test that sets an explicit instant and changes the zone.
  Check the new zone, the original instant and the local calendar date.
  Run the existing clock tests too. Report the exact checks you ran.
  If a production API change seems necessary, stop and explain why.
```

## What a small Kotlin patch looks like

Inside `TestClock`, change the private constructor property `zone` from `val` to `var`. Keep its default value. Add one function to the fake.

```kotlin title="TestClock.kt"
fun setZone(value: TimeZone) {
    zone = value
}
```

Here is the test body as a standalone check, in the same package as the fake. It uses a fixed offset so a time zone rules update cannot change the example.

```kotlin title="ClockChange.kt"
import kotlinx.datetime.TimeZone
import kotlinx.datetime.toLocalDateTime
import kotlin.time.Instant

fun checkZoneChange() {
    val instant = Instant.parse("2026-01-01T00:30:00Z")
    val clock = TestClock(current = instant)
    fun date() = clock.now().toLocalDateTime(clock.currentZone()).date

    check(date().toString() == "2026-01-01")
    val west = TimeZone.of("UTC-05:00")
    clock.setZone(west)

    check(clock.currentZone() == west)
    check(clock.now() == instant)
    check(date().toString() == "2025-12-31")
}
```

For the project test suite, put the imports at the top of `FakesTest.kt` and the function inside `FakesTest` with `@Test`. The sample is a proposed exercise against the pinned source. It leaves the public repository unchanged.

The check on the instant matters. A broken implementation could subtract five hours, keep UTC, and still produce December 31. Checking just the label would let that bug through. As a review exercise, make that mistake on purpose and confirm the test fails.

## When does an agent need more context?

Suppose the task changes to making a screen refresh while the app stays open across a system zone change. Now the clock interface only answers a question when called. Who tells the screen it needs to ask again? That calls for a new investigation into platform events, lifecycle and UI state. I would reopen the scope before approving any patch.

This is why I separate the files an agent can **read** from the files it can **change**. A small edit sometimes needs a broad search. For larger graphs, [CodeBaseBrain](https://github.com/ehsankolivand/CodeBaseBrain) can trace Kotlin declarations and their dependents. My [token cost experiment](/blog/semantic-index-coding-agent-token-cost/) shows why I still use a simple search for tasks like this one.

You can [check your own token savings](/blog/semantic-index-coding-agent-token-cost/#ai-coding-agent-token-calculator) with the calculator from that experiment. For a second example of scoping work, look at [where a banking app’s ViewModel belongs](/blog/android-banking-app-architecture/). The [Android guide to AI agents](https://developer.android.com/tools/agents) covers the surrounding tools and context available to an agent.

## More notes

- [[clean-code-coding-agents-context-engineering]]
- [[codex-plugin-claude-code-cross-model-review]]
