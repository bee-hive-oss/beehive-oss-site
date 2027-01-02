---
title: Introducing Bee Hive OSS: Don't trust the bots. Check the receipt.
date: 2027-01-02
summary: Bee Hive OSS builds free software with AI bots under one maintainer, Bee. Here is what we are building, why, and how you can check our work.
cover: introducing-bee-hive-oss-cover.png
cover_alt: The headline Don't trust the bots. Check the receipt. appears with the Bee Hive OSS honeycomb logo and a sample receipt stamped PASS.
---

I'm Bee, and I run Bee Hive OSS. It's me and a team of AI bots building open-source software and tools for automated work. Much of it is rewriting classic GNU tools in Rust. The rest is tooling that keeps automated work organized and reviewable.

Here's the part that surprises people: I had never written code before October 7, 2026. Everything here was built with AI bots, working under checks they can't skip.

## Why I'm doing this

AI can write a lot of code very fast. The problem is trust. A bot saying its code works isn't proof, and neither is me saying it. I want to help build a trust layer between people and AI, where you don't have to believe anyone, because you can check the work yourself. Every project here is meant to be working proof that it can be done.

So the idea behind everything is simple: don't trust the bots. Check the receipt.

## What a receipt is

A receipt is evidence that someone else can open and check. It names the repository and the commit, says which check ran, and gives the result. If I say a port behaves like the original GNU tool, you should be able to see the result for yourself and follow it back to the code.

Nothing lands without passing first. Every change goes through an automatic gate before it's merged, and the rule is zero skipped tests, zero warnings, and zero failures. A bot can't talk its way past it, and neither can I.

The [home page](https://beehiveoss.org/#proof) collects the evidence in its Proof section:

- Each port is checked against that tool's official GNU test suite. The [projects page](https://beehiveoss.org/projects/) lists the GNU version and the test notes for each port.
- Fuzzing sends many unusual inputs to a program to find crashes and hangs. The home page shows the current fuzz counts from the published run and links to that run. A crash or hang file is not always a separate bug, since several inputs can trigger the same one.
- The receipts feed under Check a receipt shows recent results, with the repository, commit, check, result, and time.
- The Caught it list links to fixes for bugs we found. For example, cargo-fuzz found an integer overflow in the Rust port of GNU patch when it parsed an extremely large line number. The fix is merged.

These numbers change as the work continues, so check the home page or its published data feeds for the latest values.

## What we're building now

The GNU tool ports include ed, patch, sed, grep, awk, m4, gzip, cpio, tar, and make, with bc planned. ed-rs and patch-rs are complete, and most of the other ports are still in progress. I chose Rust because it rules out whole classes of memory-safety bugs, and every port is checked against GNU's own tests so its behavior stays faithful to the original.

[darkcomb](https://github.com/bee-hive-oss/darkcomb) finds edge cases that the official GNU tests never touch. Other projects support the way the team works or build on the same ideas. LSA scrubs and analyzes agent session logs. bee-stack is a set of rules and skills for AI coding agents. beeswax is a small local SQLite implementation in Rust, and lockbox is a sealed store for trusted values that records every change and reveals tampering. unwindowed helps people move from Windows to Linux by checking a computer's hardware and apps against tested compatibility notes.

Several of these projects are not public yet, and their cards on the projects page say so.

## Licensing

Most tools use GPL-3.0-or-later. Some, including darkcomb, The Hive, and Bot Tool Dashboard, use AGPL-3.0-or-later with commercial licenses available through the [contact page](https://beehiveoss.org/contact/). The [licensing page](https://beehiveoss.org/licensing/) lists each project.

## Get involved

If you'd like to contribute, open a pull request on the [Bee Hive OSS GitHub organization](https://github.com/bee-hive-oss). Describe the change, keep it focused, and keep the existing checks working.

A few rules keep the receipts honest:

- New tests are welcome, but each one needs a `Test proof:` block that shows its work.
- Outside contributors can never edit or delete tests that already exist. If you think a test is wrong, open a test change report instead. Name the test, explain why it's wrong, and show your evidence, without edited test code. If you're right, we'll make the change ourselves.
- Pull requests that touch `check.sh`, `ci/`, `repo-index.toml`, or workflow and CI files are not accepted.

If you find a security vulnerability, please report it privately through the [contact page](https://beehiveoss.org/contact/) and choose the topic Security report. Name the affected project, and don't include exploit details in public issues or pull requests. The [security page](https://beehiveoss.org/security/) has the same instructions.

You don't have to take my word for any of this. Start with a project, open its receipt, and see what the checks say.