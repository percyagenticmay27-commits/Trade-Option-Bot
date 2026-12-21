# Trade Option Bot — Development Handoff

## Copy this prompt into a new chat

Continue development of the standalone `Trade-Option-Bot` repository.

Repository: `https://github.com/percyagenticmay27-commits/Trade-Option-Bot.git`

Working branch: `feature/option-001-foundation`

Local working directory used by the previous development session:
`/workspace/scratch/cb8984e0c503/Trade-Option-Bot`

Read these files first:

1. `docs/OPTION_MODULE_DEVELOPMENT_HANDOFF.md`
2. `docs/specs/2026-09-13-trade-option-bot-0dte-design.md`
3. `docs/plans/2026-09-13-trade-option-bot-0dte-implementation.md`
4. `progress.md`

Continue the written plan inline from the first incomplete task. Use test-driven development, run the focused tests and entire suite, update `progress.md`, update this handoff after every major task, commit to the feature branch, and sync the GitHub branch. Give the user a review and total completion percentage after each major task.

Do not enable live trading. The system must remain paper-only and accept only the exact Alpaca paper endpoint `https://paper-api.alpaca.markets`. Never send a real order, expose credentials, invent market data, silently replace an unsupported symbol, retry an uncertain order submission, or allow shadow learning to affect rankings before calibration and out-of-sample validation pass.

## Final goal

Build and verify Version 1 of AI CIO options module `OPTION-001`, strategy type `0DTE_OPTIONS`, with the same dashboard look and feel as the Swing and Dividend bots and a View link in the AI CIO platform. It must evaluate the governed symbol universe daily, select zero to two evidence-backed paper trades, prefer high-quality condors or butterflies in range regimes, use directional credit spreads only with strong direction evidence, manage positions conservatively, and maintain a symbol-specific Experience Learner in shadow mode. Deployment to `/home/tradebot/Trade-Option-Bot` on `ai-cio-platform` occurs only after GitHub development is complete and verified.

Wheel strategies are reserved for a later, separately governed `WHEEL_OPTIONS` engine and are not enabled in Version 1.

## Governed Version 1 constraints

- Symbols: `NVDA`, `GOOGL`, `AAPL`, `MSFT`, `AMZN`, `META`, `AVGO`, `TSLA`, `XSP`, `MRUT`, `MBTX`, `DJX`
- Explicit exclusions: `GLDM`, `SSRM`, `ETH`, `XME`, `GDX`, `MNMD`
- Maximum defined loss: `$100` per trade and `$200` per day
- Maximum new paper entries: `2` per day; zero is valid
- Entry window: `09:45–10:30 ET`
- Mandatory exit: normally by `15:30 ET`
- Default profit management: approximately 50% of original credit
- Active loss exit: 50% of maximum possible loss or earlier thesis/underlying invalidation
- Multi-leg orders only; never leg into a position
- Experience Learner stays shadow-only until proven calibrated and better out-of-sample

## Completed work

- Task 1 — paper-only foundation and immutable domain/configuration contracts
- Task 2 — exact Decimal payoff engine and non-bypassable risk governor
- Task 3 — fail-closed Alpaca market-data, paper-broker, normalization, and event-provider boundaries
- Task 4 — indicators, versioned evidence scoring, and deterministic Day-1 Experience Learner
- Task 5 — structure enumeration, governed delta ladder, probability contracts, and expected-value delta optimizer
- Task 6 — durable audit ledger, conservative fill model, and position lifecycle
- Task 7 — deterministic daily orchestration, portfolio selection, and isolated shadow learning
- Task 9 — read-only OPTION-001 AI CIO summary contract and View-link contract

Formal completion remains **80% of the 10-task Version 1 implementation plan**. Estimated full-goal progress is **92%**. Tasks 1–7 and 9 are complete. Task 8 remains blocked only on browser render/interaction verification. Task 10 repository packaging, authenticated provider health, 12-symbol product coverage, corrected headline freshness, and authoritative scheduled-event coverage are server-verified. Task 10 remains incomplete until dashboard registration and the user's complete order-disabled dry-run review.

## Current stopping point

Task 7 is complete. The focused Task 7 suite has 11 passing tests, the entire repository has 86 passing tests, and `git diff --check` passes.

**Task 8 is in progress and blocked only on browser-based rendered verification.** The JSON-first report builder, standalone dashboard renderer, template, CSS, client-only symbol filter, CLI report generation, five focused tests, and five generated artifact types are implemented. The exact CLI command succeeds after editable installation. On the live server the five paper-only artifacts were generated, all four JSON contracts reported `paper_only=true`, the HTML contained 12 governed rows plus its paper banner and symbol filter, and a temporary read-only server returned HTTP 200 on `127.0.0.1:8765`. Puppeteer and Chrome Headless Shell were installed under `tradebot`, but browser launch is blocked by missing OS libraries (`libatk-1.0.so.0`, `libatk-bridge-2.0.so.0`, `libXdamage.so.1`, `libasound.so.2`, and `libatspi.so.0`). Do not claim visual, interaction, console-error, or responsive verification until the reviewed packages are installed and the browser checklist passes.

Next action: run the frozen render checklist from `/workspace/scratch/cb8984e0c503/task8-ui-direction.md` in a browser-capable environment. Verify 375x812, 720x900, and 1280x800; keyboard-open an evidence details control; type `AAPL` in the labeled symbol filter and assert only AAPL remains; confirm no console errors or external requests. If those checks pass, run the focused and full Python suites, mark Task 8 complete in `progress.md`, update this handoff to 80%, commit, and sync GitHub. If the render exposes a defect, repair it before completing Task 8.

The Task 8 implementation is preserved as an explicit checkpoint commit on the feature branch, but Task 8 is not marked complete because rendered verification has not passed.

Task 9 is complete. The focused contract suite has 9 passing tests and the entire repository has 100 passing tests. The JSON schema is validated without an optional/skipped dependency. The contract is deterministic, contains no credential or account identifier fields, validates dashboard URLs, retains nullable unavailable values with blockers, and publishes fixed identity `OPTION-001` / `0DTE_OPTIONS` / version `1.0` / `paper_only: true`.

Task 10 repository packaging checkpoint is complete: runner script, three one-shot operational services, three timers, read-only dashboard service, deployment/operations documentation, and fail-closed health output are implemented. Five focused deployment tests and 105 full-suite tests pass. `bash -n` passes. The exact health command returns nonzero `CONFIG_UNAVAILABLE` without deployment credentials. No live Alpaca URL or embedded credential assignment exists in the deployment files.

Target-server checkpoint supplied by the user on 2026-09-13 CDT: GitHub CLI authentication succeeded as `percyagenticmay27-commits`; branch `feature/option-001-foundation` was cloned into `/home/tradebot/Trade-Option-Bot`; server HEAD is `af54018`; editable development installation succeeded; and the full suite reported `105 passed in 1.29s`. The protected environment file exists at `/etc/trade-option-bot/option-bot.env` with owner/group `tradebot:tradebot` and mode `0640`. Never print that file or its values. An Alpaca key was exposed in chat and must be revoked/rotated before any API health check.

Task 10 remains incomplete. The next read-only server action is to identify the process listening on `127.0.0.1:8091`, inspect its service/cwd/command line, and locate the authoritative active AI CIO dashboard/registry implementation rather than relying on backup artifacts. Then review the Option Bot's proposed dashboard service port for conflicts, configure the authoritative View link, run health, and run an order-disabled dry run. Validate all 12 product-coverage results, dashboard output, and AI CIO JSON. If root/systemd commands are needed, stop and give the user exact reviewed `sudo` commands. Do not enable paper submission until the user explicitly approves the dry-run evidence.

Dashboard discovery checkpoint supplied by the user: `dividend-allocation.service` runs `/home/tradebot/Trade-Dividend-Bot/paper_capital_allocation_server.py` as `tradebot` from `/home/tradebot/Trade-Dividend-Bot` and listens on `127.0.0.1:8091`; both `/` and `/strategy-review` return HTTP 200. The proposed Option Bot static dashboard uses port `8765`, so no listener conflict was observed. The authoritative source registry is `/home/tradebot/Trade-Dividend-Bot/config/enterprise_strategy_registry.json`; it currently declares only `DIVIDEND-001` and `SWING-001`. The approved Option Bot identity remains singular `OPTION-001`; a test fixture mentioning `OPTIONS-001` is not authority and must not silently rename the module.

