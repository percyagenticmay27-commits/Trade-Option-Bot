"""Normalize externally collected Robinhood option research evidence.

This adapter has no Robinhood credentials and no order methods. It accepts only
research snapshots supplied across an external read-only connector boundary.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from option_bot.indicators import Bar
from option_bot.contract_metadata import enrich_contract
from option_bot.providers.base import Availability, OptionSurface
from option_bot.providers.normalization import (
    normalize_option_surface,
    unavailable_surface,
)


def normalize_robinhood_research_surface(
    symbol: str,
    expiration: str,
    payload: Mapping[str, Any],
    received_time: datetime,
) -> OptionSurface:
    if payload.get("source") != "ROBINHOOD_MCP_RESEARCH":
        return unavailable_surface(symbol, expiration, "RESEARCH_SOURCE_UNVERIFIED")
    if payload.get("research_only") is not True:
        return unavailable_surface(symbol, expiration, "RESEARCH_ONLY_REQUIRED")
    if payload.get("order_submission_enabled") is not False:
        return unavailable_surface(
            symbol, expiration, "RESEARCH_ORDER_AUTHORITY_FORBIDDEN"
        )

    converted: list[dict[str, Any]] = []
    for row in payload.get("contracts", ()):
        if not isinstance(row, Mapping):
            continue
        try:
            row = enrich_contract(symbol, row)
        except (ValueError, TypeError, ArithmeticError):
            continue
        quote = row.get("quote")
        if not isinstance(quote, Mapping):
            continue
        converted.append({
            "symbol": row.get("instrument_id") or row.get("symbol"),
            "expiration_date": row.get("expiration_date"),
            "type": row.get("type"),
            "strike_price": row.get("strike_price"),
            "size": row.get("trade_value_multiplier", 100),
            "style": row["exercise_style"],
            "latest_quote": {
                "bid_price": quote.get("bid_price"),
                "ask_price": quote.get("ask_price"),
                "bid_size": quote.get("bid_size", 0),
                "ask_size": quote.get("ask_size", 0),
                "timestamp": quote.get("updated_at"),
            },
            "greeks": {
                "delta": quote.get("delta"),
                "gamma": quote.get("gamma"),
                "theta": quote.get("theta"),
                "vega": quote.get("vega"),
            },
            "implied_volatility": quote.get("implied_volatility"),
            "volume": quote.get("volume"),
            "open_interest": quote.get("open_interest"),
        })

    normalized = normalize_option_surface(
        symbol,
        expiration,
        {"contracts": converted, "feed": "robinhood_mcp_research"},
        received_time,
    )
    if normalized.availability is not Availability.AVAILABLE:
        return normalized
    evidence = dict(normalized.evidence or {})
    evidence.update({
        "source": "ROBINHOOD_MCP_RESEARCH",
        "research_only": "true",
        "order_submission_enabled": "false",
    })
    return OptionSurface(
        symbol=normalized.symbol,
        expiration=normalized.expiration,
        contracts=normalized.contracts,
        feed="robinhood_mcp_research",
        availability=normalized.availability,
        reason_codes=normalized.reason_codes,
        evidence=evidence,
    )


def load_robinhood_research_bars(
    path: str | Path,
    symbol: str,
) -> tuple[Bar, ...]:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ()
    symbols = document.get("symbols") if isinstance(document, Mapping) else None
    payload = symbols.get(symbol) if isinstance(symbols, Mapping) else None
    rows = payload.get("bars") if isinstance(payload, Mapping) else None
    if not isinstance(rows, list):
        return ()
    bars: list[Bar] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        try:
            timestamp = datetime.fromisoformat(str(row.get("timestamp")).replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                continue
            bars.append(Bar(
                timestamp.astimezone(ZoneInfo("America/New_York")),
                Decimal(str(row.get("open"))),
                Decimal(str(row.get("high"))),
                Decimal(str(row.get("low"))),
                Decimal(str(row.get("close"))),
                int(row.get("volume")),
            ))
        except (TypeError, ValueError):
            continue
    return tuple(sorted(bars, key=lambda bar: bar.timestamp))


def load_robinhood_research_surface(
    path: str | Path,
    symbol: str,
    expiration: str,
    received_time: datetime,
) -> OptionSurface:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return unavailable_surface(symbol, expiration, "RESEARCH_SNAPSHOT_UNAVAILABLE")
    if not isinstance(document, Mapping):
        return unavailable_surface(symbol, expiration, "RESEARCH_SNAPSHOT_MALFORMED")
    symbols = document.get("symbols")
    symbol_payload = symbols.get(symbol) if isinstance(symbols, Mapping) else None
    if not isinstance(symbol_payload, Mapping):
        return unavailable_surface(symbol, expiration, "RESEARCH_SYMBOL_UNAVAILABLE")
    payload = dict(symbol_payload)
    for field in ("source", "research_only", "order_submission_enabled"):
        payload[field] = document.get(field)
    contracts = payload.get("contracts")
    if isinstance(contracts, list):
        payload["contracts"] = [
            row for row in contracts
            if isinstance(row, Mapping)
            and str(row.get("expiration_date") or "") == expiration
        ]
    surface = normalize_robinhood_research_surface(symbol, expiration, payload, received_time)
    from option_bot.market_context import INDEX_MARKET_PROXIES, normalize_market_context
    try:
        context = normalize_market_context(document.get("market_context") or {})
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        context = {"normalization_error": str(exc)}
    return replace(surface, evidence={**(surface.evidence or {}),
        "market_context_required": "true",
        "bar_source_symbol": str(symbol_payload.get("bar_source_symbol") or INDEX_MARKET_PROXIES.get(symbol, symbol)),
        "market_context_json": json.dumps(context)})
