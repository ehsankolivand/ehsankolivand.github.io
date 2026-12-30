---
title: "How to Preview iPhone and iPad Apps in Codex Cloud"
searchTitle: "Codex Cloud iOS App Previews Without Xcode"
date: 2026-12-30
category: Tooling
slug: codex-cloud-ios-app-previews
description: "Preview an iPhone or iPad app in Codex Cloud without Xcode. Try a SwiftUI bill splitter, catch a one-cent error and see when you still need a Mac."
tags: [Codex Cloud, iOS development, SwiftUI, iPhone, iPad, Xcode]
cover:
  type: image
  src: assets/codex-cloud-ios-app-previews.webp
  alt: "Illustration of the same bill split on an iPhone and iPad, with a single penny above the screens."
  width: 1672
  height: 941
---

Three friends split a $10 lunch. The app shows $3.33 next to each name, a green checkmark and a $10 total.

Would you tap Done?

Add up the rows. There’s a penny missing. You could describe the problem in a bug report, or you could stay in the same chat where you built the app, ask for a fix and tap through it again on your phone.

That’s the interesting part of [OpenAI’s December 28 announcement](https://community.openai.com/t/build-and-preview-iphone-apps-from-your-iphone/1450446). Codex Cloud can put an interactive iPhone or iPad app preview beside your chat. You can try the controls, ask for a change and check the same interaction again.

**You can preview the app without a Mac.** The private link opens in your iPhone’s browser and installs nothing. For the native build, signing and installation, [OpenAI’s guide](https://help.openai.com/en/articles/20001545-using-codex-cloud) still calls for a Mac with Xcode.

The missing penny is a test case you can try. The [downloadable SwiftUI example](/blog/assets/media/fair-split-swift.zip) and simulator screenshots below come from a separate local build.

## How to start a Codex Cloud iOS preview

OpenAI lists **ChatGPT Plus, Pro and Business** accounts with Codex Cloud access for iPhone and iPad previews. The [general Codex plan list](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) is broader. Having Codex in your plan doesn’t guarantee this feature. Android and Apple Watch app previews are currently unsupported.

1. On the web or desktop, start a chat and choose **Work in → Cloud**. On mobile, open Codex.
2. Select **Default environment** if it appears. You can start this example without a repository. Otherwise, select a published environment you can access. You can [set one up on desktop or web](https://learn.chatgpt.com/docs/environments/cloud-environments).
3. Describe the app and explicitly ask for an interactive preview. Try the prompt below.
4. To continue on an iPhone, sign in with the account that owns the cloud environment and open the private link in the chat. Return to the same task for revisions.

Here’s a starter prompt for a one-screen app called **Fair Split**.

```text title="Prompt 1 · Build the preview"
Build a SwiftUI app for iPhone and iPad called Fair Split.
Show an interactive preview alongside this chat.

Use three sample bills in USD: $0.01, $10.00 and $42.00.
Start at $10.00 for three people. Let me change the group
size from 2 to 8. Show one row per person and add up the
displayed shares in a separate total. Use local data only.

Stack the controls above the receipt on a narrow screen.
When there is room on iPad, place the two side by side.
```

The most important line asks for a separate total. A label that simply repeats the original $10 can look reassuring even when the amounts underneath add up to $9.99.

## How to catch the missing penny in the preview

Start with $10 and three people. Check the three rows, then increase the group to four and go back to three. Going back is the useful part. Watch for an old fourth row, an extra penny assigned twice or a total that lags one tap behind.

Then try these combinations. The expected results use a simple rule. Give any leftover cents to the first people in display order.

| Bill and group | Expected shares |
| --- | --- |
| $10 for 3 | $3.34, $3.33, $3.33 |
| $10 for 4 | Four at $2.50 |
| 1¢ for 8 | One at $0.01, seven at $0.00 |
| $42 for 7 | Seven at $6.00 |

The one-cent bill is the best test of the layout. Seven people owe nothing. Do their names disappear? Does the receipt still explain who pays the penny? On iPad, can you see the selected group size and the last row at the same time?

If a result looks wrong, send Codex a reproducible example. If the numbers already add up, use the same request to check that the rule is visible to the person paying extra.

```text title="Prompt 2 · Check the same interaction"
Set $10.00 for 3 people. Change to 4, then back to 3.
I expect $3.34, $3.33 and $3.33, totaling $10.00.

Use integer cents. Give each leftover cent to a different
person, starting at the top. Explain who pays extra in text.
Keep zero-dollar rows visible. Confirm that the total comes
from the shares. Show the updated preview and tell me which
checks you actually ran.
```

## What 70,007 local Swift checks revealed

A tempting implementation divides the bill once, rounds the answer to the nearest cent and shows everyone the same amount. It can only work when the number of cents divides evenly by the number of people.

For this article, a local Swift test compared that approach with the following function. The inputs are whole cents and a positive headcount.

```swift title="FairSplit.swift"
func split(cents: Int, people: Int) -> [Int] {
    precondition(cents >= 0 && people > 0)
    let (base, remainder) = cents.quotientAndRemainder(dividingBy: people)
    return (0..<people).map { base + ($0 < remainder ? 1 : 0) }
}
```

For 1,000 cents and three people, the base share is 333 cents and the remainder is one. The first row gets 334. That choice is a product decision. If the same friends use the app every week, they might prefer to rotate who pays the extra cent.

The test covered every cent from $0 through $100 inclusive, with each group size from two through eight. That makes 10,001 amounts × 7 group sizes.

- **52,823 of 70,007** combinations missed the bill total when everyone paid the same rounded amount.
- **All 70,007** passed with the remainder rule. Each split had the right number of rows, added up to the original bill and kept the largest and smallest shares within a cent.

Those counts describe the two algorithms over a fixed set of inputs. They say nothing about how often Codex generates a bug or how people split real bills.

![Fair Split in the local iPad simulator. The receipt assigns the extra cent to Person 1 and verifies the sum of all three shares.](assets/fair-split-ipad.png)

[Download the SwiftUI sample and test code](/blog/assets/media/fair-split-swift.zip) or [view the iPhone simulator screenshot](/blog/assets/media/fair-split-iphone.png). The sample uses the same function for its screen and its tests.

To reproduce the count on a Mac with Swift installed, unzip the sample and run these commands from the folder containing `FairSplit.swift`.

```bash title="Run the arithmetic checks"
swiftc -parse-as-library -D CHECK_SPLITS FairSplit.swift -o check-splits
./check-splits
```

## When do you still need Xcode or TestFlight?

A preview can show whether someone understands why their share is higher. The Swift test can tell you whether the amounts add up. A third question needs a different tool. What happens when a friend installs the app on their own phone?

| Question | Where to check |
| --- | --- |
| Is the extra cent easy to spot? | Try the interaction in Codex Cloud. |
| Does the receipt fit at a larger text size? | Use [Xcode Previews](https://developer.apple.com/documentation/xcode/adding-previews-to-your-interface-files) with sample data. |
| Does the project build and launch? | Run the native target in [Simulator](https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices). |
| How does it feel on the actual device? | Test a [release build on hardware](https://developer.apple.com/documentation/xcode/testing-a-release-build). |
| Can a client install a beta? | Upload a build to App Store Connect and invite them through [TestFlight](https://developer.apple.com/testflight/). |

For a personal test, Apple lets you sign in to Xcode with a [free Apple Account](https://developer.apple.com/help/account/basics/about-your-developer-account) and use a Personal Team. Its provisioning profiles expire after seven days. For an external beta, the distributing team needs App Store Connect access and approval for the first TestFlight build. Send your client the TestFlight invitation. The Codex preview link expects the environment owner’s account.

## If the preview is missing or your changes disappeared

**No Cloud option?** Check the account and workspace you’re using. Workspace administrators can restrict Cloud access. If you have the right environment but received only source code, ask explicitly for an interactive iPhone or iPad preview in that task.

**The link works on your laptop but fails on your phone?** Check which account owns the cloud environment. Open the private link from the original chat while signed in to that account.

**The last change is gone?** Reopen the original task. A new task gets its own workspace, even if you pick the same environment. [OpenAI’s Cloud documentation](https://help.openai.com/en/articles/20001545-using-codex-cloud) gives a default recovery window of up to seven days for saved machine state. It doesn’t specify a preview link expiration time. Commit the code you want to keep.

One last test before you move on. Hand someone the phone with the $10 split on screen and ask, “Why am I paying a cent more?” If they need you to answer, you already have your next prompt.

*Sources checked December 30, 2026, including [The Decoder’s coverage](https://the-decoder.com/openais-codex-cloud-brings-live-previews-of-iphone-and-ipad-apps-to-your-browser/) and OpenAI’s documentation. Local checks covered the Swift 6.4.4 arithmetic tests and initial screens on iPhone 17 and iPad Air simulators in Xcode 27.3. The prompts are examples. No Codex Cloud session or physical device was used for these tests. The cover is an AI-generated illustration.*

## More notes

- [[macos-27-raspberry-pi-5]]
- [[compose-multiplatform-1-12-ios-fixes]]