**Critical server safety boundary:** `/home/tradebot/Trade-Dividend-Bot` is on `feature/dashboard-refresh-discovery-summary` at observed HEAD `30f481b` and has a very large dirty working tree with modified, staged, unstaged, and untracked files. Do not reset, checkout, restore, pull, clean, overwrite, regenerate, or broadly format that repository. Do not edit its registry until the exact publisher validation and portal-consumer contract have been read and a minimal, overlap-aware change is reviewed. Preserve all existing work.

Authenticated provider-health checkpoint: the user demonstrated HTTP 200 from the Alpaca paper account endpoint, AAPL stock snapshot endpoint, and AAPL indicative option snapshot endpoint using protected server credentials. The repository now contains a standard-library authenticated JSON transport and `health` performs exactly those three GET checks. It reports `READY` only when all three return 200, returns nonzero otherwise, and does not expose credentials or response bodies. The updated server health returned `provider_status=READY` with all three checks at 200.

Read-only coverage checkpoint: `coverage-once` queries active contracts for the requested ET trade date separately for all 12 governed symbols, requests indicative same-day snapshots only when contracts exist and product metadata is present, writes `results/option_001_coverage.json`, and cannot submit an order. It distinguishes `NO_EXPIRATION_TODAY`, contracts HTTP failure, snapshot HTTP failure, and incomplete exercise/settlement metadata. Eleven focused tests and 113 full-suite tests pass. Server execution and inspection of the 12-symbol report remain pending. This still does not prove quote/Greek completeness or event coverage.

First server coverage execution exposed a wrapper defect: `scripts/run_option_bot.sh` consumed the command name but discarded remaining CLI arguments, so an explicit `--trade-date 2026-09-14` was ignored and the report truthfully used the current ET date `2026-09-13` (Sunday). The wrapper now shifts only the command argument and forwards all remaining arguments. Alpaca also returned code `42210000`, `invalid underlying symbols`, for both `MRUT` and `MBTX`; coverage now reports these exact governed symbols as `UNSUPPORTED_UNDERLYING` with stable reason `ALPACA_INVALID_UNDERLYING` and never substitutes another product. Regression and full-suite verification pass with 114 tests. Rerun server coverage for 2026-09-14 after updating.

Corrected server coverage for 2026-09-14 found active contracts for NVDA (138), GOOGL (60), AAPL (94), MSFT (100), AMZN (80), META (244), AVGO (104), TSLA (118), XSP (560), and DJX (148). Alpaca reported AMERICAN style for the eight equities and EUROPEAN for XSP/DJX, but omitted settlement type; MRUT and MBTX were confirmed unsupported. A versioned product registry supplies only the absent settlement/product classification with explicit OIC/Cboe source URLs, retains the provider-reported null separately, and fails closed on any style conflict. The reconciled server rerun succeeded at `b60b6a6`; all ten supported products reported AVAILABLE, MRUT/MBTX reported `UNSUPPORTED_UNDERLYING`, and the full suite reported 115 passed.

Headline-intelligence checkpoint: `events-once` performs read-only HTTPS GETs against Alpha Vantage NEWS_SENTIMENT, Yahoo Finance RSS, and Google News RSS for every governed symbol. It records retrieval and publication timestamps in ET, source status, source attribution, deterministic deduplication, and risk categories. Missing or malformed sources remain explicit; the Alpha key is required and never written to output. Headline evidence may block or demand review but cannot clear the separate authoritative scheduled-event gate. Until the official Fed/economic calendar adapter is implemented and healthy, the report remains `event_gate=BLOCKED` with `SCHEDULED_EVENT_GATE_UNAVAILABLE`. Twenty focused tests and 122 full-suite tests pass locally.

First server execution at 09:05 ET exposed evidence-quality behavior that must not be accepted as final: Google News supplied as many as 100 results per symbol, historical risk headlines blocked most symbols, Alpha Vantage was intermittently unavailable, and Yahoo Finance RSS was unavailable for every symbol. The gate remained safely blocked and no order path was enabled. The classifier now retains all retrieved headlines for audit but marks only timestamps from five minutes in the future through 72 hours old as `FRESH`; older items are `STALE` and cannot block today's headline gate. Reports include total and actionable counts plus partial-source reason codes. Five focused event-intelligence tests and 123 full-suite tests pass locally. A corrected server rerun is required.

Corrected server execution at 09:15 ET reported 123 passing tests. Freshness filtering allowed GOOGL, META, XSP, MRUT, MBTX, and DJX headline gates to clear while fresh classified risk headlines continued to block NVDA, AAPL, MSFT, AMZN, AVGO, and TSLA. Google News was available for every symbol, Yahoo RSS remained unavailable for every symbol, and Alpha Vantage remained intermittent. Those source limitations are explicit and Google/Alpha/Yahoo remain supplementary evidence only.

Official scheduled-calendar checkpoint: a new source-attributed calendar layer reads the Federal Reserve FOMC calendar, the BLS official ICS release calendar, and the BEA release schedule over read-only HTTPS. It validates source signatures before treating an empty date as clear, blocks every date in a multi-day FOMC meeting, normalizes timed BLS/BEA releases to ET, and requires every configured official source to succeed. Any fetch or parse failure returns `SCHEDULED_EVENT_GATE_UNAVAILABLE`; any same-day event returns `SCHEDULED_EVENT_TODAY`. Sixteen focused tests and 129 full-suite tests pass locally. Live server parsing remains the next proof gate.

Initial server calendar execution at 09:26 ET reported BEA AVAILABLE but BLS and Federal Reserve UNAVAILABLE. Direct read-only diagnosis proved both sites returned HTTP 403 to Python's default request identity while accepting an explicit descriptive user agent (HTTP 200). `PublicHttpClient` now sends `Trade-Option-Bot/0.1 read-only event monitor` plus accepted JSON/RSS/calendar/HTML media types on GET requests. The focused regression first failed on the absent header and then passed; the full suite remains 129 passed. Server rerun is required.

Verified server calendar execution at 09:29 ET on `b40ae2e`: all 129 tests passed; Federal Reserve, BLS, and BEA each reported AVAILABLE; no same-day scheduled events were found for 2026-09-14; `scheduled_calendar_status=AVAILABLE`; and `event_gate=CLEAR`. The command remained read-only and order submission remained disabled. Remote Desktop Commander is connected to `ai-cio-platform` as `tradebot`, so subsequent non-root deployment, testing, scans, and report inspections can run directly without asking the user to copy commands. Root/systemd changes still require an explicit protected action.

Remaining external decisions still fail closed: authoritative scheduled Fed/economic calendar coverage; live AI CIO repository/View-link registration path and dashboard host/port; unsupported Alpaca products MRUT/MBTX; configured paper-comparison fee schedule.

## Important Task 7 behavior

- Every entry-window cycle produces the governed 12-symbol leaderboard in stable ordering.
- Provider failure produces `DATA_UNAVAILABLE` evidence for every affected symbol instead of a manufactured candidate.
- Market-closed and pre-entry cycles do not select trades.
- Cycles after 10:30 ET switch to management mode; 15:30 ET emits the mandatory-exit window.
- Portfolio selection allows zero, one, or two candidates and honors the $200 daily aggregate loss ceiling.
- The best neutral candidate is considered alongside the best qualified directional candidate.
- Same-exposure candidates are rejected with `CORRELATED_EXPOSURE` unless a documented justification flag is present.
- Cycle records are persisted before paper submission and duplicate cycle IDs are idempotent across process restarts.
- Shadow predictions are stored but cannot alter active scores.
- Shadow promotion cannot be enabled by runtime configuration; it requires offline proof and a code release.
- CLI defaults to the read-only `health` command; state-changing paper operations require explicit commands.

## Important Task 6 behavior

