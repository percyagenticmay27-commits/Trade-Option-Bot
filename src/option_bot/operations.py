"""Versioned paper operations: calendar, data gates, per-book health and watchdog."""
from __future__ import annotations
import copy, json, os
from datetime import datetime, timedelta, timezone, time
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo
from option_bot.local_paper import FLAGS, _atomic, _fresh
from option_bot.session_expiration import _calendar
from option_bot.contract_metadata import enrich_contract

VERSION = "1.0.0"
ET = ZoneInfo("America/New_York")
# name: (ledger, entry snapshot, strategy report)
BOOKS = {
 "baseline": ("option_001_paper_ledger.json","robinhood_option_research.json","option_001_summary.json"),
 "early_reversal": ("early_reversal_shadow_paper_ledger.json","early_reversal_shadow_research.json","option_001_early_reversal_shadow_latest.json"),
 "opening_range": ("opening_range_shadow_paper_ledger.json","opening_range_shadow_research.json","option_001_opening_range_shadow_latest.json"),
 "opening_retest": ("opening_range_retest_shadow_paper_ledger.json","opening_range_retest_shadow_research.json","opening_range_retest_shadow_latest.json"),
 "ema250_450": ("ema250_450_shadow_paper_ledger.json","ema250_450_shadow_research.json","ema250_450_shadow_latest.json"),
 "baseline_bwb": ("baseline_bwb_shadow_paper_ledger.json","robinhood_option_research.json","option_001_baseline_bwb_shadow_latest.json"),
 "early_bwb": ("early_reversal_bwb_shadow_paper_ledger.json","early_reversal_shadow_research.json","option_001_early_reversal_bwb_shadow_latest.json"),
 "vwap_linreg20": ("vwap_linreg20_shadow/vwap_linreg20_shadow_paper_ledger.json","vwap_linreg20_shadow_research.json","vwap_linreg20_shadow_latest.json"),
}
FAILURES = {"AUTH_REQUIRED","DATA_UNAVAILABLE","COLLECTION_FAILED","CYCLE_FAILED",
 "RECONCILIATION_REQUIRED","BOOK_NOT_EVALUATED","WATCHDOG_STALE","WORKER_STALE"}

def utc():
    return datetime.now(timezone.utc)

