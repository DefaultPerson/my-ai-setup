---
name: simplify
description: Review changed code for reuse, quality, and efficiency, then apply safe cleanup fixes without changing behavior. Use before committing non-trivial code changes in Codex or Antigravity (Claude Code has built-in /simplify).
---

# Simplify: Code Review and Cleanup

Review all changed files for reuse, quality, and efficiency. Fix real issues while preserving exact behavior. Skip docs-only or trivial typo edits.

## Phase 1: Identify Changes

Run `git diff` (or `git diff HEAD` when staged changes exist; or `git diff origin/<base>...HEAD` when reviewing a branch). If there are no git changes, review only the files modified in this session.

## Phase 2: Three-Lens Review

For non-trivial diffs (>~150 changed lines) when subagents are allowed, launch three read-only review subagents in parallel at `mid/medium` effort, passing each the full diff. For smaller diffs or when subagents are disabled, perform all three lenses yourself in one pass.

### Lens 1: Code Reuse
1. Search existing utilities, shared modules and adjacent files for helpers that can replace newly written code.
2. Flag new functions or inline logic (string/path handling, env checks, ad-hoc guards) that duplicate existing utilities.

### Lens 2: Code Quality
Flag hacky patterns and AI slop in the diff:
1. **Redundant state**: cached/mirrored state that can be derived, or effects/observers replaceable by direct calls.
2. **Parameter sprawl**: bolted-on flags/parameters instead of a clean structure.
3. **Copy-paste with slight variation**: near-duplicate blocks or copy-pasted/mock-only tests that should be unified or trimmed.
4. **Leaky abstractions & stringly-typed code**: broken boundaries or raw strings where enums/constants/unions already exist.
5. **Unnecessary wrappers/guards**: redundant JSX wrappers or defensive checks that cannot happen in this path.
6. **Noise comments**: comments narrating WHAT the code does or referencing the task; keep only non-obvious WHY.

### Lens 3: Efficiency
1. **Unnecessary work**: redundant computations, repeated file/DB reads, duplicate API calls, N+1 loops.
2. **Missed concurrency**: independent I/O operations run sequentially instead of in parallel.
3. **Hot-path bloat & no-op updates**: blocking work on startup/per-request/per-render paths, or unconditional store/state updates in loops/handlers without change checks.
4. **TOCTOU checks, leaks & broad reads**: pre-checking existence before operating instead of handling errors, missing cleanup/listeners, reading whole files/collections when filtering for one item.

## Phase 3: Apply Safe Fixes & Verify

Aggregate findings, skip false positives and `pre_existing` code outside the diff, and apply behavior-preserving cleanups directly. Re-run the repository's relevant checks (lint, typecheck, tests). Run at most one simplify pass, then briefly summarize what was simplified (or confirm the diff was already clean).