- SQLite audit records are append-oriented and written inside transactions.
- Each record type uses a unique idempotency key so process restarts do not duplicate records.
- Corrections append new records and reference the superseded record; history is not overwritten.
- Records retain canonical payloads, configuration/model hashes, source timestamps, and full rejected-delta evidence.
- The paper fill model never assumes a midpoint fill.
- A fill occurs only when the complete multi-leg natural market reaches the limit; improvement cannot exceed midpoint.
- An incomplete multi-leg quote is rejected and an unfilled entry expires after 10:30 ET.
- Open positions exit for profit, thesis failure, underlying invalidation, 50% of maximum possible loss, daily stop, or the 15:30 ET mandatory exit.
- Missing option data creates `DEGRADE`, never zero P&L or a false successful exit.
- Underlying invalidation remains active while option valuation is degraded.

## Important Task 5 behavior

- Base short-delta candidates: `0.08`, `0.10`, `0.12`, `0.15`, `0.18`, `0.20`
- `0.25` is conditional on strong directional evidence and explicit configuration
- Every attempted delta is preserved with acceptance or stable rejection reason codes
- Delta is a candidate-selection input, not a probability guarantee
- Touch probability is an independent versioned input; no `2 × delta` shortcut exists
- Exact payoff math enforces the `$100` maximum-loss gate
- Technical and expected-move boundaries, gamma, liquidity, protective-wing availability, and credit are hard gates
- Neutral regimes can produce asymmetric iron condors
- Butterfly body is derived from the expected landing zone rather than the vertical delta ladder
- Expected value is calculated from mutually exclusive outcomes, slippage, and fees
- Experience adjustments contribute zero unless an explicit validation flag is true

## Verification commands

```bash
cd /workspace/scratch/cb8984e0c503/Trade-Option-Bot
.venv/bin/pytest tests/test_orchestrator.py tests/test_portfolio.py tests/test_shadow.py -q
.venv/bin/pytest -q
git status --short
```

Expected at this checkpoint: 115 full-suite tests pass.

## Git and safety notes

The shell checkout cannot authenticate directly to the private GitHub repository. Previous tasks were committed locally and mirrored to the GitHub feature branch through the connected GitHub plugin by creating a full tree, creating a commit whose parent is the prior remote feature-branch commit, and advancing the branch ref without force. Do not overwrite `main`, force-update the branch, or include credentials.


## 2026-09-15 morning scan correction

The deployed timer invoked an advertised `scan-once` command that had no CLI implementation, so all four morning attempts fell through with exit code 2 before producing current reports. The command now validates the protected paper-only configuration and publishes the complete current-date 12-symbol report bundle with `order_submission_enabled=false`. Missing runtime evaluation evidence remains `DATA_UNAVAILABLE`/PENDING; no trade is fabricated and no order submitter is invoked.

TDD evidence: the public CLI test first failed with `scan-once: requires configured paper-only runtime`, then passed unchanged after the implementation. The full Option suite passes (130 tests). A deployed 2026-09-15 invocation produced current summary and leaderboard artifacts with paper-only true, order submission false, health PENDING, and zero selected trades.

## 2026-09-16 — Live scan bars and option-surface repair

- Root cause 1: scans near the 09:45 ET entry window requested bars only from 04:00 the same day, guaranteeing insufficient history for EMA/ADX/CHOP.
- Scans now request seven calendar days, calculate today's opening range only, and use the immediately previous completed session for high/low and volume context.
- Root cause 2: one stale, crossed, malformed, or Greek-less contract invalidated an entire chain even when other contracts were usable.
- Normalization now rejects bad contracts individually and keeps the surface available when at least one complete current contract remains. If none remain, it still fails closed with exact reasons.
- Root cause 3: quote freshness used the scan start time rather than the per-response receipt time. Each chain is now timestamped when its API response is received.
- Live verification removed `INSUFFICIENT_BARS` from all eight equity underlyings. XSP/DJX still lack compatible Alpaca underlying bars; MRUT/MBTX remain provider-rejected HTTP 422 products.
- Alpaca indicative AAPL verification returned 94 contracts with fresh quotes but zero Greeks and zero implied-volatility fields. OPRA returned HTTP 403: `OPRA agreement is not signed`.
- Massive MCP documents a suitable chain endpoint, but the connected plan returned `NOT_ENTITLED`. Missing Greeks therefore remain an external entitlement blocker and are not fabricated.
- Broker order submission remains disabled by design. No internal paper purchase was opened because no candidate had complete qualifying evidence.
- Verification: 18 focused indicator/live-scan/provider tests passed before the full-suite check. No root access was required.


## 2026-09-16 — Robinhood read-only Greeks research fallback

The connected Robinhood MCP was verified read-only against AAPL. Its option
quotes report bid/ask/mark, IV, delta, gamma, theta, vega, rho, volume, open
interest, probabilities, and source timestamps. No account, position, review,
or order endpoint was used.

OPTION-001 now accepts an optional externally collected Robinhood research
snapshot through ROBINHOOD_RESEARCH_SNAPSHOT_PATH. Alpaca remains primary.
Robinhood may replace only an unavailable Alpaca option surface, and only when
the snapshot is fresh, complete, labeled ROBINHOOD_MCP_RESEARCH,
research_only=true, and order_submission_enabled=false.

The adapter exposes no broker or order methods. Invalid source identity, stale
quotes, missing Greeks/IV, malformed contracts, or any claimed order authority
fail closed. Existing report contracts remain paper_only=true and
order_submission_enabled=false.

TDD evidence:
- Red/green: Robinhood quote normalization supplies IV and required Greeks.
- Red/green: any research snapshot claiming order authority is rejected.
- Red/green: fresh research fills an Alpaca MISSING_GREEKS surface.
- Focused provider/live-scan/CLI tests: 17 passed.
- Full Option suite: 141 passed; compilation and diff checks passed.

The server cannot directly invoke the ChatGPT connector. Scheduled use requires
a separate approved read-only exporter to refresh the snapshot near the entry
window. After-hours AAPL quotes were correctly rejected as stale for a new scan.
No live or paper order was submitted during this progression.

## 2026-09-17 — missing research snapshot fail-closed repair

The scheduled scan crash was traced to the CLI constructing a callable even when
`ROBINHOOD_RESEARCH_SNAPSHOT_PATH` was absent; that callable returned `None`, and
the surface resolver dereferenced it before candidate selection. The CLI now uses
no research provider when the path is absent, and the resolver defensively treats
a `None` result as unavailable optional research. The scan preserves the primary
per-symbol `DATA_UNAVAILABLE` evidence instead of aborting. Robinhood remains
research-only and order submission remains disabled.

## 2026-09-17 — SPX and complete Robinhood research fallback

Live read-only Robinhood chain evidence confirmed SPXW, XSP, RUTW, NDXP, XND,
and MRUT have same-day or frequent weekday PM expirations. SPXW is the primary
0DTE target; the AM-settled SPX chain is not mixed into that strategy. VIX was
weekly and DJI returned no chain. MGTN/CBTX/MBTX had same-day contracts but less
complete daily calendars.

SPX is now governed in OPTION-001. Directional bars for SPX/XSP use SPY as an
explicit market proxy; option contracts, quotes, IV, Greeks, liquidity, and
settlement remain the actual index evidence. Robinhood research can now rescue
Alpaca contract HTTP failures, empty/no-expiration responses, snapshot failures,
and missing Greeks. Missing or stale research still fails closed.

The service runner defaults `ROBINHOOD_RESEARCH_SNAPSHOT_PATH` to
`results/robinhood_option_research.json`. Four read-only external refreshes are
scheduled one minute before the 09:45, 10:00, 10:15, and 10:30 ET scans. They
may only write the research snapshot and cannot access accounts, positions,
orders, reviews, watchlist mutations, code, services, configuration, or capital.
Robinhood order submission remains disabled.

## 2026-09-18 — SPX risk tier and complete defined-risk candidate set

OPTION-001 now applies a symbol-specific risk ceiling instead of raising the
global option limit. SPX candidates may use at most $500 defined loss; XSP and
all equity/index alternatives retain the $100 limit. Combined daily defined
loss is capped at $500 and the two-entry ceiling remains. SPX and XSP share one
exposure group, preventing simultaneous selection.

Candidate generation and evaluation now support:

- bullish call debit spreads and bull put credit spreads;
- bearish put debit spreads and bear call credit spreads;
- debit butterflies, iron butterflies, and iron condors for neutral/range
  evidence.

