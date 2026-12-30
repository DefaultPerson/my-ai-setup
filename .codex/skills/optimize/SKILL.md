---
name: optimize
description: "Empirically optimize performance, latency, throughput, memory, CPU, storage or DB size, build/test time, or token/cloud cost using isolated real-data sandboxes, breakdown measurements, and controlled before/after experiments. Use when asked to optimize, speed up, shrink, cut cost/memory/size/latency, find big wins, or test aggressive simplifications on real data, in any language. Not for read-only security/reliability audits (use audit), visual UX polish (use ui-polish), or routine pre-commit cleanup (use simplify)."
---

This skill sets up a safe playground and verification contract — **not** a cap on how deeply or how many hypotheses you explore. Inside the sandbox, think freely, question every assumption, instrument whatever you need, and do not hold back or settle for the first small win.

## 1. Safe isolated sandbox (non-negotiable boundary)

Before mutating or copying anything, define the target metric (p95/p99 latency, bytes, RSS, CPU, build time, $/request or tokens) and the hard invariants that must still hold afterward (correctness, data integrity, compaction/`VACUUM`, core user flows).

- **Real-data sandbox** (for databases, storage, caches, migrations or risky cleanups):
  - **Disk guard**: check `df -h` vs source size first; require ≥2× free headroom before copying. If a full copy does not fit, use a representative subset and state that results are sampled, not extrapolated.
  - **Strict isolation**: create a disposable workspace (e.g. `/tmp/opt-lab-<slug>-<ts>` or a scratch directory with headroom, plus a git worktree for code changes). Keep a **read-only base copy** (`chmod -R a-w` or snapshot) and clone fresh working copies from it as freely as needed.
  - **Zero live side effects**: assert every path, DSN and command targets only the sandbox. Disable or stub outbound webhooks, notifications, schedulers and production credentials. Keep real data and PII strictly local (never paste raw rows, tokens or PII into chat, logs, PRs or external APIs; print secret names, never values).
- **Compute / build / frontend targets** without mutable data stores: use a git worktree and a reproducible benchmark harness on realistic input/load.

## 2. Measure freely, question everything

Inside the sandbox, do not guess, do not argue in the abstract about what is "too risky", and do not fall into local-optimum traps (micro-optimizing rare edge cases or adding lossless compression that saves 10% while slowing reads).

- **Reproducible baseline & dominant breakdown**: measure realistic data/load and decompose bytes, time, memory or cost by component, table/column, query, chunk or phase (`EXPLAIN (ANALYZE, BUFFERS)`, profiler/flamegraph, size breakdown, build trace). Find what drives **80–99%** and ask *"does this need to be stored, computed, fetched or rendered at all?"* before tuning how it is encoded or cached.
- **Prove actual usage with data**: a static copy shows what is stored, not what is read at runtime. Inspect existing runtime stats read-only first (`pg_stat_user_tables`, `pg_stat_statements`, access/query logs, metrics, RUM); when those cannot prove usage frequency, add a small, temporary, **env-gated** usage counter (bucket/field counts only, zero payloads or PII) and let real numbers settle the question.
- **Explore without self-censorship**: test bold structural simplifications (deleting unused outputs/history/bloat, eliminating redundant steps or round-trips, changing layout) alongside conservative baselines. Keep only gains that beat run-to-run noise and materially move the target metric.

## 3. Invariant verification and honest severity

Prove every candidate win on realistic mutated state before counting it:

- Run relevant tests, integrity checks (`PRAGMA integrity_check`, schema/constraint checks), compaction/`VACUUM`/re-open where applicable, and real user read/write flows.
- **Calibrate severity**: never equate a cosmetic nit with wrong results, silent data loss, regressions under load or a crashing compaction/migration. Any invariant failure or crash disqualifies the candidate until fixed and re-verified against a fresh copy from the base.

## 4. Cleanup and safe rollout

- **Always clean up**: remove disposable sandbox directories, data copies, temporary worktrees and temporary telemetry hooks (unless asked to keep them), and verify freed disk space.
- **Safe rollout**: never apply destructive cleanup or live data mutations directly from a sandbox run. Port winners cleanly into the repo; gate destructive pruning or risky behavioral changes behind an opt-in/feature flag or dry-run mode, provide a verified backup and rollback path, and get explicit approval before touching live data or production.

## Report

Return: baseline and dominant breakdown (80–99% contributors), real-usage evidence (existing stats, env-telemetry window, or unavailable), candidate comparison table (before → after metric, delta %, invariants, tradeoffs), recommended rollout/rollback plan, and confirmation of sandbox cleanup.
