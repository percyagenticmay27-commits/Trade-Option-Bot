# OPTION-001 operations repair — version 1.0.0
Prepared December 21, 2026. Source implementation and tests are separate from activation and live-session proof.

## Incident evidence
The server scan timer fired at 08:45, 09:00, 09:15 and 09:30 CT and exited on stale Robinhood snapshots. The wrapper persisted PENDING_CONNECTOR_REFRESH but had no authenticated collector to satisfy it. Four ChatGPT option workflows were paused. The server management and close timers were not installed. A separate 08:45:45 CT invocation opened one XSP VWAP shadow spread, closed at 11:59:16 CT for +$12 simulated P/L. Later recorded invocations were management-only, not fresh entry evaluations. Dedicated shadow files retained morning bars, and the retest file retained December 3 bars. The event gate was CLEAR.

The unchanged pre-upgrade deployment passed 482 tests. Its actual source, dirty-worktree patch, Git history and installed scan units were hash-verified before edits. Private checkpoint:
.ops-checkpoints/OPTION001_OPS_PRE_20261221T211521Z
Source archive SHA256:
ccf9b79e74b6189cfca0c11b5d96fe44c44018fc88a3a71d9163ccbd101e45cf
This checkpoint preserves prior uncommitted work. Do not reset the live checkout to its older HEAD.

## Scope and preserved behavior
Only collection, operational scheduling, recovery, per-book invocation and reporting change. Existing configuration, indicator/signal modules, entry cutoffs, structure selection, quote age 60 seconds, risk limits, natural bid/ask paper fills, stop/target/Barney rules, hold-to-expiration exceptions and paper ledgers are preserved. No retrospective trades, source timestamp replacements, synthetic benchmark candles, broker orders or account access are authorized.

There are EIGHT OPTION-001 books: baseline, early reversal, opening range, opening retest, EMA250/450, baseline BWB, early-reversal BWB and VWAP/LinReg20. These are unrelated to the Sandbox's nine MES books. MES, Dividend, Swing and the hourly MES rollback task are untouched.

## Collection
The isolated .venv-ops installs pinned requirements-operations.txt; existing .venv and Sandbox dependencies are unchanged.
Robinhood's official endpoint is https://agent.robinhood.com/mcp/trading.
Discovery advertises OAuth scope internal, not a narrower market-data scope. This client is locally restricted to exactly:
get_equity_historicals, get_equity_quotes, get_indexes, get_index_quotes,
get_option_chains, get_option_instruments, get_option_quotes.
It never calls account, position, portfolio, order, watchlist or risk APIs. Provider consent may be broader than this local tool allowlist; do not describe the provider scope as read-only. Do not create or fund a brokerage account for this setup.

Separate OAuth uses the official MCP SDK's discovery, PKCE, state checking, registration and refresh, with the exact resource on refresh and persisted expiry. No ChatGPT connector tokens are extracted or copied. Callback is loopback-only 127.0.0.1:8766. Credentials, registration, stages, receipts and original provider captures are under .ops-private (0700 directory; 0600 files), OUTSIDE the HTTP dashboard's results directory and excluded from Git.

Native regular-session SPY/QQQ five-minute history supplies actual proxy warmup and current benchmark grids. Incremental history keeps original times and validates the latest completed interval, duplicates/gaps/OHLC/volume and both priority symbols. Current SPX/XSP index references preserve provider IDs and venue timestamps; no fixed 10:1 price conversion is assumed.

Resolve actual same-day, PM SPXW and XSP chains. Paginate metadata fully; omit the known-broken upstream tradability argument and filter tradability locally. If chain-ID queries return empty, retry the verified chain symbol and enforce the original chain ID locally. Both opaque and URL cursors are supported, with repeated-cursor and page-limit failure.
Quote at most the nearest 80 listed strikes per right per priority index, plus every held leg. This bounds provider load and is broader than the earlier small candidate batches; it is NOT a claim of exhaustive full-universe quote coverage. Quote requests are batches of at most 20. Record metadata counts, quoted scope and excluded stale/incomplete rows. Missing data/coverage never establishes that no valid trade existed elsewhere.
All shadow inputs receive the same new validated capture; the baseline retains its existing allowed-side routing and held IDs. Other configured research symbols remain visibly uncovered.