Debit maximum loss is the conservative natural debit times the contract
multiplier. Credit maximum loss is derived from the complete legs and
conservative natural credit. Every leg retains the existing freshness,
bid/ask-size, relative-spread, Greek, and defined-risk gates. The neutral
butterfly body uses the indicator price as the expected landing zone.

The debit payoff model, risk governor, evaluator, dashboard classification,
and portfolio structure classification are debit-aware.

## 2026-09-18 — debit paper lifecycle completion

Debit candidates now pass through the same bounded paper lifecycle as credit
candidates without reversing their economics:

- paper multi-leg orders expose a positive limit price and an explicit
  CREDIT/DEBIT premium type;
- debit fills require the conservative natural cost to be at or below the
  limit and never assume midpoint execution;
- positions store the actual paper fill price as cost basis;
- debit profit is current value minus entry debit;
- debit loss is entry debit minus current value;
- profit targets use the configured fraction of actual maximum profit;
- loss exits use the configured fraction of actual maximum loss;
- thesis invalidation, underlying invalidation, daily stop, stale-data
  degradation, and the 15:30 ET mandatory exit retain precedence;
- JSON and HTML reports expose premium type, entry price, maximum profit, and
  maximum loss.

An end-to-end test proves risk admission, one complete paper multi-leg order,
conservative debit fill, actual-fill cost basis, monitoring, and profit exit.
The transport is simulated; no external order is submitted.

The scheduled scanner remains explicitly `order_submission_enabled=false`.
This completion makes the debit lifecycle safe and testable but does not
silently activate order submission. Enabling paper-order simulation remains a
separate supervised deployment decision.

TDD evidence recorded red before green for the governed risk configuration,
debit payoff profiles, debit candidates, directional/neutral structure
generation, debit evaluation, debit risk admission, SPX/XSP exposure grouping,
debit order representation, debit fill direction, debit exit direction,
actual-fill cost basis, and dashboard audit fields.

## 2026-09-22 Robinhood-first / Alpaca-paper execution repair

- `scan-once` now reads the governed Robinhood research snapshot before requesting Alpaca option contracts/snapshots for each symbol.
- Robinhood remains strictly research-only; its `order_submission_enabled=false` metadata no longer defines OPTION-001 broker execution authority.
- Alpaca remains the only broker adapter and is pinned to `https://paper-api.alpaca.markets`.
- Governed config now explicitly enables Alpaca PAPER order submission. Scan reports expose `order_submission_enabled=true` and `PAPER_EXECUTION` instead of hard-coded shadow-only state.
- A selected candidate is submitted only during 09:45-10:30 ET, only when the candidate came from an Alpaca-executable option surface, and only as one complete multi-leg paper order. Robinhood-only contract identifiers are never sent to Alpaca.
- If Alpaca option evidence is unavailable, verified Robinhood evidence may still support research/ranking, but that candidate is not execution-eligible until an Alpaca-executable contract surface exists.
- Current automated server scan timer remains 09:45/10:00/10:15/10:30 ET. The Robinhood snapshot file must be refreshed by the external read-only Robinhood MCP collector before those scans; the server repository itself contains no Robinhood credentials or direct Robinhood network client.
- Regression checkpoint after repair: `pytest -q` = 161 passed.

## 2026-09-24 — Robinhood-only local paper mode

- OPTION-001 no longer requires or calls Alpaca for scheduled scan, health, or coverage operations.
- The working Robinhood MCP connection is the sole provider for same-day contracts, quotes, Greeks, IV, volume, open interest, and 5-minute OHLCV indicator bars.
- SPX uses PM-settled SPXW only; index indicators use governed Robinhood proxy bars.
- Governed configuration requires `market_data_provider=ROBINHOOD_MCP_RESEARCH` and `order_submission_enabled=false`.
- Reports explicitly publish `paper_execution_mode=LOCAL_SIMULATION`, `live_trading_enabled=false`, and `broker_execution_enabled=false`.
- The snapshot gate requires fresh SPXW calls/puts, Greeks, and at least 20 valid Robinhood OHLCV bars before a scan may run.
- All four schedules use a same-process temporary-file validation and atomic rename. Administrative commands including `sudo`, `su`, `chown`, and `chmod` are forbidden.
- The early server timer remains harmless: incomplete or stale Robinhood evidence exits 66 without overwriting the last valid report.
- TDD evidence recorded red before green for the no-Alpaca transport boundary, Robinhood bar loading, and OHLCV completeness gate.
- Verification checkpoint: `pytest -q` = 162 passed.

## 2026-09-25 — Robinhood-only event and normalization repair

- `scan-once` no longer requires `ALPHA_VANTAGE_API_KEY` or uses the Alpha Vantage news endpoint. It builds a current event report from official Federal Reserve, BLS, and BEA calendars and the existing public Yahoo Finance / Google News RSS headlines. Official calendar failure still blocks trading.
- Robinhood option multipliers such as `100.0000` are accepted only when they represent a positive whole number; fractional or invalid multipliers remain malformed.
- Robinhood UTC five-minute bars are converted to America/New_York before session and 09:30 opening-range calculations. Timezone-naive bars are omitted.
- Tests were observed red then green for the missing-key scan, decimal multiplier, and opening-range bar timezone.
- Live Robinhood-only paper scan on September 25 used 6 PM-settled SPXW contracts near the index and 425 five-minute bars per supported proxy. The current BLS calendar listed an Employee Benefits release at 10:00 ET; the existing all-day `SCHEDULED_EVENT_TODAY` rule produced `EVENT_RISK_BLOCKED` for the symbols with usable surfaces. No paper contract was selected or filled; all broker submission flags remained false.
- The current report `results/option_001_events.json` was refreshed from official calendars and public RSS. The scan builds current event evidence again internally.


### 2026-09-29 vertical credit spread target update

Directional put/call credit spreads now search absolute short-leg delta targets 0.08, 0.10, 0.12, 0.15, 0.18, 0.20, and 0.25. The short leg must not exceed 0.25 absolute delta even within the target tolerance. Quote-derived maximum profit divided by maximum loss must be at least 15%; 15–25% is the desired range, but a return above 25% is not rejected solely for being higher. The prior fixed 80/20 expected-value heuristic remains visible for ranking, but its implied >25% profitability threshold no longer blocks otherwise qualifying vertical credit spreads. Other score, technical clearance, liquidity, gamma, and max-loss gates remain. Iron condor and butterfly profit rules are unchanged. The scan archive includes 0.25 rows for vertical credit spreads and annotates spreads below 15%; condors retain the original target ladder. Four scheduled Robinhood research prompts were updated to fetch 0.25 target short legs with protective wings. All execution remains local paper simulation; broker and live order submission stay disabled.


## 2026-09-30 daily event cache and quote sequencing
- Event collection is locked and attempted once per ET trade date; events-once reuses the daily report. Missing/stale/failed reports fail closed.
- scan-once performs no event network collection, saves option_001_scan_events.json, and evaluates SPX then XSP before remaining symbols. Actual per-symbol quote-age checks remain unchanged at 60 seconds.
- Four refresh automations prepare events before slow bars/chains and final quotes; archive includes exact scan event evidence.
- Verified: 170 pytest tests pass; today events-once succeeded and repeated invocation preserved content and mtime.
- Scope limitation: portfolio selection still follows evaluation of all symbols; this change does not implement immediate per-symbol paper fills or change risk limits. No scan/trade was run with stale research.


## 2026-10-01: direction-matched evidence gate correction
Added separate bullish and bearish scores with mirrored VWAP, EMA, prior-session breakout and explicit market alignment rules; missing alignment remains zero, never inferred bearish. Call credit / put debit candidates use bearish evidence; put credit / call debit candidates use bullish evidence; neutral structures use range evidence only. Scores below watch threshold now report NO_TRADE even with a valid structure. Thresholds 75/55, credit delta ceiling .25, profit/risk floor .15, freshness, event and paper-only controls unchanged. Regression tests observed failing before fix, then passing. No production cycle or order API invoked during correction.


