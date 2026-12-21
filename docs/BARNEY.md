# Barney — paper spread guardian

Configured, not running. The host has no supported direct connection to the authorized Robinhood MCP transport. ChatGPT hourly scheduling cannot supply the required30–60second observation interval. Do not claim protection is continuous.

Activation requires a supported server-accessible read-only quote transport. Worker must read only held UUIDs, validate actual bid/ask/sizes/timestamps, atomically publish with publish_paper_management_quotes.py, invoke manage-once immediately, and use a shared execution lock. Retry collection failures with actual new quotes; record gaps/DEGRADED, never fabricate exits. Idle when no positions. Existing hourly management remains unchanged.

Barney cannot open trades, submit broker orders, remove protective wings, or change exit thresholds. VWAP/SMA reversal comparisons remain shadow research pending validation. Existing50% capture/half-maximum-loss/time exits remain authoritative.

Access check October27: authorized project and user configuration inspection found no configured Robinhood MCP transport. ChatGPT exposes read-only quote tools but no endpoint/auth export or connection-metadata method. Plugin discovery returned no matching public catalog listing. External server access remains UNVERIFIED, not proven unsupported. Need provider MCP server URL and supported server-to-server authentication documentation; never copy ChatGPT session tokens.

## Controlled Barney Strategy Matrix (November 18, 2026)

See [BARNEY_STRATEGY_MATRIX.md](BARNEY_STRATEGY_MATRIX.md) for the cross-repository decision matrix, separated EMA50 and close-vs-defend trials, directional BWB/debit candidates, risk/exit rules, and promotion governance. The new comparison records are **research only**; existing mandatory stop and position management remain authoritative. The prior instructions above describe the original read-only held-quote worker and should not be interpreted as order authority for the new candidates.
