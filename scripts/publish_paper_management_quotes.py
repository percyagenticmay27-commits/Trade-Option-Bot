"""Publish actual fresh quotes for every held paper leg, with no order API."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from option_bot.local_paper import _atomic, _fresh


def publish(source, ledger_path, destination):
    now = datetime.now(timezone.utc)
    raw = json.loads(Path(source).read_text())
    ledger = json.loads(Path(ledger_path).read_text())
    quotes = {row["instrument_id"]: row for row in raw["quotes"]}
    symbols = {}
    for position in ledger["open"]:
        product = position["product"]
        for leg in position["legs"]:
            quote = quotes.get(leg["instrument_id"])
            if quote is None or not _fresh(quote.get("updated_at"), now):
                raise ValueError("HELD_LEG_QUOTE_MISSING_OR_STALE")
            symbols.setdefault(position["symbol"], {"contracts": [], "bars": []})["contracts"].append({
                "symbol": leg["contract_symbol"], "instrument_id": leg["instrument_id"],
                "chain_symbol": "SPXW" if position["symbol"] == "SPX" else position["symbol"],
                "expiration_date": leg["expiration"], "type": leg["right"].lower(),
                "strike_price": leg["strike"], "trade_value_multiplier": product["multiplier"],
                "exercise_style": product["exercise_style"].lower(),
                "settle_on_open": False, "quote": quote,
                "metadata_source": "PAPER_ENTRY_VERIFIED_CONTRACT_IDENTITY"})
    document = {"source": "ALPACA_MARKET_DATA" if raw.get("source") == "ALPACA_MARKET_DATA" else "ROBINHOOD_MCP_RESEARCH", "research_only": True,
                "paper_only": True, "order_submission_enabled": False,
                "live_trading_enabled": False, "broker_execution_enabled": False,
                "generated_at_utc": now.isoformat(), "symbols": symbols}
    _atomic(Path(destination), document)
    print("PUBLISHED_HELD_PAPER_LEG_QUOTES", destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("ledger")
    parser.add_argument("destination")
    args = parser.parse_args()
    publish(args.source, args.ledger, args.destination)