## 2026-10-06 — Scheduled event allowlist
User authorized scheduled-event blocks only for BLS Employment Situation (jobs), BLS Consumer Price Index (CPI), and Federal Reserve FOMC rate decisions on the final meeting day. Other releases and FOMC minutes/first meeting day do not block. BEA removed from required calendar collection. Current daily cached reports are reclassified locally, preserving observed events and original retrieval time, with no additional daily network requests. Historical scan-event artifacts and archives remain unchanged. Headline risk checks, required-source availability, paper-only safeguards, verified metadata and 60-second quote limits remain in force. Focused calendar/cache/event tests: 21 passed. No strategy scan or paper trades run by this repair.


## 2026-10-07 — Verified economic-event windows; headline veto removed
- OPTION-001 trade eligibility consumes only verified BLS Employment Situation/CPI and official FOMC rate-decision/associated Chair press-conference events. News remains archived informational evidence and has no trade veto.
- Configured event_risk_window: before_minutes=30, after_minutes=30 (inclusive boundaries). Only scan times within a verified release window produce EVENT_RISK_BLOCKED. Missing/unverified calendar evidence produces DATA_UNAVAILABLE with source/event reason.
- Block audit includes event_type, official_event_name, official_source_url, scheduled_at_et, block_window_start_et/end_et and window-match reason. CLI archives scan-time policy in option_001_scan_events.json using existing archive pipeline.
- Once-daily collection preserved. Today's cached collection timestamp 2026-10-07T09:48:45.664741-04:00 was reused without network collection; at 10:39:34 ET the revised gate is CLEAR. Prior scan archives unchanged; no noon trading cycle or test round trips inserted.
- Red: window regression failed on whole-day CPI block; integration headline-veto regression failed blocked=True. Green: 70 tests passed across official event windows, scheduled events, Robinhood event/scan, daily cache, intelligence, CLI/config, research/freshness and verified metadata suites.
- All quote-age, metadata, score, delta/risk and paper-only broker-disable safeguards retained. Other existing worktree changes preserved.


## 2026-10-09 — Explicit contract lookup filter repair

Reproduced against the authorized Robinhood research connection: SPXW expiration_dates=2026-10-09 returns contracts; adding tradability=tradable returns an empty list. Expiration plus state=active and type=call succeeds with chain_id or chain_symbol. This is a verified upstream query-combination defect; the connector implementation itself was not modified.

Updated all four existing Refresh and Scan Options automations (09:45, 10:00, 10:15, 10:30 ET) without changing schedules or trading rules. Query each verified chain and side with expiration_dates, state and type, omit upstream tradability, then explicitly enforce matching chain_id/chain_symbol/expiration/type/state and tradability=tradable on returned rows. Preserve actual returned fields. Follow opaque cursors verbatim (or extract cursor from a URL), deduplicate UUIDs, and audit completeness; never assume the first 100 contracts are the full list. Refresh final quotes before publication and keep the 60-second freshness guard. Existing quote, metadata, bar, event, entry-window, delta, loss and daily-position gates remain in force.

Live list verification: SPXW PM: 308 calls and 308 puts, four pages per side, all tradable. XSP: 282 calls and 282 puts, three pages per side, all tradable. NVDA: 88 same-day calls returned; sampled contracts are position_closing_only at the afternoon verification, which excludes new paper entries. Quote lookup succeeded for 20 actual SPXW/XSP UUIDs; some returned missing Greeks or zero bids, requiring rejection rather than fabricated values. Quote timestamps were approximately 2026-10-09T19:56Z. This verification is outside the 09:45–10:30 ET entry window and is not a successful paper-trade cycle or a current strategy approval. Existing stored strategy reports are dated October 8, not today's evidence. No runtime reports or paper positions were overwritten by the lookup verification. All execution remains local paper simulation.


## 2026-10-12 — Persistent local paper execution and refresh scheduling

User authorized implementation of simulated option entries/exits only; live trading and every broker order endpoint remain disabled. Dividend and Swing repositories were not modified.

Verified root causes: build_scan_report hardcoded open/completed to empty and CLI scan-once never invoked a paper executor; manage-once/close-all-paper had no runtime implementation. The host timer validated an existing 60-second snapshot without collecting it. The four connector refresh tasks launched just one minute before scan targets, and today's final snapshot arrived at 09:41 CT, after the entry window.

Implemented option_bot.local_paper.LocalPaperSimulation, called by scan-once, manage-once and close-all-paper. Authoritative state is results/option_001_paper_ledger.json: lock-protected, atomic writes, exact instrument UUID/expiration/strike/right/leg quantity and original quote provenance, open/completed history and per-leg simulated fill events. No broker transport is accepted. Broker/live/order-submission flags stay false. Conservative natural fills buy at ask/sell at bid, using sufficient displayed size and fresh actual quotes. Entry revalidates contract identity, tradability, approved product metadata, Greeks, IV, expiration and risk at the actual fill price; optimistic midpoint limits do not force fills.

Entry window remains 09:45–10:30 ET, inclusive of the final minute. No backdated entries. Configured per-trade $100/$500 SPX, $500 cumulative daily defined loss and two daily entries persist across restarts and closes; closing does not reset the daily budget. No same-symbol daily reentry or unapproved correlated exposure. Management uses existing PositionManager profit/loss/time rules: debit target at 50% maximum profit, credit target at 50% captured opening credit, half-maximum-loss stop and 15:30 ET mandatory exit. These are observed-quote polling decisions, not guaranteed fills between checks. Missing/stale exit quotes retain an explicitly DEGRADED open position and pending exit, never a fabricated closure.

Reports now derive actual open/completed counts, daily entries/risk, realized/unrealized P/L, rejections and new_events from the ledger. Management preserves the existing leaderboard instead of deleting scan history. Pending refresh requests are written to results/option_001_refresh_request.json; a management run cannot incorrectly fulfill a pending entry-scan request. The host still has no Robinhood connector credentials: fresh data is collected through the authorized read-only cloud connection before publication. scripts/publish_paper_management_quotes.py publishes held-leg snapshots from actual connector quote objects, retaining their timestamps.

Schedules updated using existing task slots. The 10:00/10:15/10:30 ET tasks start at 08:45/09:00/09:15 CT for slow preparation, reuse only current-day verified metadata and historical bars, refresh current bars/quotes, include every held leg, then publish immediately before execution. The first existing Options task now runs hourly at :20 CT from 08:20 through 14:20: its 08:20 launch prepares the 09:45 ET entry scan; 09:20–13:20 launches manage held positions only; 14:20 refreshes held-leg quotes and closes before the deadline. Four original entry targets remain. Separate management/close task creation was rejected by the account's five-task limit; reusing the first existing task avoided removing any morning scan or closing report. Slow connector collection can still miss a target; record the failure and never extend the entry window or relax freshness.

Regression evidence: 9 original lifecycle tests reproduced hardcoded empty positions/missing command handling. Additional failing tests proved missing-Greeks entry rejection, refresh publishing/handoff and refresh-command isolation. Full suite: 219 passed, including debit and credit entry/exit cashflow validation. Shell syntax check passed. Two existing provider-health expectations were brought into alignment with the already-authorized October 6 calendar policy (missing official evidence = UNAVAILABLE; required sources BLS/Federal Reserve, no BEA); production event behavior was not changed.

Installed runtime verification: current stale scan rejected with exit 66 and durable PENDING_CONNECTOR_REFRESH, preserving stale quote timestamps; manage-once succeeded, broker_submissions=0, empty production ledger, zero paper entries/risk. No historical selected candidate or validation fixture was inserted into production positions. A harmless live Robinhood quote lookup verified the working connection. First actual scheduled entry under the repaired runtime remains to be observed in the next eligible morning session.


## 2026-10-13 — Stale data recovery and headline audit

Root cause: run_option_bot.sh detected stale research, wrote PENDING_CONNECTOR_REFRESH and exited 66. The host has no Robinhood collector credentials, so only the authorized read-only connector can fulfill the request. Added src/option_bot/refresh_recovery.py and scripts/refresh_and_resume.py: after actual collection, publish through the existing metadata/freshness validator, revalidate, resume the governed command immediately, request recollection if publication or runtime is stale, and preserve the entry window. Late refreshed scan requests run manage-once and resolve the original request as MISSED_ENTRY_WINDOW. Hardened refresh_queue.complete_refresh so an AVAILABLE result with stale data cannot complete a pending request.

