from __future__ import annotations

import json
from datetime import datetime, timezone

from option_bot.research_gate import validate_research_snapshot


NOW = datetime(2026, 9, 23, 14, 30, 0, tzinfo=timezone.utc)


def _snapshot(generated_at: str) -> dict:
    def contract(option_type: str) -> dict:
        return {
            "symbol": "test-" + option_type,
            "instrument_id": "test-" + option_type,
            "strike_price": "7700",
            "trade_value_multiplier": "100",
            "exercise_style": "european",
            "expiration_date": "2026-09-23",
            "type": option_type,
            "chain_symbol": "SPXW",
            "settle_on_open": False,
            "quote": {
                "updated_at": "2026-09-23T14:29:45Z",
                "bid_price": "1.0", "ask_price": "1.1", "mark_price": "1.05",
                "bid_size": 10, "ask_size": 10, "rho": "0.01", "volume": 10, "open_interest": 10,
                "delta": "0.5",
                "gamma": "0.1",
                "theta": "-1.0",
                "vega": "0.2",
                "implied_volatility": "0.15",
            },
        }

    return {
        "source": "ROBINHOOD_MCP_RESEARCH",
        "research_only": True,
        "order_submission_enabled": False,
        "generated_at_utc": generated_at,
        "symbols": {"SPX": {
            "contracts": [contract("call"), contract("put")],
            "bars": [{
                "timestamp": "2026-09-23T14:29:45Z",
                "open": "7680", "high": "7682", "low": "7678",
                "close": "7681", "volume": 1000,
            } for _ in range(20)],
        }},
    }


def test_fresh_complete_spxw_snapshot_allows_scan(tmp_path) -> None:
    """Catches every scheduled scan being rejected even after a valid refresh."""
    path = tmp_path / "research.json"
    path.write_text(json.dumps(_snapshot("2026-09-23T14:29:50Z")))

    assert validate_research_snapshot(path, now=NOW) == (True, "CURRENT")


def test_stale_snapshot_blocks_scan(tmp_path) -> None:
    """Catches the systemd timer consuming yesterday's or late research."""
    path = tmp_path / "research.json"
    path.write_text(json.dumps(_snapshot("2026-09-23T14:28:00Z")))

    allowed, reason = validate_research_snapshot(path, now=NOW)

    assert allowed is False
    assert reason == "STALE_RESEARCH_SNAPSHOT"


def test_missing_robinhood_bars_blocks_scan(tmp_path) -> None:
    """Catches a Robinhood-only scan reaching indicators without Robinhood OHLCV."""
    payload = _snapshot("2026-09-23T14:29:50Z")
    payload["symbols"]["SPX"]["bars"] = []
    path = tmp_path / "research.json"
    path.write_text(json.dumps(payload))

    assert validate_research_snapshot(path, now=NOW) == (
        False, "ROBINHOOD_BARS_INCOMPLETE"
    )


def test_missing_spx_greeks_blocks_scan(tmp_path) -> None:
    """Catches an apparently fresh file containing an unusable SPX surface."""
    payload = _snapshot("2026-09-23T14:29:50Z")
    payload["symbols"]["SPX"]["contracts"][0]["quote"]["delta"] = None
    path = tmp_path / "research.json"
    path.write_text(json.dumps(payload))

    allowed, reason = validate_research_snapshot(path, now=NOW)

    assert allowed is False
    assert reason == "RESEARCH_QUOTE_INCOMPLETE"
