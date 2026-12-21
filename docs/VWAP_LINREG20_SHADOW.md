# December 7 entry confirmation update (V3)
Active rule: VWAP_PRICE_OR_LINREG20_SESSION_CROSS_SHADOW_V3_20261207.
A confirmed, still-held completed-candle PRICE or LINREG20 session VWAP cross
is sufficient entry confirmation. Do not require entry_open_evidence, a native
forming candle, or the next candle's opening price. NATIVE_FORMING_BAR_NOT_RETURNED
is informational and cannot block this shadow. No separate current-price/VWAP
side recheck is applied when LINREG20 supplies the confirmed direction.
Fresh reference quotes remain required for SPY/index projection. Fresh executable
option quotes, metadata, events, spread economics, risk limits, entry windows,
and standard management remain in force. Simulated option entries use current
option quotes; never invent an underlying open or backdate a paper fill.
The current completed decision candle must be at most 60 seconds old. Each
option leg quote must be strictly after that candle closed and at most 60
seconds old. Report original_cross_at, held_cross_sources and
decision_bar_close_at separately from the entry or execution blockers.
Existing independent ledger and historical records are preserved. Baseline unchanged.

## Prior V2 specification (native-open clauses superseded above)
# December7 session-cross update
Active rule: VWAP_PRICE_OR_LINREG20_SESSION_CROSS_SHADOW_V2_20261207.
This replaces the fresh-cross-on-latest-candle rule described in the archived V1 notes below.
Search all completed native SPY5m candles from08:30CT/09:30ET to the current decision.
Either REAL CLOSE price crossing VWAP OR LINREG20 fitted endpoint crossing VWAP qualifies.
Both sources use each candle's then-available current-session VWAP. No intrabar/wick crossover guesses.
At least2completed current-session bars; first-session VWAP reset alone is not a cross.
Most recent cross across either series determines direction. If opposite crosses occur on the
same candle, WAIT. The crossing series must STILL be strictly on that side at the current cycle.
Touching VWAP does not qualify and earlier opposite signals do not revive.
No EMA250/450, EMA50, VWAP slope, candle shape or opening-range gate is added.
Retain actual original_cross_at, source, values and current decision_bar_close_at separately.
Entry/quote freshness relates to the CURRENT decision candle/next real open, not old cross time.
Fresh current bars <=60seconds after their close remain required. Existing scheduled checkpoints
can now recognize a still-valid earlier session cross; no historical fills are inserted.
Current underlying/open and all option legs must still meet existing quote/entry/risk gates.
Session eligibility resets every NY trading day. Preserve old observations and P/L.
Existing runner, separate ledger, risk limits, management and schedules unchanged.

## Archived initial V1 specification (superseded entry trigger)
# Option shadow: 20-period Linear Regression / VWAP cross
Rule: VWAP_LINREG20_CROSS_SHADOW_V1_20261204. Replaces prior two-candle entry confirmation.
Five-minute REAL SPY close-price least-squares regression line, length20, offset0.
Return fitted endpoint at x19 of each rolling20close window. Compare current vs previous endpoint.
Regression carries authentic NY RTH bars from prior sessions; requires21completedbars for two endpoints.
VWAP is current NY RTH cumulative HLC3*volume /volume, resets09:30ET.
Require at least two completed current-session bars; do not interpret overnight reset as a cross.
Bullish: prior regression<=prior VWAP and current regression>current VWAP.
Bearish: prior regression>=prior VWAP and current regression<current VWAP.
Equality/touch alone not confirmation; being on same side without a fresh cross not a signal.
Remove ALL two-candle color/body/wick/first-high-low and VWAP slope requirements.
No EMA250/450, EMA50 direction, opening-range break, or Heikin-Ashi entry filter.
Existing shadow structure selection, credit economics, risk limits, entry windows,
event/metadata/quote safeguards, nextrealbaropen/currentprice recheck, and standard management retained.
Bullish put-credit / bearish call-credit; one separate local simulated book.
Fresh optionquotes after confirmation; never claim fills at historic bar open from future optionquotes.
No entry more than60seconds after completed signal bar; no historical fill backdating.
Dedicated research results/vwap_linreg20_shadow_research.json; runner:
 .venv/bin/python -m option_bot.vwap_linreg20_cycle
Add --manage-only for existing-position management.
Reports results/vwap_linreg20_shadow_latest.json and observations.jsonl.
Ledger results/vwap_linreg20_shadow/vwap_linreg20_shadow_paper_ledger.json.
The two-candle version stops new entries; its old record remains preserved, manage-only if positions exist.
Original OPTION-001 unchanged. No historical trades backfilled on activation.
Run at existing checkpoints. They are not a continuous every-five-minute quote service;
crosses between checkpoints may be missed. Missing source data must be reported explicitly.
