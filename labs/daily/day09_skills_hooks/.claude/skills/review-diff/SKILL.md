---
name: review-diff
description: Review the current git diff for bugs, security issues and missing tests, and report findings with file, line and severity. Use when the user asks for a review of their changes before committing.
allowed-tools: Read, Grep, Glob, Bash(git diff:*)
context: fork
argument-hint: "[base-branch]"
---
# Review the diff

Base branch: $ARGUMENTS (if empty, use `origin/main`).

1. Run `git diff <base>...HEAD` to see the changes.
2. For each changed file, read enough surrounding code to understand it.
3. Report only: bugs, security issues, data-loss risks, missing tests for new behaviour.
   Do NOT report style issues the linter handles.
4. Output a table: file | line | severity (critical/major/minor) | finding | suggested fix.
5. If there are no findings, say so explicitly.
