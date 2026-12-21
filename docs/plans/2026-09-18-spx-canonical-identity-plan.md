# OPTION-001 SPX Canonical Identity Implementation Plan

> **For agentic workers:** Use the host's available task-by-task implementation workflow. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ensure OPTION-001 treats SPX as the S&P 500 Index and cannot block it because of SPX Technologies/SPXC news.

**Architecture:** Add canonical research identities at the event-intelligence boundary. Query construction uses canonical names, and normalized headlines are identity-filtered before risk classification while preserving an audit reason for excluded collisions.

**Tech Stack:** Python 3.12, pytest, RSS/Alpha Vantage read-only research.

## Global Constraints

- SPX option-chain identity remains PM-settled SPXW for 0DTE.
- Do not alter order, position, allocation, or live-trading authority.
- Do not weaken official scheduled-event gating.
- Preserve fail-closed behavior for unavailable headline sources.
- Do not overwrite unrelated dirty-worktree changes.

---

### Task 1: Define and apply canonical index research identities

**Files:**
- Modify: `src/option_bot/event_intelligence.py`
- Modify: `src/option_bot/cli.py`
- Test: `tests/test_event_intelligence.py`

**Interfaces:**
- Consumes: governed symbol plus normalized source headline.
- Produces: canonical query text and per-headline identity status before category risk evaluation.
- [ ] **Step 1: Add the focused failing tests**

Add cases proving: SPX Technologies/SPXC earnings cannot block SPX; genuine S&P 500 index risk can block SPX; XSP queries use Cboe Mini-SPX identity; excluded collisions are auditable; normal equity behavior remains unchanged.

- [ ] **Step 2: Verify the relevant failures**

Run: `.venv/bin/pytest -q tests/test_event_intelligence.py -k "spx or canonical or identity"`
Expected: SPXC headline currently blocks SPX and query builders use the ambiguous bare symbol.

- [ ] **Step 3: Implement the minimum behavior**

Define canonical identity metadata for SPX and XSP. Pass canonical query terms to RSS and Alpha Vantage request construction without changing the trading symbol in output. Filter explicit SPX Technologies/SPXC collisions before risk classification and record `IDENTITY_MISMATCH_EXCLUDED`. Keep genuine index headlines and every non-index symbol unchanged.

- [ ] **Step 4: Verify the focused pass**

Run the identical command; expected: all identity tests pass.

- [ ] **Step 5: Run affected integration checks**

Run: `.venv/bin/pytest -q tests/test_event_intelligence.py tests/test_event_gate.py tests/test_cli_scan.py tests/test_provider_health.py`
Expected: all pass; scheduled-event tests remain unchanged.

### Task 2: Verify current event output safely

**Files:**
- No production file changes.

**Interfaces:**
- Consumes: current read-only news and official calendars.
- Produces: temporary diagnostic event report only.

- [ ] Run `events-once` into a unique directory under `/tmp` with configured paper-only environment.
- [ ] Assert SPX output identifies the S&P 500 Index and contains no actionable SPXC collision.
- [ ] Assert scheduled macro-event status remains independent and authoritative.
- [ ] Do not run order, position-management, or live-trading commands.

## Unresolved product decisions

None. Existing scheduled-event policy is explicitly outside this correction. Git commits require separate user authorization and are not performed by this plan.
