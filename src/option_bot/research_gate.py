"""Fail-closed gate for scheduled OPTION-001 Robinhood research snapshots."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo
from option_bot.contract_metadata import enrich_contract


REQUIRED_GREEKS = ("delta", "gamma", "theta", "vega", "implied_volatility")


def _timestamp(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _current(stamp: datetime | None, now: datetime, limit: int) -> bool:
    if stamp is None:
        return False
    age = (now.astimezone(timezone.utc) - stamp).total_seconds()
    return -5 <= age <= limit


def validate_research_snapshot(
    path: str | Path,
    *,
    now: datetime,
    max_age_seconds: int = 60,
) -> tuple[bool, str]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False, "RESEARCH_SNAPSHOT_UNAVAILABLE"
    if not isinstance(payload, Mapping):
        return False, "RESEARCH_SNAPSHOT_INVALID"
    if (
        payload.get("source") != "ROBINHOOD_MCP_RESEARCH"
        or payload.get("research_only") is not True
        or payload.get("order_submission_enabled") is not False
    ):
        return False, "RESEARCH_GOVERNANCE_INVALID"
    if not _current(_timestamp(payload.get("generated_at_utc")), now, max_age_seconds):
        return False, "STALE_RESEARCH_SNAPSHOT"

    symbols = payload.get("symbols")
    spx = symbols.get("SPX") if isinstance(symbols, Mapping) else None
    contracts = spx.get("contracts") if isinstance(spx, Mapping) else None
    if not isinstance(contracts, list) or not contracts:
        return False, "SPX_RESEARCH_INCOMPLETE"
    bars = spx.get("bars") if isinstance(spx, Mapping) else None
    if not isinstance(bars, list) or len(bars) < 20:
        return False, "ROBINHOOD_BARS_INCOMPLETE"
    for bar in bars:
        if (
            not isinstance(bar, Mapping)
            or _timestamp(bar.get("timestamp")) is None
            or any(bar.get(field) is None for field in ("open", "high", "low", "close", "volume"))
        ):
            return False, "ROBINHOOD_BARS_INCOMPLETE"

    for symbol, item in symbols.items():
        if not isinstance(item, Mapping) or not isinstance(item.get("contracts"), list):
            return False, "RESEARCH_SYMBOL_INVALID"
        for row in item["contracts"]:
            try:
                verified = enrich_contract(symbol, row)
                if row.get("exercise_style") != verified["exercise_style"]:
                    return False, "CONTRACT_METADATA_REQUIRED"
                if row.get("expiration_date") != now.astimezone(ZoneInfo("America/New_York")).date().isoformat():
                    return False, "WRONG_CONTRACT_EXPIRATION"
                if not row.get("symbol") or not row.get("instrument_id") or row.get("type") not in {"call", "put"} or Decimal(str(row.get("strike_price"))) <= 0:
                    return False, "CONTRACT_METADATA_REQUIRED"
                q = row["quote"]
                if not _current(_timestamp(q.get("updated_at")), now, max_age_seconds):
                    return False, "STALE_RESEARCH_QUOTES"
                fields = ("bid_price","ask_price","bid_size","ask_size","mark_price","delta","gamma","theta","vega","rho","implied_volatility","volume","open_interest")
                if any(q.get(k) is None or not Decimal(str(q[k])).is_finite() for k in fields):
                    return False, "RESEARCH_QUOTE_INCOMPLETE"
                if Decimal(str(q["bid_price"])) < 0 or Decimal(str(q["ask_price"])) < Decimal(str(q["bid_price"])):
                    return False, "RESEARCH_QUOTE_INVALID"
            except (ValueError, TypeError, ArithmeticError, KeyError):
                return False, "CONTRACT_METADATA_UNVERIFIED"

    held_ids: set[str] = set()
    try:
        ledger = json.loads((Path(path).parent / "option_001_paper_ledger.json").read_text(encoding="utf-8"))
        held_ids = {str(leg.get("instrument_id")) for position in ledger.get("open", [])
                    for leg in position.get("legs", []) if leg.get("instrument_id")}
    except (OSError, json.JSONDecodeError, TypeError, AttributeError):
        held_ids = set()
    sides: set[str] = set()
    for contract in contracts:
        if not isinstance(contract, Mapping):
            return False, "SPX_RESEARCH_INCOMPLETE"
        if (
            contract.get("chain_symbol") != "SPXW"
            or contract.get("settle_on_open") is not False
        ):
            return False, "SPX_RESEARCH_INCOMPLETE"
        quote = contract.get("quote")
        if not isinstance(quote, Mapping):
            return False, "SPX_RESEARCH_INCOMPLETE"
        if not _current(_timestamp(quote.get("updated_at")), now, max_age_seconds):
            return False, "STALE_RESEARCH_QUOTES"
        if any(quote.get(field) is None for field in REQUIRED_GREEKS):
            return False, "SPX_RESEARCH_INCOMPLETE"
        option_type = str(contract.get("type") or "").lower()
        instrument_id = str(contract.get("instrument_id") or "")
        if instrument_id not in held_ids and option_type in {"call", "put"}:
            sides.add(option_type)
    plan_path = Path(path).parent / "option_001_collection_plan.json"
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        spx_plan = plan["symbols"]["SPX"]
        expected_sides = set(spx_plan["candidate_option_types"])
        if spx_plan.get("status") != "AVAILABLE" or not expected_sides:
            return False, "SPX_RESEARCH_INCOMPLETE"
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        expected_sides = {"call", "put"}
    if sides != expected_sides:
        return False, "SPX_RESEARCH_INCOMPLETE"
    return True, "CURRENT"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--max-age-seconds", type=int, default=60)
    args = parser.parse_args()
    allowed, reason = validate_research_snapshot(
        args.path,
        now=datetime.now(timezone.utc),
        max_age_seconds=args.max_age_seconds,
    )
    print(reason)
    return 0 if allowed else 66


if __name__ == "__main__":
    raise SystemExit(main())
