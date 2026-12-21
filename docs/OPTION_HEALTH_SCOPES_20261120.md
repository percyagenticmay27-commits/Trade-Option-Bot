# November 20, 2026 — OPTION-001 Operational Health versus Research Coverage

Scope: reporting and the independently isolated Opening Range shadow only. **No change** to OPTION-001 baseline signal, strike selection, entry risk, paper fill or exit management. All accounts remain paper-only.

## Diagnosed

- OPTION-001 `option_001_summary.json` `health=DEGRADED` was truthful as a *whole configured-symbol universe* result: SPX and XSP had available evidence, but 11 additional symbols were `DATA_UNAVAILABLE / RESEARCH_SYMBOL_UNAVAILABLE` in the last scan. The baseline SPX 7215/7220 call-credit spread had legitimately opened and closed with +$65 paper P/L on Nov 20.
- Later `manage-once` executions inherited the prior scan's health field, without distinguishing paper management health from research-universe completeness. The latest paper manager reported `paper_execution_status=AVAILABLE`, zero open positions, and no execution rejections.
- `opening_range_shadow_cycle.run_cycle` reevaluated *new-entry technical freshness* even when `allow_entries=False`, marking an older archived 5-minute SPY bar as `COMPLETED_BARS_STALE` during an otherwise valid management-only run. That is not a reason to imply an entry attempt failed during management.

## Implemented

- Opening Range shadow with `allow_entries=False` or `force_close=True` now records `MANAGEMENT_ONLY / ENTRY_TECHNICALS_NOT_EVALUATED_MANAGEMENT_ONLY`, retaining the honest last-bar timestamp and `entry_bars_fresh_for_new_trade=false`. It still runs its completely separate held-leg paper manager; none of its existing entry gates are weakened. With `allow_entries=True`, the original `COMPLETED_BARS_STALE` fail-closed condition remains mandatory.
- OPTION-001 reports the disjoint health scopes `baseline_index_health` (SPX/XSP), `management_execution_health` (the true paper manager result), `operational_health` (both), and `research_coverage_health`/`research_unavailable_symbols`/`research_unavailable_count` (whole configured research universe). Management refreshes backfill these fields from the actual last leaderboard without regenerating or modifying the historical entry decision.
- **Do not fake a fully green universe**: the legacy `health=DEGRADED` remains until the 11 additional configured research symbols receive verified option data, or their inclusion in the scan universe is explicitly reviewed. The HTML dashboard prominently displays `Operational health: HEALTHY` alongside `Full research coverage: DEGRADED` and missing-symbol count.

## Verified

- Executed the production `manage-once` under `OPTION_BOT_TIMEZONE=America/New_York`: successful (`paper_execution_status=AVAILABLE`), no new paper events; SPX/XSP Opening Range report management-only; main ledger 0 open / 16 completed including the Nov 20 +$65 closed SPX trade; early shadow 0 open / 5 completed. Broker submissions 0.
- Whole-suite regression: `python -m pytest -q` — 395 passed, 4 upstream pandas/exchange_calendars deprecation warnings. Includes tests verifying stale bars remain forbidden for an entry, management never reports false stale entry failure, and health scopes do not mask optional research shortfalls.

Next dependency: collect authentic fresh option surfaces for the 11 outstanding symbols if the user requires whole-universe health to be green. Do not override trading policy or silently narrow the governed configuration to improve a health indicator.
