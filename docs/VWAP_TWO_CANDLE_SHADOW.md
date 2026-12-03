# VWAP two-candle continuation shadow
Activated December 3, 2026; forward results only. Independent paper SPX/XSP credit-spread book.
No EMA filter, no opening-range break and no retest. Native SPY regular-session five-minute candles.
Session VWAP uses cumulative HLC3 times volume, resets at 09:30 ET; no Heikin-Ashi.
Bullish: VWAP strictly rises on both last two completed intervals. First candle closes above its own VWAP.
Immediately following candle is green, open and close strictly above its final VWAP;
body >=60% of high-low, lower wick <=20%, close in top20%, close strictly above first high including wick.
Bearish is exact mirror (red, upper wick <=20%, close bottom20%, below first low).
No candle-color requirement on first candle and no first-candle crossover prerequisite.
Signal needs three completed RTH bars to measure two VWAP intervals.
Entry next actual real-bar open must remain on VWAP side; first60seconds only.
Dedicated entry_open_evidence.SPY must contain symbol, source ROBINHOOD_MCP_RESEARCH, synthetic false,
bar_start (next bar), observed_at (provider retrieval time), open from actual native forming bar.
Never manufacture an open from a current quote or a completed future candle.
Fresh SPY current reference quote must also be on side after confirmation.
Option execution uses actual bid/ask quotes timestamped after confirmation within first60seconds;
it is not an assertion of a fill at the exact opening tick. No historical option-fill backdating.
Missing evidence means WAIT/DATA_UNAVAILABLE, reported explicitly.
Dedicated results/vwap_two_candle_shadow_research.json and latest report.
Ledger and detailed position observations live only in results/vwap_two_candle_shadow/.
Existing option structure qualification, same0DTE metadata/freshness/event guards, risk limits,
entry window and standard paper position management are reused without modifying baseline sources.
Bullish put credit / bearish call credit. Exits include existing Barney management.
Run from project root: .venv/bin/python -m option_bot.vwap_two_candle_cycle
Use --manage-only outside entry window; manager enforces configured windows regardless.
Collector must independently collect the shadow direction even if baseline WAIT or opposite.
Refresh all held leg quotes for management regardless of entry direction.
Reports are independent and must not be summed with baseline as shared capital.
Existing automation checkpoints may miss a short-lived setup; log missed window, do not backfill.
