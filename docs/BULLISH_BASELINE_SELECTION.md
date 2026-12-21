# December 9: bullish baseline alternatives

User authorizes BOTH bullish PUT_CREDIT_SPREAD and CALL_DEBIT_SPREAD in the
OPTION-001 baseline. Bearish remains CALL_CREDIT_SPREAD; neutral rules unchanged.
The existing DIRECTION_FIRST_CREDIT_PLUS_CALL_DEBIT_V2 planner already supports
both bullish sides. Collect actual puts for credit and high-delta calls for debit;
absence of one structure never blocks evaluating a complete eligible alternative.
Never emit BASELINE_GATE_REQUIRES_CALL_DEBIT_BUT_USER_AUTHORIZES_PUT_CREDIT_ONLY.
That collection restriction is superseded. A bullish call debit is not a bearish
call credit. Do not generate new call credit entries from a bullish signal.

Within each symbol, after existing eligibility gates, compare expiration maximum
profit from natural executable prices, highest first. A put credit's maximum
profit is its received credit; a call debit's is strike width minus paid debit,
multiplied by contract multiplier. These are hypothetical maximum payoffs before
fees/slippage, not expected profits or guaranteed realized returns. All existing
loss/daily/exposure limits, windows, freshness, events, settlement metadata and
structure-specific delta/probability and return requirements remain mandatory.
At equal quoted maximum profit prefer tighter sum of leg bid/ask widths, then
larger minimum executable leg size, then lower maximum defined loss. Liquidity is
only an execution proxy, not a guaranteed spread-order fill. Record compared
candidates, max profits/losses, return ratios, widths, sizes, and chosen identity
in decision_details.bullish_candidate_comparison. Preserve cross-symbol portfolio
selection and SPX/XSP priority. No forced trade if neither structure qualifies.

This opt-in selection applies to baseline evaluate_live_scan when bullish call
debits are enabled. Existing independent shadows retain their own current rules
and ranking; historical trades and P/L are not rewritten. Existing held positions
continue normal management. Paper-only; no broker orders or retrospective fills.