## Scheduling and recovery
The supervisor is a single restartable systemd service with independent async entry, management, event and heartbeat lanes. Slow entry collection cannot stall management quote collection. Runtime paper evaluation is serialized, and existing per-ledger locks remain in force.
- Entry collection follows completed five-minute intervals, with an eight-second offset, inside the EXISTING 09:45:45–12:00 ET window. Provider latency is additional. The application calendar and existing paper engines remain authoritative; no late replay of a missed entry.
- Existing daily event collection is prepared independently. Calendar/earnings policy and its existing retry cap are unchanged.
- Collection failures retry up to three times in an interval with 15/30/60-second backoff, then remain visibly failed until the next interval. Data are validated again after waiting for the runtime lock.
- A successful capture leads automatically to the existing scan command and the previously detached VWAP runner. Each book must have a report from that cycle. A genuine trend WAIT is distinguished from missing data.
- Unknown scan timeout terminates its process group and sets operations/control.json entries_paused=true. Reconcile local ledger/events before clearing it; never blindly retry an uncertain entry.
- Held-position collection runs approximately every 30 seconds during the cash session and two-minute close bookkeeping window. Provider latency can lengthen this; no stop-price guarantee. It refreshes all held IDs across all eight books and known opposite contracts for existing Barney defense. Entry Greeks, volume and bar gates do not prevent an otherwise executable held exit. Existing LocalPaperSimulation managers run with allow_entries=False and unchanged BWB risk caps.
- Out of session, no market-data requests are made. Initialize-only OAuth keepalive is permitted every 30 minutes.
- A separate systemd watchdog wakes every minute. Stale worker/watchdog, missing book evaluation, failed collection, unavailable OAuth and stale source evidence are explicit. Entry execution requires a current independent watchdog.
- Entry and management refresh requests have separate files. Retries retain their request ID, original age and attempt count; management success cannot clear a pending entry request.

## Reporting
option_001_operations.json is the operational truth, not an old healthy ledger summary.
It contains phase, worker/entry/management ages, source acquisition, per-book reasons, freshness limit and new_entries_blocked. Independent watchdog transitions append option_001_ops_alerts.jsonl; no external messages are sent.
Dashboard Collection and recovery polls status without caching every 15 seconds, recomputes age in the browser, and uses textContent for dynamic values. Missing/stale status cannot render as current healthy readiness. Summary reporting attaches the same operational health without altering positions or P/L. Native strategy wait/rejection evidence remains separate.

## Activation — operator steps
Source being present, a passing test or an active process is not proof of current collection.
1. Keep Desktop Commander running.
2. On the computer completing browser consent, establish:
   ssh -N -L 8766:127.0.0.1:8766 tradebot@YOUR_DROPLET_HOST
3. From this project, start:
   .venv-ops/bin/python -m option_bot.ops_service --authorize
   Open the emitted AUTHORIZE_URL, review the provider consent, use the existing Robinhood relationship, and await AUTHORIZATION_SAVED_MARKET_DATA_CLIENT_ONLY. Never paste tokens or the callback URL into chat.
4. After the cash session and two-minute bookkeeping window, an administrator reviews and runs:
   sudo bash /home/tradebot/Trade-Option-Bot/deploy/operations/install.sh
   The installer verifies release file hashes, snapshots previous OPTION-001 unit states, disables only legacy OPTION-001 scan/manage/close timers and enables the new supervisor plus independent watchdog. It prints UNIT_ROLLBACK_CHECKPOINT.
   Existing paused ChatGPT options workflows stay paused; no automation schedule is changed.
5. Require systemd enabled/active, current authorization, fresh collector receipts, each book's current evaluation, management heartbeat and watchdog. During a live session verify two distinct completed-bar horizons, first successful retry after injected provider failure, and every held leg's actual quote time. Empty books prove manager invocation, not an observed stop fill.

After hours the status must distinguish MARKET_CLOSED from AUTH_REQUIRED or other failures. Tomorrow's successful trading-window collection is not claimed by today's tests.

## Rollback
An administrator may run:
sudo bash deploy/operations/rollback.sh UNIT_ROLLBACK_CHECKPOINT
This stops only the new OPTION-001 supervisor/watchdog and restores previous OPTION-001 unit enablement. No MES/other bot services, ledgers, quotes, archives or private credentials are deleted.
For source rollback, first stop the new supervisor and check for concurrent edits. Restore only the reviewed modified files from the pre-upgrade archive: .gitignore, scripts/run_option_bot.sh, src/option_bot/refresh_queue.py, src/option_bot/live_scan.py, src/option_bot/dashboard.py. Leave independent historical ledgers and later unrelated source edits intact. The new modules can remain dormant. Do not blanket git reset or restore an old project checkout.

## Validation
Primary deployment baseline: 482 tests before edits.
Run .venv/bin/python -m pytest -q.
The operations failure-injection suite tests stale wrappers/quotes/bars, future/incomplete/duplicate/gapped data, missing product/Greek/benchmark, explicit blocked health, request isolation, provider pagination/fallback, original timestamp preservation, quote batching, actual-provider-shaped normalization/publication, private credential placement, concurrent lane independence and timeout entry pause.
Also check bash -n, node --check and systemd-analyze verify. Compare all configuration and signal/risk/exit modules against the pre-upgrade manifest, and compare all eight live ledgers before/after diagnostics.
No source release includes .env, results, .ops-private, .ops-checkpoints, credentials, broker account data or captured market responses.

Official references:
https://robinhood.com/us/en/support/articles/agentic-trading-overview/
https://robinhood.com/us/en/careers/tech-blog/the-day-we-let-agents-trade/

Verified release checks: 524 tests passed in the deployment and again from the isolated version checkout (42 new operations cases). The pre-upgrade version independently reproduced all 482 baseline tests. Shell, JavaScript and systemd syntax checks passed. All eight live ledger hashes and all configuration, signal, risk and exit module hashes remained unchanged. Activation and next open-session delivery remain pending separate OAuth and administrator installation.
