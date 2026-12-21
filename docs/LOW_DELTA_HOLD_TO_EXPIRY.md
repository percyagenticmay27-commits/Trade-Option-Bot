# LOW_DELTA_HOLD_TO_EXPIRY_V1 — November 3, 2026 user authorization

For local paper CREDIT structures only, every short leg must have an actual absolute ENTRY delta <= 0.10. Capture signed delta, UUID, and strike from validated Robinhood entry quotes in entry_short_deltas. A condor requires both shorts to qualify. Missing entry evidence and shorts above 0.10 retain standard exits. Current delta does not change the entry classification; debit structures retain standard exits.

Qualifying positions bypass automatic profit targets and routine mandatory/pre-close liquidation, including ordinary close-all-paper launches. Their lifecycle ends at the expiration-date New York session close through the session expiration implementation. Daily stops, thesis/underlying invalidation, half-max-loss stops, freshness safeguards, and explicit risk interventions remain authoritative. A deliberate manual liquidation can use close-all-paper --force-expiry-holds; do not add that override to routine scheduled pre-close launches.

Profit maximization is an intent, not a guarantee: a low entry delta can grow and losses remain possible. No entry filter, probability gate, capital limit, broker authority, or schedule changed.

Tests: 337 passed; four pre-existing calendar/NumPy dependency deprecation warnings. Tests cover 0.08 and 0.10, >0.10 standard exits, both condor shorts, adverse-loss exits, routine close exemption, explicit override, missing evidence, expiration and idempotence. New main lifecycle tests were observed failing before implementation; additional condor/legacy checks were added after implementation. Test fixtures ran only in temporary ledgers. Live ledger was not modified and today's condor remains EXPIRED.

The separately prepared exact session-close timer remains unactivated due the previously reported connector write-path restriction. Automatic expiry runs on each bot cycle; see PAPER_SESSION_EXPIRATION.md for deployment status.
