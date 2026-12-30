---
title: "Can You Run macOS 27 on a Raspberry Pi 5 Without a Mac?"
searchTitle: "macOS 27 on Raspberry Pi 5 Without a Mac"
date: 2026-12-30
category: Tooling
slug: macos-27-raspberry-pi-5
description: "Yes. With Project Malum, a tester made a macOS 27 boot card on the Pi itself in about an hour. Pectin still needs an Apple silicon Mac for setup."
tags: [macOS 27, Raspberry Pi 5, Project Malum, Pectin, Xcode, iOS development]
cover:
  type: image
  src: assets/macos-27-raspberry-pi-5.webp
  alt: "Illustration of a Raspberry Pi 5 beside two microSD cards, with a Mac desktop window framing the Golden Gate Bridge."
  width: 1672
  height: 941
---

One of the first complaints was about the wallpaper.

In a [December 29 report to Project Malum](https://github.com/Cam396/ProjectMalum/issues/109), the owner of an 8 GB Raspberry Pi 5 described reaching the macOS desktop, opening System Settings and trying to change the background. It stayed black. Malum’s creator, Cam396, had turned off the wallpaper service to save CPU time. A small fix and a restart brought the picture back.

It was the first report Cam396 had received of someone doing the whole job on one Pi. The board ran Raspberry Pi OS and wrote macOS to a separate SD card. Then it booted from that card and ran macOS directly on its own hardware, **without a virtual machine**.

The tester also tried to sign in to an Apple Account. **Sign-in failed**, a limitation Cam396 confirmed in the same thread. That matters if you’re eyeing the Pi as a cheap way to build iPhone apps.

## What changed for Pi owners without a Mac?

When [gHacks covered the two projects on December 28](https://www.ghacks.net/2026/12/28/macos-27-raspberry-pi-5-malum-pectin/), its hardware list included an Apple silicon Mac with about 100 GB free. That same day, [Malum v0.3.5](https://github.com/Cam396/ProjectMalum/releases/tag/v0.3.5) added experimental support for preparing the drive on Linux and Intel Macs.

The Linux installer fetches only the parts of Apple’s download it needs. That brings the transfer down from 25.6 GB to 13.8 GB, a saving of **11.8 GB**. It writes directly to the destination, so [Malum estimates](https://github.com/Cam396/ProjectMalum/blob/main/docs/INSTALL.md) the computer preparing the card needs just 1.5 GB of working space.

Malum lists an 8 GB Pi 5, the official 27 W power supply and a spare card of at least 32 GB. **The installer erases the destination card.** The tester connected it through a USB hub while the Pi ran Raspberry Pi OS.

[Malum records two successful boots](https://github.com/Cam396/ProjectMalum#install) from drives prepared on Linux. The Pi owner spent about an hour making the card. A second tester using a Linux PC reported 30 minutes. Both times measure preparation, before macOS starts.

## Why does macOS call the Pi a virtual Mac?

Some system tools identify the board as `VirtualMac2,1`. That name is a clue to [how Malum works](https://github.com/Cam396/ProjectMalum#how-it-works).

Apple builds a version of its kernel, the core of macOS, for virtual Macs. It expects fewer Apple-specific components than the kernel on a physical Mac. Malum adapts that version ahead of time so the Pi’s Arm processor can run it. Once the Pi boots from the new card, Linux is out of the picture.

The desktop poses a separate problem. Mac apps use Apple’s Metal graphics API, while the Pi has a Broadcom VideoCore VII GPU. A custom driver uses Mesa’s compiler to turn small graphics programs called shaders into instructions the Pi’s GPU can execute.

## Project Malum vs. Pectin on the Raspberry Pi 5

Cam396 started Malum, Cosmo started [Pectin](https://github.com/Cosmo/pectin), and Jeff Geerling contributes to both. The projects share code. The [Malum test results](https://github.com/Cam396/ProjectMalum/blob/main/docs/STATUS.md) and [Pectin hardware log](https://github.com/Cosmo/pectin/blob/main/docs/status.md) cover the same macOS 27.2.1 build, 26B131, on an 8 GB Pi 5.

| Feature | Project Malum | Pectin |
| --- | --- | --- |
| Setup | Linux or macOS. The Pi itself can do it. | [Apple silicon Mac](https://github.com/Cosmo/pectin/blob/main/tools/prepare/README.md), Xcode, Homebrew and about 100 GB free |
| Display | 1080p at 60 Hz in the team’s test. One user reported 120 Hz. | Two screens at once, 1440p at 144 Hz and 1080p at 120 Hz |
| HEVC | CPU decoding | Hardware decoding. Full-screen 4K at 60 fps can still drop frames. |
| Sleep | Unavailable | Tested on a Pi 5 booted from USB. A USB receiver woke it. |
| FairPlay | Protected media won’t play. | Local songs play over HDMI. Protected tracks won’t play. |

**Does 120 Hz mean a smooth desktop?** At that refresh rate, the display can show a new frame every 8.3 milliseconds. The Pi still has to draw one in time. Both teams report that windows can stutter as you drag them.

**Which Mac apps work?** Malum’s team played music through Spotify over HDMI. Apple’s Weather app crashed. Google Maps in Safari fell somewhere in between. The map loaded, but the search categories and zoom controls sometimes disappeared.

**What about a 4 GB Pi 5?** Pectin also tested a 16 GB Pi 500+ and a 4 GB Compute Module 5 on an IO Board. Neither project’s test log establishes how a standard 4 GB Pi 5 would fare.

## Can you build iPhone apps in Xcode on a Raspberry Pi?

Yes. Malum’s developers report building and running a SwiftUI app in Xcode. They also got the iPhone Simulator to boot iOS 27.3 and run apps on the Pi. It was slow, and they had to switch off many of the simulated phone’s background services.

Consider a receipt scanner. You could feed it a sample image and see whether the total fits on a small iPhone screen. To find out whether the camera can focus on a crumpled receipt in a dim restaurant, you need an actual phone. [Apple’s testing guidance](https://developer.apple.com/documentation/xcode/running-your-app-on-simulated-or-physical-devices) explains which checks belong on physical devices.

The demo also stops short of an App Store submission. [App Store distribution](https://developer.apple.com/help/account/provisioning-profiles/create-an-app-store-provisioning-profile/) involves signing and provisioning. [Malum’s security notes](https://github.com/Cam396/ProjectMalum#security) warn against trusting its Keychain with passwords. The Pi lacks Apple’s Secure Enclave, and Malum disables System Integrity Protection. Keep developer credentials, signing keys and client projects off this machine.

## Should you buy a Pi 5 for macOS?

**For iOS development, keep the money for a supported Mac.** When a developer [asked about automated builds](https://github.com/Cam396/ProjectMalum/issues/52), Cam396 said he had yet to test a continuous integration runner and recommended a Mac mini for builds people depend on.

There’s also an update problem. Apple [released macOS 27.3.1 with security fixes on December 21](https://support.apple.com/en-us/150285). Both projects document their tests on 27.2.1. Malum warns that a normal macOS update can replace files the Pi depends on to start.

Even a perfectly smooth boot would leave the licensing question unchanged. [Section 2J of Apple’s macOS 27 license](https://www.apple.com/legal/sla/docs/macOS27.pdf#page=5) restricts installation and use to Apple-branded computers.

The best measure of how far the project has come might still be that user report. The Pi prepared its own startup disk for an operating system designed for Apple silicon, booted to the desktop and left its owner wondering how to change the wallpaper.

*Hardware results come from the projects and their testers. This article draws on documentation, maintainer comments and user reports reviewed on December 30, 2026. The cover is an AI-generated illustration.*

## More notes

- [[compose-multiplatform-1-12-ios-fixes]]
- [[agentic-ai-android-development]]
