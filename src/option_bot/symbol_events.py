"""Headline context is informational; only exact-symbol earnings today veto."""
import json
from pathlib import Path
from typing import Mapping

INDEX_SYMBOLS = {"SPX", "XSP", "MRUT", "MBTX", "DJX"}
POLICY = "CPI_JOBS_FED_CHAIR_AND_EXACT_STOCK_EARNINGS_TODAY"

def load_earnings_calendar(path, trade_date):
    try:
        payload=json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {"trade_date":trade_date,"status":"UNAVAILABLE","reason":"EARNINGS_CALENDAR_UNAVAILABLE"}
    if (payload.get("source") != "ROBINHOOD_MCP_RESEARCH" or payload.get("status") != "AVAILABLE"
        or payload.get("trade_date") != trade_date or not isinstance(payload.get("results"),list)):
        return {"trade_date":trade_date,"status":"UNAVAILABLE","reason":"EARNINGS_CALENDAR_UNAVAILABLE"}
    return payload

def apply_symbol_event_policy(report):
    calendar=report.get("earnings_calendar")
    trade_date=report.get("trade_date") or str(report.get("scan_as_of_et",""))[:10]
    rows=[]
    for original in report.get("symbols",()):
        row=dict(original)
        row["headline_observation_status"]=row.get("headline_observation_status",row.get("headline_gate","CLEAR"))
        row["headline_gate"]="CLEAR"
        row["reason_codes"]=[x for x in row.get("reason_codes",()) if x not in {
            "RISK_HEADLINE_REQUIRES_REVIEW","HEADLINE_GATE_UNAVAILABLE"}]
        row["earnings_events"]=[]
        row["earnings_reason_codes"]=[]
        row["earnings_gate"]="CLEAR"
        symbol=str(row.get("symbol","")).strip().upper()
        if symbol not in INDEX_SYMBOLS and isinstance(calendar,Mapping):
            if (calendar.get("source") != "ROBINHOOD_MCP_RESEARCH" or calendar.get("status") != "AVAILABLE"
                or calendar.get("trade_date") != trade_date):
                row["earnings_gate"]="UNAVAILABLE"
                row["earnings_reason_codes"]=["EARNINGS_CALENDAR_UNAVAILABLE"]
            else:
                matching=[x for x in calendar.get("results",()) if isinstance(x,Mapping)
                    and str(x.get("symbol","")).upper()==symbol and isinstance(x.get("report"),Mapping)
                    and x["report"].get("date")==trade_date]
                row["earnings_events"]=matching
                if any(x["report"].get("verified") is True for x in matching):
                    row["earnings_gate"]="BLOCKED"
                    row["earnings_reason_codes"]=["EARNINGS_REPORT_TODAY"]
                elif matching:
                    row["earnings_gate"]="UNAVAILABLE"
                    row["earnings_reason_codes"]=["EARNINGS_DATE_TENTATIVE"]
        rows.append(row)
    return {**report,"symbols":rows,"headline_policy":"INFORMATIONAL_ONLY_NO_TRADE_VETO",
            "symbol_event_policy":POLICY}
