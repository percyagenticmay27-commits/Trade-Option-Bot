from datetime import date, datetime
from decimal import Decimal
import pytest
from option_bot.scheduled_events import apply_scheduled_event_policy
from option_bot.live_scan import evaluate_live_scan
from option_bot.domain import Decision

def report(earnings=()):
    return {"trade_date":"2026-10-13", "scheduled_calendar_status":"AVAILABLE",
        "scheduled_source_status":{"BLS":"AVAILABLE","FEDERAL_RESERVE":"AVAILABLE"},
        "scheduled_events":[], "event_gate":"CLEAR", "scan_as_of_et":"2026-10-13T10:00:00-04:00",
        "earnings_calendar":{"source":"ROBINHOOD_MCP_RESEARCH","trade_date":"2026-10-13","status":"AVAILABLE",
                             "results":list(earnings)},
        "symbols":[{"symbol":"AAPL","headline_gate":"BLOCKED",
            "reason_codes":["RISK_HEADLINE_REQUIRES_REVIEW"],"headlines":[
            {"title":"Bank earnings, Apple product launch, lawsuit, analyst upgrade",
             "category":"EARNINGS","freshness":"FRESH"}]}]}

def entry(symbols, payload):
    transport=lambda *a:(200, {"option_contracts":[],"bars":[]})
    return evaluate_live_scan(symbols=symbols, trade_date="2026-10-13",
        as_of=datetime.fromisoformat("2026-10-13T10:00:00-04:00"),
        paper_transport=transport, market_transport=transport, event_report=payload,
        evidence_engine=type('Engine', (), {'score': lambda *a: None})(), max_loss=Decimal("100"),trade_threshold=75,watch_threshold=55)

def test_cached_keyword_headlines_no_longer_veto():
    r=apply_scheduled_event_policy(report())
    assert r["symbols"][0]["headline_gate"]=="CLEAR"
    assert r["symbols"][0]["headlines"]
    assert "RISK_HEADLINE_REQUIRES_REVIEW" not in r["symbols"][0]["reason_codes"]

def test_real_scan_reaches_market_evaluation_despite_keyword_headline():
    r=entry(("AAPL",),report())[0]
    assert "RISK_HEADLINE_REQUIRES_REVIEW" not in r.reason_codes
    assert "NO_EXPIRATION_TODAY" in r.reason_codes

def test_same_day_exact_stock_earnings_blocks_only_that_symbol():
    event={"symbol":"AAPL","report":{"date":"2026-10-13","timing":"pm","verified":True}}
    rows=entry(("AAPL","SPX"),report((event,)))
    assert rows[0].decision is Decision.NO_TRADE
    assert rows[0].reason_codes==("EARNINGS_REPORT_TODAY",)
    assert "NO_EXPIRATION_TODAY" in rows[1].reason_codes

@pytest.mark.parametrize("symbol,day",[("JPM","2026-10-13"),("AAPL","2026-10-14"),("AAPL","2026-10-12")])
def test_other_stock_or_other_day_earnings_cannot_veto(symbol,day):
    rows=entry(("AAPL",),report(({"symbol":symbol,"report":{"date":day,"verified":True}},)))
    assert "NO_EXPIRATION_TODAY" in rows[0].reason_codes

def test_chair_event_blocks_its_verified_window():
    p=report();p["scheduled_events"]=[{"source":"FEDERAL_RESERVE","kind":"FED_CHAIR_EVENT",
        "title":"Speech - Chair Example: Inflation outlook","scheduled_at_et":p["scan_as_of_et"],
        "url":"https://www.federalreserve.gov/newsevents/2026-october.htm"}]
    assert apply_scheduled_event_policy(p)["event_gate"]=="BLOCKED"

def test_rate_decision_without_chair_event_not_a_new_block_type():
    p=report();p["scheduled_events"]=[{"source":"FEDERAL_RESERVE","kind":"FOMC_RATE_DECISION",
        "title":"FOMC rate decision","scheduled_at_et":p["scan_as_of_et"],
        "url":"https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"}]
    assert apply_scheduled_event_policy(p)["event_gate"]=="CLEAR"

def test_parser_matches_chair_not_vice_chair_or_governor():
    from option_bot import scheduled_events
    html=b'<h4>October 2026</h4><h4>Speeches</h4>'
    for name in ["Chairman Example","Vice Chair Other","Governor Other"]:
        html+=f'<div class="panel-body"><div class="row"><div class="col-xs-2"><p>10:00 a.m.</p></div><div class="col-xs-7"><p>Speech - {name}</p></div><div class="col-xs-3"><p>13</p></div></div></div>'.encode()
    events=scheduled_events.parse_fed_chair_calendar(html,date(2026,10,13))
    assert len(events)==1
    assert events[0]["kind"]=="FED_CHAIR_EVENT"
    assert events[0]["scheduled_at_et"]=="2026-10-13T10:00:00-04:00"
