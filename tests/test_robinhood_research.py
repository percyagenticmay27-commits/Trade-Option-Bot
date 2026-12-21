from datetime import datetime, timezone

from option_bot.providers.base import Availability
from option_bot.providers.robinhood_research import (
    load_robinhood_research_bars,
    normalize_robinhood_research_surface,
)


def test_robinhood_research_quote_supplies_complete_greeks_without_order_authority():
    # Catches research quotes being ignored or accidentally treated as a broker.
    received = datetime(2026, 9, 16, 14, 0, 30, tzinfo=timezone.utc)
    payload = {
        "source": "ROBINHOOD_MCP_RESEARCH",
        "research_only": True,
        "order_submission_enabled": False,
        "contracts": [{
            "symbol": "AAPL260916C00250000",
            "chain_symbol": "AAPL",
            "expiration_date": "2026-09-16",
            "type": "call",
            "strike_price": "250",
            "trade_value_multiplier": "100.0000",
            "settle_on_open": False,
            "quote": {
                "bid_price": "1.20", "ask_price": "1.30",
                "bid_size": 10, "ask_size": 12,
                "delta": "0.45", "gamma": "0.03",
                "theta": "-0.21", "vega": "0.08", "rho": "0.01",
                "implied_volatility": "0.32",
                "volume": 125, "open_interest": 900,
                "updated_at": "2026-09-16T14:00:00Z",
            },
        }],
    }

    surface = normalize_robinhood_research_surface(
        "AAPL", "2026-09-16", payload, received
    )

    assert surface.availability is Availability.AVAILABLE
    assert surface.feed == "robinhood_mcp_research"
    assert surface.evidence["research_only"] == "true"
    assert surface.evidence["order_submission_enabled"] == "false"
    contract = surface.contracts[0]
    assert (contract.delta, contract.gamma, contract.theta, contract.vega) == (
        "0.45", "0.03", "-0.21", "0.08"
    )
    assert contract.iv == "0.32"
    assert contract.volume == 125
    assert contract.open_interest == 900


def test_robinhood_research_rejects_any_order_authority():
    payload = {
        "source": "ROBINHOOD_MCP_RESEARCH",
        "research_only": True,
        "order_submission_enabled": True,
        "contracts": [],
    }
    surface = normalize_robinhood_research_surface(
        "AAPL", "2026-09-16", payload,
        datetime(2026, 9, 16, 14, 0, 30, tzinfo=timezone.utc),
    )
    assert surface.availability is Availability.UNAVAILABLE
    assert surface.reason_codes == ("RESEARCH_ORDER_AUTHORITY_FORBIDDEN",)


def test_loads_robinhood_bars_for_configured_proxy(tmp_path):
    """Catches a Robinhood-only scan falling back to Alpaca for indicator bars."""
    path = tmp_path / "research.json"
    path.write_text(
        """{"source":"ROBINHOOD_MCP_RESEARCH","research_only":true,"order_submission_enabled":false,
        "symbols":{"SPX":{"bars_symbol":"SPY","bars":[
        {"timestamp":"2026-09-24T13:30:00Z","open":"767","high":"769","low":"766","close":"768","volume":1200}
        ]}}}"""
    )

    bars = load_robinhood_research_bars(path, "SPX")

    assert len(bars) == 1
    assert str(bars[0].close) == "768"
    assert bars[0].volume == 1200
    assert bars[0].timestamp.hour == 9
    assert bars[0].timestamp.minute == 30