Updated the existing four entry connector workflows to fulfill pending refreshes and recollect/retry up to three attempts in the same scheduled run. Preserved all schedules. The existing hourly management/closing workflow also retries only held-leg quote collection/publication and its original command; it never opens new entries. Successful daily news remains cached; a failed daily collection retries once on the next scheduled entry run, within the existing four-attempt daily limit. No new schedules, broker credentials, live orders, or risk overrides.

Regression tests first reproduced stale same-command request incorrectly marked completed and missing recovery path (5 failures); after implementation the complete suite passed: 229 tests. Live evidence: actual SPY current-session 5-minute bars and 29 SPXW/XSP quote responses were collected. Initial publication correctly refused STALE_RESEARCH_QUOTES, because some quote responses carried old timestamps despite a fresh API call. A fresh second collection retained 16 SPX and 10 XSP contracts after rejecting stale/incomplete quote rows without redating them. At 2026-10-13T18:50:49Z the validated snapshot published, manage-once exited 0, recovery status RESUMED / MISSED_ENTRY_WINDOW, 0 new paper events and 0 broker submissions. Temporary candidate-building harness removed after verification; raw recovery evidence retained in results. These were afternoon recovery checks, not fresh strategy approvals or paper entries.

Saved headline audit: daily report contains company product/M&A/lawsuit headlines but also cross-symbol bank earnings, Google-backed upgrades categorized as analyst events, and fund share acquisitions categorized as corporate M&A. These broad keyword/identity matches can create false risk blocks. This change reports that separate issue without silently altering the approved headline gate or today's once-collected news report.


## 2026-10-13 — User-confirmed narrow event veto policy

Event vetoes apply only to verified BLS Consumer Price Index / Employment Situation and verified Fed Chair events in the existing ±30-minute window, plus the exact stock's confirmed earnings report on the New York trading day (AM or PM). Ordinary headlines, another company's earnings, other report dates, product launches, M&A, lawsuits, analyst changes, other Fed speakers, and a rate decision alone cannot create an event veto. Missing/tentative required calendar evidence stays explicit DATA_UNAVAILABLE.

The active evaluator already contained the narrow scheduled-calendar and exact-symbol earnings policy, but raw news collection still emitted BLOCKED for generic keyword categories. Removed that contradictory collector veto and retained categorized headline context. Reclassified today's daily cache locally using its existing successful earnings/calendar evidence, without any news network request or change to headline content/retrieval times. All 13 symbol headline and earnings gates now read CLEAR in today's cache. Updated all four existing entry connector prompts to preserve the policy and once-per-day successful unfiltered earnings collection. Updated older assertions to the authorized policy and added regression checks for ordinary headlines, cross-symbol/other-day earnings, AM/PM same-day earnings and rate-decision exclusion. Stale-data recovery, 75%-POP eligibility, paper-only execution, risk limits and entry cutoff remain unchanged. No strategy scan or trades were run by this policy update.

Validation completion for the narrow event policy: 252 full-suite tests passed. The integrated earnings rejection test supplies exact-symbol, company-confirmed same-day calendar evidence and verifies rejection occurs before quote/bar work. Today's cached headline content and original retrieval timestamps were preserved. No paper trades were executed.


## 2026-10-15 — Fed Chair topic precision

User authorized ignoring Fed appearances that are not about inflation or interest rates. Revised scheduled-event policy to VERIFIED_CPI_JOBS_FED_CHAIR_TOPIC_WINDOWS_V4: a FED_CHAIR_EVENT now qualifies only when the official calendar event title/subject/topic/description explicitly contains inflation, interest rate(s), or monetary policy. Ordinary/general/unknown-topic speeches and discussions no longer veto. A FOMC Chair press conference remains inherently a monetary-policy event. Role matching remains Chair-only; a rate decision alone, other Fed officials, PPI/PCE/JOLTS/ADP/weekly claims and ordinary news do not veto. Existing inclusive 30-minute-before/after windows, BLS CPI/Employment Situation and exact-stock same-day earnings gates remain unchanged. This is not an all-day macro-event block.

Verified cause: is_blocking_scheduled_event previously accepted every FED_CHAIR_EVENT regardless of subject. The scan regression reproduced VERIFIED_EVENT_RISK_WINDOW before any market evaluation for a general economic discussion. New tests: 10 failed/7 passed before implementation; focused suite after implementation: 54 passed; complete suite: 269 passed, exit 0. Covered general/missing topics, explicit policy topics and topic fields, collector-to-parser audit retention, cache reuse without recollection and actual scan progression. Existing broad-Chair positive fixtures now explicitly state inflation/interest-rate topics; positive blocking assertions were preserved.

Calendar collection now retains all observed scheduled events separately from the qualifying subset, so ignored events remain auditable. Reclassified today's successful cache using daily_event_report under its existing lock, without new collection. Today's 23:30 ET IMF conversation has no explicit qualifying topic in its saved official description; daily event gate and current scan-time macro gate are CLEAR, blocking events empty, observed event retained. Original retrieval time and symbol/headline evidence were preserved. Hash checks confirmed paper ledger, prior scan-event artifact and historical scan archives were unchanged. No new scan, simulated fill or broker submission was executed by this repair. This macro clearance alone does not establish a trade-qualified spread.

Updated only the prompts of all four existing option entry/management workflows to the same topic rule; schedules, enabled states, paper-only authority, 75%-POP, risk/freshness limits and daily collection/retry behavior preserved. The active server worktree remains authoritative and contained extensive earlier uncommitted work; no reset, blanket checkout or replacement from the older GitHub branch was performed. Changes and validation are on /home/tradebot/Trade-Option-Bot; pre-edit copies and red/full-suite logs are in /tmp/option-fed-topic-20261015.


## 2026-10-15 09:12 CT — User-requested governed paper practice scan

User requested a practice credit spread/iron condor/butterfly run under existing rules. Reused today's verified contract metadata/discovery and successful daily event/earnings evidence, obtained actual current-session RTH 5-minute Robinhood bars for SPY/IWM/DIA and configured equities, and refreshed 41 actual option quotes in batches <=20 using the authorized read-only connection. Built a practice candidate with original quote timestamps, completed bars only and no fabricated market fields. Quote publication validated CURRENT; refresh_and_resume invoked the normal scan-once, exit 0, at 10:12:05.959830 ET / 09:12:05 CT. Checked 13 governed symbols; available option surfaces were SPX 24, XSP 16, MRUT 1. Others remained explicit empty/unavailable, with no invented contracts. Macro gate CLEAR; zero new simulated fills, zero open/completed, daily entries/risk zero, zero broker submissions.

SPX/XSP directional score 30 vs required 75 and range score 0; best displayed structures were call debits, NO_TRADE SCORE_BELOW_THRESHOLD. Read-only replay of the exact recorded input/time through the native generator (never the simulator) retained credit-attempt rejection details: SPX 4 technical-clearance and 4 profit/risk-floor rejections, 3 absent near-delta targets; XSP 3 profit/risk-floor rejections and 4 absent near-delta targets. Counts overlap by attempt. MRUT lacked near-delta put contracts. Bullish route did not invoke neutral condor/butterfly generation; neither neutral family was approved or filled. No score/POP/delta/risk/time window was relaxed.

Unresolved implementation finding: SPX support 765.25/resistance 776.30/landing 767.3222 came from SPY bars while SPX option strikes were in the 7,600 range, so technical-clearance comparisons mix units. This was observed in native generator inputs and source; it invalidates treating SPX technical-clearance vetoes as fully verified. This practice request did not change production source or fix the proxy-scale issue. Earlier scan had also selected debit candidates with unavailable POP; the executor correctly rejected them. Do not present heuristic EV or short-delta POP as guaranteed probabilities.

Complete manual-run evidence preserved separately at results/practice_runs/2026-10-15/091205_CT; scheduled scan slots and historical archives were not overwritten. Temporary builder removed after use.


## 2026-10-15 09:38 CT — Targeted 7675/7670 put-credit practice

