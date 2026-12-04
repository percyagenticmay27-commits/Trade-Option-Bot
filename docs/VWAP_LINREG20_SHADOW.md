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
