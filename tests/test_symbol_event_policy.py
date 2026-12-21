from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from option_bot.event_intelligence import build_event_intelligence_report
from option_bot.symbol_events import apply_symbol_event_policy
from option_bot.scheduled_events import apply_scheduled_event_policy

@pytest.mark.parametrize("title", [
    "Apple unveils a new product", "Amazon acquisition announced",
    "Tesla lawsuit filed", "Google-backed nuclear upgrades",
    "Bank earnings affect technology stocks", "AAPL earnings next week",
    "Fed governor discussion", "Analyst downgrade"])
def test_headlines_never_veto(title):
    class News:
        name="TEST"
        def fetch(self,symbol,now):
            return [{"symbol":symbol,"title":title,"url":"https://example.test/story",
                "category":"EARNINGS","freshness":"FRESH","sources":["TEST"],
                "published_at_et":now.isoformat()}]
    report=build_event_intelligence_report(symbols=["AAPL"], sources=[News()],
        retrieved_at=datetime(2026,10,13,10,tzinfo=ZoneInfo("America/New_York")))
    assert report["symbols"][0]["headline_gate"] == "CLEAR"
    assert report["symbols"][0]["headlines"][0]["title"] == title

def calendar_report(symbol, reported_symbol, date, timing="pm"):
    return {"trade_date":"2026-10-13","symbols":[{"symbol":symbol,"headline_gate":"BLOCKED",
                "reason_codes":["RISK_HEADLINE_REQUIRES_REVIEW"]}],
            "earnings_calendar":{"source":"ROBINHOOD_MCP_RESEARCH","status":"AVAILABLE",
                "trade_date":"2026-10-13","results":[{"symbol":reported_symbol,
                    "report":{"date":date,"timing":timing,"verified":True}}]}}

@pytest.mark.parametrize("timing",["am","pm"])
def test_exact_stock_earnings_today_blocks_all_day(timing):
    row=apply_symbol_event_policy(calendar_report("AAPL","AAPL","2026-10-13",timing))["symbols"][0]
    assert row["headline_gate"] == "CLEAR"
    assert row["earnings_gate"] == "BLOCKED"
    assert row["earnings_reason_codes"] == ["EARNINGS_REPORT_TODAY"]

@pytest.mark.parametrize("symbol,reported,date",[
    ("AAPL","JPM","2026-10-13"),("AAPL","AAPL","2026-10-14"),
    ("AAPL","AAPL","2026-10-12"),("SPX","JPM","2026-10-13")])
def test_other_company_other_day_or_index_not_blocked(symbol,reported,date):
    row=apply_symbol_event_policy(calendar_report(symbol,reported,date))["symbols"][0]
    assert row["earnings_gate"] == "CLEAR"
    assert row["headline_gate"] == "CLEAR"

def test_fomc_decision_alone_does_not_block():
    result=apply_scheduled_event_policy({"scheduled_calendar_status":"AVAILABLE",
        "scheduled_source_status":{"FEDERAL_RESERVE":"AVAILABLE"},
        "scheduled_events":[{"source":"FEDERAL_RESERVE","kind":"FOMC_RATE_DECISION",
            "title":"FOMC interest-rate decision","scheduled_at_et":"2026-10-13T14:00:00-04:00",
            "url":"https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"}],
        "scan_as_of_et":"2026-10-13T14:00:00-04:00","symbols":[]})
    assert result["event_gate"] == "CLEAR"