User requested another governed practice evaluation of the screenshot spread. Ran a current targeted read-only evaluation, never LocalPaperSimulation or a broker order endpoint, because the unchanged 09:30 CT entry cutoff had passed. Verified both same-day active/tradable SPXW put UUIDs using the working read-only Robinhood connection. Quotes at 14:37:40 UTC were 58.92/59.44 seconds old at evaluation 10:38:39.475426 ET, within the unchanged 60-second limit. Refreshed actual SPY RTH 5-minute bars and used completed bars plus retained prior sessions; official daily event cache was reused and macro gate CLEAR.

Sell 7675 put bid 6.80, buy 7670 put ask 5.80: credit $100, maximum loss $400, profit/risk 25% pass. Exact short delta -0.275328 fails the 0.25 cap; delta-implied POP estimate 72.4672% fails 75%. Entry window is closed. Native evaluator was NO_TRADE with no valid structure; bullish/bearish scores both 20, range 0, bullish bias. Native technical-clearance rejection still uses SPY support 765.25/resistance 776.30 against SPX strikes; this remains an unresolved implementation defect, not validated evidence that the spread was technically unsafe. This current quote cannot prove eligibility at an earlier screenshot timestamp.

Evidence: results/practice_runs/2026-10-15/put_7675_7670_0937_CT/{input.json,targeted_research.json,evaluation.json}. Hash comparisons confirmed production ledger, summary and prior scan-event artifact unchanged. Zero new paper entries and zero broker submissions. No source/config/schedule/risk override was made.


## 2026-10-15 09:45 CT — Independent moving-market practice search

User directed independent candidate discovery instead of following their selected strikes. Rechecked current SPXW/XSP PM chains and read-only SPX index (7717.17 as of 10:43:30 ET). Used today's existing complete contract metadata, independently refreshed 126 option quotes across SPX strikes 7615–7815 and XSP 761–782, plus actual SPY current-session RTH 5-minute bars. Retained 78 SPX + 42 XSP fresh/complete contracts; six incomplete quotes rejected. No claim of a complete fresh option universe. Evaluated 10:45:10.448601 ET, all retained quote timestamps within 60 seconds; completed bars only.

Independent vertical numerical screen found three alternatives using conservative short bid/wing ask: sell SPX 7685 put/buy 7680 put, $80 credit/$420 max loss/19.05% profit-risk/short delta 0.219633/delta POP estimate 78.0367%; sell 7745 call/buy 7750 call, $80/$420/19.05%/0.227328/77.2672%; sell 7750 call/buy 7755 call, $70/$430/16.28%/0.191848/80.8152%. Quotes as of 09:44:30–09:44:59 CT, not guaranteed fills. Screening used configured loss/short-delta/POP/credit-floor/size/gamma/spread requirements; it is not full technical/strategy approval.

Native read-only evaluator now classified the updated SPY bars NEUTRAL, range score 100, bullish/bearish scores 20. It selected an SPX iron butterfly and XSP iron butterfly, both with probability_of_profit=None. Thus a TRADE label in the strategy evaluator is not an executable paper entry under the executor's required 75% POP guard. SPX butterfly body was wrongly near 7635 because the unchanged proxy-scale defect used SPY landing zone 768.20 against SPX strikes. Condor attempts hit MAX_LOSS_LIMIT; inspection shows neutral put-wing selection uses min strike rather than the nearest lower strike, a separate implementation issue requiring reproduction/fix. No production code change made in this practice run.

Evidence: results/practice_runs/2026-10-15/independent_0940_CT/{research.json,input.json,evaluation.json}. Production ledger/summary/scan-event hashes unchanged. Zero new simulated entries or broker submissions. Entry cutoff remained closed; no late entries or overrides. Temporary screening helper removed.


## 2026-10-15 — Index technical units, actual alignment, condor geometry and POP selection

User authorized fixing incorrectly rejected put spreads and missing market alignment, and supplied an iron-condor example. Changes apply only to the active Option Bot worktree. Existing source contained substantial earlier uncommitted work; no reset, blanket checkout, commit, push or deployment from the older GitHub branch was performed.

Added option_bot.market_context: the Robinhood snapshot adapter consumes actual raw SPY/QQQ 5-minute RTH historicals and actual equity/index reference quotes from a top-level market_context. It preserves market prices and venue timestamps; no prices are inferred from option deltas or hardcoded SPX/SPY factors. Complete observed SPY/QQQ session grids supply above/below VWAP alignment votes. Missing, stale, interpolated, duplicate or interior-gap benchmark data produces an explicit unavailable reason rather than a false zero vote. Native index bars retain native units; proxy-derived support/resistance/ATR boundaries/landing zones are converted to target index units using contemporaneous actual index/proxy prices under the existing 60-second freshness limit. Per-scan leaderboard rows carry audit evidence. This projection is an estimate of proxy-derived technical levels, not a claim of observed historical SPX OHLC. Source contract and collection instructions are in docs/MARKET_CONTEXT.md.

Condor generation now chooses the nearest lower put wing rather than the farthest tail strike, checks call as well as put target-delta tolerance and rejects overlapping short strikes. Existing neutral regime/score decisions remain. Candidate POP availability and >=75% are checked before ranking, preserving eligible alternatives instead of selecting a higher-reward candidate that the executor must reject. The same minimum POP constant is shared with local paper execution. Missing butterfly/debit POP remains unavailable, never fabricated.

An independent review reproduced a further real-input identity defect: actual snapshots label all contracts symbol=SPX/XSP, collapsing entry quote maps. Normalization now uses the exact instrument_id as leg identity, and paper quote matching resolves that ID while preserving legacy names and held-position instrument IDs. Regression uses the actual underlying-symbol schema, distinct leg IDs and conservative quote arithmetic. No production ledger position was inserted or changed.

Red/green: initial public scan/condor/POP regressions recorded 10 failures; the separately minimized call-side target regression failed before production edits. Raw-connector-to-scan regression failed before normalization was added. Actual-schema identity regression failed with one unique leg symbol; gap/duplicate alignment regressions failed before their checks. Current focused repairs: 15 passed. Complete suite: 284 passed, exit 0. Existing direction/debit payoff fixtures now explicitly provide test POP rather than relying on the formerly unchecked missing value; all original directional/payoff assertions remain.

Fresh actual connector evaluation at 2026-10-15T11:07:15.448891-04:00 used 28 independently selected option contracts, actual current SPY/QQQ RTH bars and contemporaneous SPY/SPX/XSP quotes. It confirmed SPY above VWAP and QQQ above VWAP, two bullish votes. SPX ratio was 10.03411303512552246943067058 (SPX 7730.08 / SPY 770.38), not an assumed 10. SPY support 765.25 became SPX support 7678.605000129806069731820661. XSP ratio was 1.003413899633946883356265739. Current strategies did not approve a trade: directional score 70 <75 and generated debit candidates lacked POP; missing/invalid candidates remain explicit. An earlier large-batch attempt correctly rejected stale benchmark context, then a compact fresh recollection passed context validation. Actual evidence is in results/repair_verification_20261015/{research.json,evaluation.json}, raw input results/repair_context_input.json. This was evaluate_live_scan only, no paper executor or broker transport. Hash checks confirmed production ledger, summary and saved scan-event evidence unchanged.

All four existing entry workflow prompts now collect raw market_context near final quotes. Actual get_indexes reports MRUT reference quotes unavailable through MCP; MRUT remains explicitly unavailable, never estimated. Management/closing routing is exempt from entry context collection. Schedules and enabled states were read back unchanged; desired prompt content matched exactly. Successful daily news cache/retries, current quote recovery, regime/score/POP/delta/premium/liquidity/gamma checks, $100 default/$500 SPX/$500 daily/two-entry limits, correlation restrictions, entry cutoff and paper-only authority remain in force. The old production market snapshot has not been redated or replaced: the next normal collector refresh supplies new context. No late paper entry or live order was created.

Independent fresh source audit confirmed all repaired objectives and preserved boundaries, with 284 tests passing and 15 focused tests failing against the backed-up source then passing against current source. The audit independently checked actual input transformation, both ratios and complete benchmark votes. It does not constitute observation of a future scheduled production run.

