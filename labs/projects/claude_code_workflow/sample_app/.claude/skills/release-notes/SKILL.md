---
name: release-notes
description: Draft release notes from the commits and diff since a git ref, grouped into Features, Fixes and Breaking changes. Use when the user asks for release notes, a changelog entry or a summary of what changed.
allowed-tools: Bash(git log:*), Bash(git diff:*), Read
context: fork
argument-hint: "[since-ref, default: last tag]"
disable-model-invocation: true
---
# Release notes

Start ref: $ARGUMENTS (if empty, use the latest tag from `git describe --tags --abbrev=0`).

1. `git log --oneline <start-ref>..HEAD`
2. For commits whose message is unclear, read the diff of the files they touch.
3. Group into **Features**, **Fixes**, **Breaking changes** (API shape, removed functions, migrations).
4. One line per item in plain language for customers; no internal ticket numbers.
