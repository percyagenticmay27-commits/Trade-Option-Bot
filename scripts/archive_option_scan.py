#!/usr/bin/env python3
"""Preserve a completed paper scan and quote-derived SPX spread illustrations."""
import argparse
import csv
import json
import os
import shutil
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FILES = ("robinhood_option_research", "option_001_summary", "option_001_leaderboard", "option_001_positions", "option_001_scan_events")
TARGETS = tuple(Decimal(x) for x in ("0.08", "0.10", "0.12", "0.15", "0.18", "0.20", "0.25"))
TOLERANCE = Decimal("0.02")
COLUMNS = ("trade_date", "slot", "snapshot_utc", "status", "structure", "target_abs_delta",
           "short_put", "long_put", "short_call", "long_call", "short_put_delta", "short_call_delta",
           "net_credit", "max_profit_usd", "max_loss_usd", "profit_to_max_loss_pct", "reason")


def dec(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError):
        return None


def quote(contract, key):
    return dec(contract.get("quote", {}).get(key))


def nearest(options, target):
    return min(options, key=lambda c: abs(abs(quote(c, "delta")) - target), default=None)


def wing(options, strike, lower):
    eligible = [c for c in options if (dec(c["strike_price"]) < strike if lower else dec(c["strike_price"]) > strike)]
    return (max(eligible, key=lambda c: dec(c["strike_price"])) if lower else
            min(eligible, key=lambda c: dec(c["strike_price"]))) if eligible else None


def fields(contract):
    return str(contract["strike_price"]) if contract else ""


