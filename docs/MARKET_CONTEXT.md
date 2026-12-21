# Option scan market context

The governed Robinhood-only entry snapshot must include top-level `market_context`.
This is market evidence, collected with current bars and final quotes on each entry cycle.
Successful daily news/earnings evidence remains cached.

## Collector schema

```json
{
  "source": "ROBINHOOD_MCP_RESEARCH",
  "research_only": true,
  "order_submission_enabled": false,
  "historicals": [],
  "equity_quotes": [],
  "index_quotes": []
}
```

- `historicals`: actual `get_equity_historicals.data.results` objects for SPY and QQQ.
  Request today's 09:30 ET onward, interval `5minute`, bounds `regular`.
- `equity_quotes`: actual `get_equity_quotes.data.results` objects for index proxy references:
  SPY for SPX/XSP; DIA for DJX; IWM only when an actual MRUT index reference is available.
- `index_quotes`: actual `get_index_quotes.data.quotes` objects, with IDs resolved through
  `get_indexes`. Never estimate an unavailable index quote.
- Retain actual prices and venue timestamps. The adapter maps regular-session
  `last_trade_price/venue_last_trade_time` and index `value/venue_timestamp`.
- Both index and proxy references must satisfy the existing 60-second freshness limit.
  Reference collection belongs near final option quote collection. Recollect stale values;
  never redate them.
- Management/closing-only launches do not need entry scan context.

The adapter also accepts the canonical `benchmark_bars` / `reference_quotes`
representation used by deterministic tests; production collectors should copy raw
connector objects into the schema above.

## Evaluation

SPY and QQQ must each have a continuous, unique five-minute RTH bar grid starting at
09:30 ET, using completed observed bars. Missing, interpolated, duplicate or stale
benchmark evidence is explicitly unavailable. A flat or bearish observed benchmark
is valid data and is different from missing data. Sector votes are not invented.

Indicators remain in the native bar symbol's units. For an index with proxy bars,
dimensional support, resistance, ATR boundaries and landing zone are projected by:

`actual index reference price / actual proxy reference price`

This is an audited proxy-level estimate, not actual historical index OHLC and not a
hardcoded factor of ten. Native index bars, when explicitly supplied as the bar source,
require no projection. Each scan row records alignment votes and the conversion
ratio, reference prices/timestamps and projected boundaries in `market_context`.

Missing context in older snapshots fails closed with a named reason. Refresh current
market context through the normal collection/recovery workflow without recollecting
successful daily news.

## Candidate and execution boundaries

Condors use the nearest lower put protection and nearest higher call protection, check
both short delta targets and require ordered short strikes. Their POP estimate combines
both short tails; an individual option's displayed probability is not the condor POP.

The existing 75% minimum POP now applies before ranking, as well as at paper execution.
Missing or low-POP candidates cannot hide an eligible alternative. No probability is
invented for debit spreads or butterflies. The existing short-delta estimates remain
approximations, not calibrated probabilities or guarantees.

Actual option instrument IDs identify each normalized leg. This avoids collapsing
multiple SPX contracts into the underlying symbol and preserves exact quote/strike
matching at simulated entry and exit.

Regimes, score thresholds, entry/exit times, risk limits, event policies and paper-only
authority are unchanged. No spread is approved solely because its payoff arithmetic fits.
