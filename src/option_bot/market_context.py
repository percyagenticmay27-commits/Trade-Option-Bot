"""Observed benchmark alignment and audited conversion of proxy technical levels.

Proxy bars stay in their native units for indicators. Only dimensional option
strike boundaries are projected using actual contemporaneous reference prices.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from option_bot.indicators import Bar, session_vwap
from option_bot.providers.normalization import MAX_QUOTE_AGE_SECONDS

ET = ZoneInfo("America/New_York")
INDEX_MARKET_PROXIES = {"SPX": "SPY", "XSP": "SPY", "MRUT": "IWM", "DJX": "DIA"}


def _stamp(value):
    stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return stamp.astimezone(ET)


def _number(value):
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("nonfinite market value")
    return number


def alignment_context(raw: Mapping[str, Any], as_of: datetime):
    if not isinstance(raw, Mapping) or raw.get("normalization_error"):
        raise ValueError("MARKET_CONTEXT_UNVERIFIED")
    if raw and (raw.get("source") != "ROBINHOOD_MCP_RESEARCH"
                or raw.get("research_only") is not True
                or raw.get("order_submission_enabled") is not False):
        raise ValueError("MARKET_CONTEXT_UNVERIFIED")
    flags, audit = {}, {}
    observed = as_of.astimezone(ET)
    for symbol in ("SPY", "QQQ"):
        try:
            bars = []
            for row in raw.get("benchmark_bars", {}).get(symbol, ()):
                stamp = _stamp(row["timestamp"])
                if (stamp.date() != observed.date() or not time(9,30) <= stamp.time().replace(tzinfo=None) < time(16)
                    or stamp + timedelta(minutes=5) > observed):
                    continue
                if row.get("interpolated"):
                    raise ValueError("synthetic bar")
                values = [_number(row[key]) for key in ("open","high","low","close")]
                volume = int(row["volume"])
                if volume <= 0 or min(values) <= 0 or values[1] < max(values[0],values[3]) or values[2] > min(values[0],values[3]):
                    raise ValueError("invalid benchmark bar")
                bars.append(Bar(stamp,*values,volume))
            bars.sort(key=lambda bar:bar.timestamp)
            if any(current.timestamp - previous.timestamp != timedelta(minutes=5)
                   for previous,current in zip(bars,bars[1:])):
                raise ValueError("incomplete or duplicate benchmark grid")
            if (not bars or bars[0].timestamp.time().replace(tzinfo=None) != time(9,30)
                or observed - (bars[-1].timestamp + timedelta(minutes=5)) > timedelta(minutes=5)):
                raise ValueError("missing current RTH bars")
            vwap = session_vwap(bars)[-1]
            above, below = bars[-1].close > vwap, bars[-1].close < vwap
            flags[symbol.lower()+"_above_vwap"] = above
            flags[symbol.lower()+"_below_vwap"] = below
            audit[symbol] = {"status":"AVAILABLE","price":str(bars[-1].close),"vwap":str(vwap),
                             "bar_time_et":bars[-1].timestamp.isoformat(),"above_vwap":above,"below_vwap":below}
        except (KeyError,TypeError,ValueError,ArithmeticError,AttributeError) as exc:
            raise ValueError("MARKET_ALIGNMENT_UNAVAILABLE:"+symbol) from exc
    return flags, {"status":"AVAILABLE","benchmarks":audit,
                   "bullish_votes":sum(bool(flags[s.lower()+"_above_vwap"]) for s in ("SPY","QQQ")),
                   "bearish_votes":sum(bool(flags[s.lower()+"_below_vwap"]) for s in ("SPY","QQQ"))}


def project_structure_config(config, symbol: str, source_symbol: str,
                             raw: Mapping[str, Any], as_of: datetime):
    if source_symbol == symbol:
        return config, {"method":"NATIVE_UNITS","source_symbol":symbol,"target_symbol":symbol,
                        "ratio":"1","support":str(config.support),"resistance":str(config.resistance),
                        "landing_zone":str(config.landing_zone)}
    if INDEX_MARKET_PROXIES.get(symbol) != source_symbol:
        raise ValueError("INDEX_PROXY_MISMATCH:"+symbol)
    prices, stamps = {}, {}
    for name in (source_symbol,symbol):
        try:
            row = raw["reference_quotes"][name]
            stamp = _stamp(row["timestamp"])
            price = _number(row["price"])
            age = (as_of - stamp).total_seconds()
            if row["symbol"] != name or price <= 0 or not -5 <= age <= MAX_QUOTE_AGE_SECONDS:
                raise ValueError("invalid reference")
            prices[name], stamps[name] = price, stamp.isoformat()
        except (KeyError,TypeError,ValueError,ArithmeticError) as exc:
            raise ValueError("INDEX_REFERENCE_UNAVAILABLE:"+name) from exc
    ratio = prices[symbol] / prices[source_symbol]
    projected = replace(config,support=config.support*ratio,resistance=config.resistance*ratio,
                        expected_lower=config.expected_lower*ratio,expected_upper=config.expected_upper*ratio,
                        landing_zone=config.landing_zone*ratio if config.landing_zone is not None else None,
                        condor_lower=config.condor_lower*ratio if config.condor_lower is not None else None,
                        condor_upper=config.condor_upper*ratio if config.condor_upper is not None else None)
    return projected, {"method":"CONTEMPORANEOUS_SPOT_RATIO","source_symbol":source_symbol,
        "target_symbol":symbol,"ratio":str(ratio),"reference_prices":{k:str(v) for k,v in prices.items()},
        "reference_timestamps_et":stamps,"support":str(projected.support),
        "resistance":str(projected.resistance),"expected_lower":str(projected.expected_lower),
        "expected_upper":str(projected.expected_upper),"landing_zone":str(projected.landing_zone),
        "source_support":str(config.support),"source_resistance":str(config.resistance)}


def normalize_market_context(raw: Mapping[str, Any]):
    """Map actual connector response fields without estimating a market value."""
    if not isinstance(raw, Mapping):
        raise ValueError("MARKET_CONTEXT_INVALID")
    if "benchmark_bars" in raw or "historicals" not in raw:
        return raw
    result = {key:raw.get(key) for key in ("source","research_only","order_submission_enabled")}
    benchmarks, references = {}, {}
    for item in raw.get("historicals", ()):
        if item.get("symbol") not in {"SPY","QQQ"}:
            continue
        if item.get("interval") != "5minute" or item.get("bounds") != "regular":
            raise ValueError("BENCHMARK_REQUIRES_RTH_5MINUTE")
        benchmarks[item["symbol"]] = [
            {"timestamp":row["begins_at"],"open":row["open_price"],"high":row["high_price"],
             "low":row["low_price"],"close":row["close_price"],"volume":row["volume"],
             "interpolated":row.get("interpolated",False)}
            for row in item.get("bars", ()) if row and row.get("session")=="reg"]
    for item in raw.get("equity_quotes", ()):
        quote = item.get("quote") if item else None
        if quote and quote.get("has_traded") is True and quote.get("state")=="active":
            name=quote["symbol"]
            references[name]={"symbol":name,"price":quote["last_trade_price"],
                              "timestamp":quote["venue_last_trade_time"],"raw":quote}
    for quote in raw.get("index_quotes", ()):
        if quote and quote.get("state") in ("","active"):
            name=quote["symbol"]
            references[name]={"symbol":name,"price":quote["value"],
                              "timestamp":quote["venue_timestamp"],"raw":quote}
    return {**result,"benchmark_bars":benchmarks,"reference_quotes":references}
