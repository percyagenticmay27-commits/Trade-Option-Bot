"""Fed Chair appearances veto entries only with an explicit policy topic."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from option_bot.daily_events import daily_event_report
from option_bot.event_intelligence import build_event_intelligence_report
from option_bot.live_scan import evaluate_live_scan
from option_bot.scheduled_events import (
    OfficialCalendarSource, apply_scheduled_event_policy, parse_fed_chair_calendar,
)

TODAY = date(2026, 10, 15)
NOW = datetime.fromisoformat("2026-10-15T10:00:00-04:00")
GENERAL = "Discussion - Chairman Kevin Warsh: Forces reshaping the global economy"
URL = "https://www.federalreserve.gov/newsevents/2026-october.htm"


def report(title=GENERAL, **fields):
    event = {"source": "FEDERAL_RESERVE", "kind": "FED_CHAIR_EVENT",
             "title": title, "scheduled_at_et": NOW.isoformat(), "url": URL, **fields}
    return {"trade_date": TODAY.isoformat(), "scheduled_calendar_status": "AVAILABLE",
            "scheduled_source_status": {"FED_CHAIR_CALENDAR": "AVAILABLE"},
            "scheduled_events": [event], "scan_as_of_et": NOW.isoformat(), "symbols": []}


@pytest.mark.parametrize("title", [
    GENERAL, "Speech - Chair: Banking supervision",
    "Speech - Chair: Economic outlook", "Speech - Chair: Community development",
    "Speech - Chair: Technology and artificial intelligence",
    "Speech - Chair Example", "",
])
def test_general_or_unspecified_chair_topic_does_not_block(title):
    result = apply_scheduled_event_policy(report(title))
    assert result["event_gate"] == "CLEAR"
    assert result["event_blocks"] == []
    assert result["scheduled_events"] == []


@pytest.mark.parametrize("topic", ["Inflation outlook", "Interest rates",
                                   "Interest-rate outlook", "Monetary policy"])
def test_explicit_policy_topic_blocks_verified_window(topic):
    result = apply_scheduled_event_policy(report("Speech - Chair: " + topic))
    assert result["event_gate"] == "BLOCKED"
    assert result["event_blocks"][0]["official_source_url"] == URL


@pytest.mark.parametrize("field", ["subject", "topic", "description"])
def test_explicit_published_topic_field_can_qualify_general_title(field):
    result = apply_scheduled_event_policy(report(GENERAL, **{field: "Inflation outlook"}))
    assert result["event_gate"] == "BLOCKED"


def test_collector_keeps_ignored_calendar_evidence_for_audit():
    html = f'<h4>October 2026</h4><div class="panel-body"><div class="col-xs-2"><p>10:00 a.m.</p></div><div class="col-xs-7"><p>{GENERAL}</p></div><div class="col-xs-3"><p>15</p></div></div>'.encode()
    source = OfficialCalendarSource("FED_CHAIR_CALENDAR", URL, lambda _: html, parse_fed_chair_calendar)
    result = build_event_intelligence_report(symbols=(), sources=(), retrieved_at=NOW,
                                             scheduled_sources=(source,))
    assert result["event_gate"] == "CLEAR"
    assert result["scheduled_events"] == []
    assert result["scheduled_events_observed"][0]["title"] == GENERAL


def test_old_daily_chair_block_reclassified_without_recollection(tmp_path):
    import json
    saved = {**report(), "daily_collection_status": "AVAILABLE",
             "event_gate": "BLOCKED", "retrieved_at_et": NOW.isoformat()}
    path = tmp_path / "option_001_events.json"
    path.write_text(json.dumps(saved))
    result = daily_event_report(tmp_path, TODAY.isoformat(),
        collect=lambda: pytest.fail("successful daily news must not be fetched again"))
    assert result["event_gate"] == "CLEAR"
    assert result["retrieved_at_et"] == saved["retrieved_at_et"]
    assert result["scheduled_events_observed"] == saved["scheduled_events"]


def test_real_scan_ignores_general_chair_event_before_market_evaluation():
    calls = []
    def transport(*args):
        calls.append(args)
        return 200, {"option_contracts": [], "bars": []}
    rows = evaluate_live_scan(symbols=("SPX",), trade_date=TODAY.isoformat(), as_of=NOW,
        paper_transport=transport, market_transport=transport, event_report=report(),
        evidence_engine=type("Engine", (), {"score": lambda *args: None})(),
        max_loss=Decimal("100"), trade_threshold=75, watch_threshold=55)
    assert "NO_EXPIRATION_TODAY" in rows[0].reason_codes
    assert calls