def rows(snapshot, trade_date, slot):
    contracts = snapshot.get("symbols", {}).get("SPX", {}).get("contracts", [])
    captured = datetime.fromisoformat(snapshot["generated_at_utc"].replace("Z", "+00:00"))
    contracts = [c for c in contracts if c.get("chain_symbol") == "SPXW"
                 and c.get("settle_on_open") is False and c.get("expiration_date") == trade_date
                 and all(quote(c, k) is not None for k in ("delta", "bid_price", "ask_price"))
                 and c.get("quote", {}).get("updated_at")
                 and 0 <= (captured - datetime.fromisoformat(c["quote"]["updated_at"].replace("Z", "+00:00"))).total_seconds() <= 60]
    puts = [c for c in contracts if c.get("type") == "put"]
    calls = [c for c in contracts if c.get("type") == "call"]
    base = {"trade_date": trade_date, "slot": slot, "snapshot_utc": snapshot["generated_at_utc"]}
    output = []
    for target in TARGETS:
        for structure in ("PUT_CREDIT_SPREAD", "CALL_CREDIT_SPREAD", "IRON_CONDOR"):
            if target == Decimal("0.25") and structure == "IRON_CONDOR":
                continue
            p = nearest([item for item in puts if structure == "IRON_CONDOR" or abs(quote(item, "delta")) <= Decimal("0.25")], target) if structure != "CALL_CREDIT_SPREAD" else None
            c = nearest([item for item in calls if structure == "IRON_CONDOR" or abs(quote(item, "delta")) <= Decimal("0.25")], target) if structure != "PUT_CREDIT_SPREAD" else None
            lp = wing(puts, dec(p["strike_price"]), True) if p else None
            lc = wing(calls, dec(c["strike_price"]), False) if c else None
            row = dict.fromkeys(COLUMNS, "")
            row.update(base, structure=structure, target_abs_delta=str(target),
                       short_put=fields(p), long_put=fields(lp), short_call=fields(c), long_call=fields(lc),
                       short_put_delta=str(quote(p, "delta")) if p else "",
                       short_call_delta=str(quote(c, "delta")) if c else "")
            missing = []
            for short, long, side in ((p, lp, "put"), (c, lc, "call")):
                if side == "put" and structure == "CALL_CREDIT_SPREAD" or side == "call" and structure == "PUT_CREDIT_SPREAD":
                    continue
                if not short or abs(abs(quote(short, "delta")) - target) > TOLERANCE or (structure != "IRON_CONDOR" and abs(quote(short, "delta")) > Decimal("0.25")):
                    missing.append("NO_" + side.upper() + "_NEAR_DELTA")
                elif not long:
                    missing.append("NO_" + side.upper() + "_PROTECTIVE_WING")
            if structure == "IRON_CONDOR" and p and c and dec(p["strike_price"]) >= dec(c["strike_price"]):
                missing.append("OVERLAPPING_SHORT_STRIKES")
            if missing:
                row.update(status="NO_SETUP", reason=";".join(missing))
            else:
                legs = [(p, lp)] if structure == "PUT_CREDIT_SPREAD" else (
                    [(c, lc)] if structure == "CALL_CREDIT_SPREAD" else [(p, lp), (c, lc)])
                credit = sum((quote(short, "bid_price") - quote(long, "ask_price") for short, long in legs), Decimal(0))
                widths = [abs(dec(short["strike_price"]) - dec(long["strike_price"])) for short, long in legs]
                multiplier = dec((p or c).get("trade_value_multiplier"))
                # For disjoint put/call wings, only one side can incur its full loss at expiry.
                risk = (max(widths) - credit) * multiplier
                if credit <= 0 or risk <= 0:
                    row.update(status="NO_SETUP", reason="NON_POSITIVE_CREDIT_OR_RISK")
                else:
                    row.update(status="INDICATIVE_QUOTE", net_credit=str(credit),
                               max_profit_usd=str(credit * multiplier), max_loss_usd=str(risk),
                               profit_to_max_loss_pct=str((credit * multiplier / risk * 100).quantize(Decimal(".01"))),
                               reason=("BELOW_20_PERCENT_CREDIT_ENTRY_FLOOR; " if structure in {"PUT_CREDIT_SPREAD", "CALL_CREDIT_SPREAD", "IRON_CONDOR"} and credit * multiplier / risk < Decimal("0.20") else "") + "BID_SHORT_ASK_LONG; NOT_A_BOT_APPROVAL_OR_FILL")
            output.append(row)
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--slot", required=True, choices=("0844", "0859", "0914", "0929", "0845", "0900", "0915", "0930"))
    args = parser.parse_args()
    data = {name: json.loads((RESULTS / (name + ".json")).read_text()) for name in FILES}
    snap = data[FILES[0]]
    # Trade date comes from the scan result; it must agree with the research expiration.
    trade_date = data["option_001_summary"]["trade_date"]
    if any(data[name].get("trade_date") != trade_date for name in FILES[1:]):
        raise SystemExit("Reports have mismatched trade dates")
    if snap.get("source") != "ROBINHOOD_MCP_RESEARCH" or snap.get("research_only") is not True or snap.get("order_submission_enabled") is not False:
        raise SystemExit("Research-only provenance failed")
    timestamp = datetime.fromisoformat(snap["generated_at_utc"].replace("Z", "+00:00"))
    if timestamp.date().isoformat() != trade_date:
        raise SystemExit("Snapshot and report trade dates differ")
    if any((RESULTS / (name + ".json")).stat().st_mtime < timestamp.timestamp() for name in FILES[1:]):
        raise SystemExit("A report predates the research snapshot")
    dest = RESULTS / "scan_archive" / trade_date / args.slot
    dest.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        source = RESULTS / (name + ".json")
        temporary = dest / (name + ".json.tmp")
        shutil.copyfile(source, temporary)
        os.replace(temporary, dest / (name + ".json"))
    output = rows(snap, trade_date, args.slot)
    temporary = dest / "spx_delta_spreads.csv.tmp"
    with temporary.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(output)
    os.replace(temporary, dest / "spx_delta_spreads.csv")
    print(f"ARCHIVED {dest} indicative={sum(r['status'] == 'INDICATIVE_QUOTE' for r in output)} no_setup={sum(r['status'] == 'NO_SETUP' for r in output)}")


if __name__ == "__main__":
    main()