def read(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        return default

def stamp(value):
    d = datetime.fromisoformat(str(value).replace("Z","+00:00"))
    if d.tzinfo is None:
        raise ValueError("TIMEZONE_REQUIRED")
    return d

def phase(now, config):
    local = now.astimezone(ET)
    cal = _calendar(local.year)
    day = local.date().isoformat()
    if not cal.is_session(day):
        return "MARKET_CLOSED"
    opened = cal.session_open(day).to_pydatetime()
    closed = cal.session_close(day).to_pydatetime()
    if not opened <= now <= closed + timedelta(minutes=2):
        return "MARKET_CLOSED"
    start = datetime.combine(local.date(),time.fromisoformat(config["entry_start"]),ET)
    # Preserve the authorized 08:45:45 CT earliest observation.
    start += timedelta(seconds=45)
    end = min(datetime.combine(local.date(),time.fromisoformat(config["entry_end"]),ET),closed)
    return "ENTRY_WINDOW" if start <= now <= end else "MANAGEMENT_ONLY"

def latest_bar_close(now):
    local = now.astimezone(ET)
    return local.replace(minute=local.minute//5*5,second=0,microsecond=0)

def validate_document(doc, now, *, ema=False):
    """Validate original times, both priority products and native completed bars."""
    try:
        if (doc.get("source") != "ROBINHOOD_MCP_RESEARCH"
            or doc.get("research_only") is not True
            or doc.get("order_submission_enabled") is not False
            or any(doc.get(k) is True for k in ("broker_execution_enabled","live_trading_enabled","order_placement_enabled"))):
            return False,"RESEARCH_GOVERNANCE_INVALID"
        if not _fresh(doc.get("generated_at_utc"),now):
            return False,"STALE_RESEARCH_SNAPSHOT"
        for symbol in ("SPX","XSP"):
            item = doc["symbols"][symbol]
            if item.get("bar_source_symbol") != "SPY":
                return False,"NATIVE_SPY_BARS_REQUIRED:"+symbol
            bars = item["bars"]
            if len(bars) < (450 if ema else 53):
                return False,"BAR_WARMUP_INCOMPLETE:"+symbol
            seen = set()
            current = []
            for b in bars:
                ts = stamp(b["timestamp"]).astimezone(ET)
                values = [Decimal(str(b[k])) for k in ("open","high","low","close")]
                if (ts in seen or b.get("interpolated") is True
                    or not all(v.is_finite() and v > 0 for v in values)
                    or int(b["volume"]) <= 0 or values[1] < max(values[0],values[3])
                    or values[2] > min(values[0],values[3])
                    or not time(9,30) <= ts.time().replace(tzinfo=None) < time(16)
                    or ts.second or ts.microsecond or ts.minute%5
                    or ts+timedelta(minutes=5)>now):
                    return False,"INVALID_COMPLETED_BAR:"+symbol
                seen.add(ts)
                if ts.date()==now.astimezone(ET).date(): current.append(ts)
            current.sort()
            expected = latest_bar_close(now)
            if (not current or current[0].time().replace(tzinfo=None)!=time(9,30)
                or current[-1]+timedelta(minutes=5)!=expected
                or any(b-a!=timedelta(minutes=5) for a,b in zip(current,current[1:]))):
                return False,"COMPLETED_BARS_STALE_OR_GAPPED:"+symbol
            rights = set()
            for row in item["contracts"]:
                enrich_contract(symbol,row)
                if row["expiration_date"]!=now.astimezone(ET).date().isoformat():
                    return False,"WRONG_CONTRACT_EXPIRATION:"+symbol
                if not row.get("instrument_id") or not row.get("symbol"):
                    return False,"CONTRACT_IDENTITY_REQUIRED:"+symbol
                q = row["quote"]
                if q.get("instrument_id")!=row["instrument_id"]:
                    return False,"QUOTE_IDENTITY_MISMATCH:"+symbol
                if not _fresh(q.get("updated_at"),now):
                    return False,"STALE_RESEARCH_QUOTES:"+symbol
                fields = ("bid_price","ask_price","bid_size","ask_size","mark_price",
                          "delta","gamma","theta","vega","rho","implied_volatility","volume","open_interest")
                if any(not Decimal(str(q[k])).is_finite() for k in fields):
                    return False,"RESEARCH_QUOTE_INCOMPLETE:"+symbol
                if Decimal(str(q["bid_price"]))<0 or Decimal(str(q["ask_price"]))<Decimal(str(q["bid_price"])):
                    return False,"INVALID_BID_ASK:"+symbol
                rights.add(row["type"])
            if rights != {"call","put"}:
                return False,"BOTH_SHADOW_OPTION_SIDES_REQUIRED:"+symbol
        from option_bot.market_context import alignment_context
        alignment_context(doc["market_context"],now)
    except (KeyError,TypeError,ValueError,ArithmeticError):
        return False,"COLLECTION_EVIDENCE_INVALID"
    return True,"CURRENT"

def publish_capture(root, document, plan, now):
    """Call under the runtime lock. No freshness restamping or bar fabrication."""
    ok, reason = validate_document(document,now)
    if not ok:
        raise ValueError(reason)
    root = Path(root)
    shadow = copy.deepcopy(document)
    baseline = copy.deepcopy(document)
    for symbol in ("SPX","XSP"):
        allowed = set(plan["symbols"][symbol]["candidate_option_types"])
        held_ids={leg["instrument_id"] for ps in held_positions(root).values() for p in ps for leg in p["legs"]}
        # A trend WAIT is routed through the existing shadow-only entry path.
        if allowed:
            baseline["symbols"][symbol]["contracts"] = [
                r for r in baseline["symbols"][symbol]["contracts"] if r["type"] in allowed or r["instrument_id"] in held_ids]
    _atomic(root/"option_001_collection_plan.json",plan)
    _atomic(root/"robinhood_option_research.json",baseline)
    for name in sorted({v[1] for v in BOOKS.values()}-{"robinhood_option_research.json"}):
        _atomic(root/name,shadow)

def write_lane(root, lane, status, reason, *, now=None, **extra):
    now = now or utc()
    d = {**FLAGS,"ops_version":VERSION,"lane":lane,"at":now.isoformat(),
         "status":status,"reason":reason,"broker_submissions":0,**extra}
    _atomic(Path(root)/("option_001_ops_"+lane+".json"),d)
    return d

def lane_health(root, lane, now, *, limit):
    try: d = read(Path(root)/("option_001_ops_"+lane+".json"),{})
    except (OSError,ValueError): return {"status":"DATA_UNAVAILABLE","reason":"INVALID_LANE_REPORT"}
    if not d: return {"status":"DATA_UNAVAILABLE","reason":"NO_"+lane.upper()+"_HEARTBEAT"}
    try: age = (now-stamp(d["at"])).total_seconds()
    except (KeyError,ValueError,TypeError): age = float("inf")
    return {**d,"age_seconds":round(age,2) if age!=float("inf") else None,
            **({"status":"WORKER_STALE","reason":lane.upper()+"_HEARTBEAT_STALE"} if age>limit or age < -5 else {})}

def status_report(root, config, now=None, *, watchdog=False):
    now = now or utc(); root = Path(root)
    p = phase(now,config)
    entry = lane_health(root,"entry",now,limit=420 if p=="ENTRY_WINDOW" else float("inf"))
    management = lane_health(root,"management",now,limit=120 if p!="MARKET_CLOSED" else float("inf"))
    worker = lane_health(root,"worker",now,limit=90)
    pending = read(root/"option_001_refresh_request.json",{}) or {}
    prior=read(root/"option_001_operations.json",{}) or {}
    watchdog_at=now.isoformat() if watchdog else prior.get("watchdog_at")
    try: watchdog_fresh=-5 <= (now-stamp(watchdog_at)).total_seconds() <= 120
    except (ValueError,TypeError):watchdog_fresh=False
    source_fresh=_fresh(entry.get("source_acquired_at"),now)
    blocked = (p!="ENTRY_WINDOW" or entry["status"] not in {"EVALUATED","VALID_MARKET_WAIT"}
               or worker["status"]!="RUNNING" or not watchdog_fresh or not source_fresh)
    bad = entry["status"] in FAILURES or management["status"] in FAILURES
    if p!="MARKET_CLOSED" and (worker["status"]!="RUNNING" or not watchdog_fresh): bad=True
    report = {**FLAGS,"ops_version":VERSION,"at":now.isoformat(),"phase":p,
        "status":"DEGRADED" if bad else "MARKET_CLOSED" if p=="MARKET_CLOSED" else "MONITORING",
        "new_entries_blocked":blocked,"entry":entry,"management":management,"worker":worker,
        "refresh_request_status":pending.get("status"),
        "books":entry.get("books",{b:{"status":"NOT_EVALUATED","reason":entry.get("reason")} for b in BOOKS}),
        "entry_cadence":"EACH_COMPLETED_5MIN_BAR_PLUS_8_SECONDS",
        "management_poll_seconds":30,"quote_age_limit_seconds":60,
        "watchdog_at":watchdog_at,"watchdog_status":"FRESH" if watchdog_fresh else "STALE",
        "notice":"No fresh data means no new entries. Healthy historical results do not prove a current scan."}
    previous = read(root/"option_001_operations.json",{}) or {}
    if watchdog and (report["status"],entry.get("reason"),management.get("reason")) != (
        previous.get("status"),previous.get("entry",{}).get("reason"),previous.get("management",{}).get("reason")):
        with (root/"option_001_ops_alerts.jsonl").open("a") as f:
            f.write(json.dumps({"at":now.isoformat(),"status":report["status"],
                "entry_reason":entry.get("reason"),"management_reason":management.get("reason"),
                "paper_only":True})+"\n")
    _atomic(root/"option_001_operations.json",report)
    return report

def attach_health(summary, root, now=None):
    """Reporting only. Never alters a trade, signal or ledger."""
    path=Path(root)/"option_001_operations.json"
    if not path.exists(): return
    now=now or utc()
    try:
        d=read(path,{})
        age=(now-stamp(d["at"])).total_seconds()
        try:watchdog_age=(now-stamp(d["watchdog_at"])).total_seconds()
        except (KeyError,ValueError,TypeError):watchdog_age=float("inf")
        health = d["status"] if -5 <= age <= 120 and -5 <= watchdog_age <= 120 else "WATCHDOG_STALE"
        summary.update(entry_scan_health=d["entry"]["status"],
            collection_recovery_health=health,entry_scanning_blocked=d["new_entries_blocked"] or health=="WATCHDOG_STALE",
            operations_as_of=d["at"],operations_version=VERSION)
        summary["operational_health"]="DEGRADED" if health in {"DEGRADED","WATCHDOG_STALE"} else health
    except (KeyError,OSError,TypeError,ValueError):
        summary.update(operational_health="DEGRADED",collection_recovery_health="REPORT_UNAVAILABLE",
                       entry_scanning_blocked=True)

def held_positions(root):
    result = {}
    for book,(ledger,_,_) in BOOKS.items():
        d=read(Path(root)/ledger,{"open":[]})
        if d.get("paper_only") is not True and d.get("open"):
            raise ValueError("PAPER_LEDGER_GOVERNANCE_INVALID")
        result[book]=d.get("open",[])
    return result