Final independent prompt audit confirmed all four workflows match the deployed raw context mappings and preserve cache, freshness, cutoff and management routing. No substantive integration issues found. Future scheduled execution remains unverified. Verification helper retained with evidence as results/repair_verification_20261015/probe.py and removed from results root.


2026-10-16: User-authorized fixed expected-value scenario changed to 75% maximum profit minus 25% maximum loss. This is a scenario heuristic, separate from actual setup POP (minimum 75%), and does not model early exits. Non-vertical expected value <=0 now reports EXPECTED_VALUE_NON_POSITIVE; score failures independently report SCORE_BELOW_THRESHOLD. Vertical credit return-floor behavior, all risk limits, entry cutoff and paper-only authority are unchanged. Regression coverage: tests/test_expected_value_policy.py.


2026-10-16 clarified user policy supersedes prior 75/25 scenario: remove fixed expected-value veto and ranking tiebreaker entirely. expected_value is null because no calibrated EV model exists. Keep directional/regime scoring, actual structure POP >=75%, combined condor POP, short delta ceiling and all liquidity/return/risk/correlation/entry gates. No live execution or historical report rewriting.

## October 20 — high-delta directional debit spreads
User authorized short-leg absolute delta as the probability proxy: bullish CALL_DEBIT_SPREAD short call >= +0.75; bearish PUT_DEBIT_SPREAD short put <= -0.75. Model label: short-leg-absolute-delta-proxy-v1. This is an approximation for expiration finish/max-profit, not calibrated POP, touch probability, or likelihood of reaching the early exit target.
StructureGenerator now searches all qualifying short legs and available deeper-ITM long legs in the collected surface, retaining distinct strike-pair identities. Require maximum profit / debit cost >= 0.20 at conservative long ask minus short bid; preserve max-loss, score/regime, liquidity/gamma, event, freshness, correlation, two-entry/$500 and paper-only gates. Credit/condor/butterfly rules unchanged.
All four existing Option collection prompts updated and read-back verified to include actual high-delta .75/.80/.85/.90/.95 discovery and deeper-ITM long wings, without changing schedules, SPXW-first/XSP-second priority, entry cutoff or management routing.
Screenshot $4.50 debit on a five-point spread fails: $50/$450=11.11%; $4.30 also fails ($70/$430=16.28%). Five-point spread needs debit <= 5/1.2 (about 4.16 at penny increments).
Validation: five new behavioral tests observed failing before implementation, then passing; full suite 294 passed. Existing structure fixtures updated to include ITM debit pairs under the new authorized policy, preserving credit assertions.
No live market scan, synthetic ledger write, broker submission or fill performed for this implementation.


October 21, 2026 — User extended entry cutoff to 11:00 AM America/Chicago (12:00 ET), retaining 09:45 ET start and 15:30 ET mandatory exit. Updated runtime config, validation, risk/fill/orchestrator/recovery defaults and four existing automation prompts. Hourly 09:20/10:20 CT cycles now scan entries; 11:20 CT onward remains management/closing. Risk and paper-only authority unchanged.

October 23, 2026 — User authorized technical scores as direction/ranking guidance, not entry restrictions, for paper testing. Model policy ADVISORY_DIRECTION_AND_RANKING is wired through Robinhood scan CLI into SetupEvaluator. Otherwise qualified generated structures are TRADE regardless of numeric score; scores stay in ranking and reports with explicit technical_score_policy. Missing evidence/structures still fail, and regime/direction generation, technical clearance, POP/proxy, returns, liquidity, freshness, event, daily risk/correlation and cutoff gates remain unchanged. Defaults outside the configured paper path retain MINIMUM_SCORE_GATE. No broker authority or historical report/ledger changed. Eight new behavioral tests failed before implementation and pass after; full suite 302 passed (2.03s). Four existing automation prompts updated without schedule changes.

October 23 — Daily decision history: immutable per-scan JSON under results/decision_history/YYYY-MM-DD, daily README tables and weekly index. Runtime logs observed indicator/regime and contract data, attempt deltas/wings/natural prices/payoffs/returns, policy values, rejection reasons and execution/daily-risk outcomes. Dashboard Decision history links to daily/weekly/latest records. Technical score stays advisory under current policy. Latest existing report imported with original timestamp and explicit historical origin; uncaptured values are unavailable, never reconstructed. No trading-rule changes or synthetic fills.

October 23 — User superseded directional debit collection with DIRECTION_FIRST_CREDIT_ONLY_V1. Determine regime from completed current actual bars before candidate lookup/quotes: bullish puts only/put credit, bearish calls only/call credit, neutral both sides/existing neutral structures. Shared collection_policy.collection_plan and live_scan.indicators_for_bars keep planner/evaluator direction consistent. scripts/plan_option_collection.py produces an auditable plan from actual raw historicals plus verified history; stale or missing direction yields no allowed candidate types, never assumed neutral. Config enables directional_credit_only generation, removing debit attempts from active paper path while retaining historical/default debit code for legacy records/tests. All held legs remain mandatory regardless of side. Four existing automation prompts updated to perform this routing before lookup, with plans archived and opposite side intentionally skipped. Schedules and other strategy/risk/POP/event/technical-clearance/freshness limits unchanged. Tests: six new routing cases; full suite 310 passed. Actual stale cached-bars planner execution returned DATA_UNAVAILABLE and no sides as intended. No live quote scan or paper fill claimed.

October 23 — Approved paper Bollinger experiment BB20_5MIN_2SIGMA_PLUS_020_V1: 20 completed RTH five-minute closes; SMA, population SD; base +/-2 sigma with extra .20 sigma buffer. Only neutral SPX/XSP condors require short put strictly below lower2.2SD and short call strictly above upper2.2SD. Prior completed RTH bars permitted for 20-bar warmup. Incomplete/stale/zero-variance bands fail unavailable. Proxy source SPY bands are explicitly audited and projected using fresh actual index/proxy reference ratio, never synthetic SPX bars. Planner includes bands; evaluator records base/buffer/projected limits in context and decision history. Existing regime/POP/risk/liquidity/events/exits/cutoff unchanged; no VIX veto introduced. Four existing prompts updated without schedule changes. Five new tests; full suite315 passed. Saved actual-bar replay calculation recorded separately; no new live scan, broker order or paper fill from implementation.

## 2026-10-27 user-authorized intraday clearance
Robinhood strict-context evaluation and shared prelookup planner now use CONFIRMED_INTRADAY_CLEARANCE_V1: nearest active completed-RTH five-minute 2-left/2-right swing or first-15-minute opening boundary. Prior-session extremes remain context only. Completed close through invalidates; completed close back across reclaims. Missing required side, incomplete opening/grid, or stale bars is DATA_UNAVAILABLE. VWAP two-interval slope is audited context (no new veto); existing regime, ATR14 expected bounds, Bollinger condor, delta/return/risk/freshness/exits remain. Actual index/proxy ratio projection remains in force. No backdated fills or automatic acceptance of screenshot levels.

## Exit observation research — authorized October 27
Added append-only results/position_observations/YYYY-MM-DD.jsonl records at each actual local paper cycle: time, position identity/legs, status, executable liquidation/P&L where available, reasons and source quote evidence. DEGRADED records preserve missing P&L; no synthetic observations or retrospective fills. Ledger persistence precedes observation logging. Existing recorded trade and exit thresholds unchanged.
Observation gap remains operational: systemd management every2min cannot fetch Robinhood; refresh_queue only writes a request. A connector-side frequent held-UUID refresh/publication/resumption path is still required before claiming reliable2min monitoring. No new schedule installed.
Shadow comparison specification: compare existing stop, credit-based stops, strike-touch/confirmed-break, and VWAP+15m/30m SMA100 slope reversal using actual contemporaneous quotes only. Report mean realized loss, mean win, expectancy per trade (all P/L/count), sample size, observation coverage and gaps. False exit means observed shadow exit followed by observed baseline profit target before baseline stop/time cutoff. Missed recovery means observed post-shadow-exit recovery to entry value before baseline stop/time cutoff. These are counterfactual observed-path measures, not fabricated executable fills. Missing path or quotes=UNSCORABLE. Today's two endpoint observations do not establish first stop breach or false exit. Research comparison runner and higher-timeframe context remain pending.
