import json
from datetime import datetime
from zoneinfo import ZoneInfo
from option_bot import cli

def setup(monkeypatch,tmp_path):
    monkeypatch.setenv("OPTION_BOT_TIMEZONE","America/New_York")
    monkeypatch.setenv("OPTION_BOT_DB_PATH",str(tmp_path/"audit.sqlite3"))
    return ["--output-dir",str(tmp_path),"--config","configs/option-001.json"]

def test_daily_events_collected_once_and_saved(monkeypatch,tmp_path):
    args=setup(monkeypatch,tmp_path);calls=[]
    def fetch(*_):
        calls.append(1)
        return {"scheduled_calendar_status":"AVAILABLE","event_gate":"CLEAR","symbols":[]}
    monkeypatch.setattr(cli,"_event_report",fetch)
    assert cli.main(["events-once",*args])==0
    assert cli.main(["events-once",*args])==0
    assert len(calls)==1
    payload=json.loads((tmp_path/"option_001_events.json").read_text())
    assert payload["trade_date"]==datetime.now(ZoneInfo("America/New_York")).date().isoformat()

def test_scan_missing_daily_events_never_fetches_news(monkeypatch,tmp_path):
    args=setup(monkeypatch,tmp_path);calls=[]
    def fetch(*_):
        calls.append(1)
        return {"scheduled_calendar_status":"AVAILABLE","event_gate":"CLEAR","symbols":[]}
    monkeypatch.setattr(cli,"_event_report",fetch)
    monkeypatch.delenv("ROBINHOOD_RESEARCH_SNAPSHOT_PATH",raising=False)
    assert cli.main(["scan-once",*args])==2
    assert calls==[]

def test_failed_daily_collection_retries_across_four_scheduled_cycles_until_success(monkeypatch,tmp_path):
    args=setup(monkeypatch,tmp_path);calls=[]
    def fetch(*_):
        calls.append(1)
        if len(calls)<4:
            raise OSError("source unavailable")
        return {"scheduled_calendar_status":"AVAILABLE","event_gate":"CLEAR","symbols":[]}
    monkeypatch.setattr(cli,"_event_report",fetch)
    assert cli.main(["events-once",*args])==2
    assert cli.main(["events-once",*args])==2
    assert cli.main(["events-once",*args])==2
    assert cli.main(["events-once",*args])==0
    assert cli.main(["events-once",*args])==0
    assert len(calls)==4
    payload=json.loads((tmp_path/"option_001_events.json").read_text())
    assert payload["daily_collection_status"]=="AVAILABLE"
    assert payload["daily_collection_attempt"]==4


def test_daily_collection_stops_after_four_failed_scheduled_cycles(monkeypatch,tmp_path):
    args=setup(monkeypatch,tmp_path);calls=[]
    def fetch(*_):
        calls.append(1)
        raise OSError("source unavailable")
    monkeypatch.setattr(cli,"_event_report",fetch)
    for _ in range(5):
        assert cli.main(["events-once",*args])==2
    assert len(calls)==4
    payload=json.loads((tmp_path/"option_001_events.json").read_text())
    assert payload["daily_collection_status"]=="UNAVAILABLE"
    assert payload["daily_collection_attempt"]==4


def test_scan_reuses_daily_report_and_prioritizes_spx(monkeypatch,tmp_path):
    from option_bot.live_scan import EvaluatedSetup
    args=setup(monkeypatch,tmp_path)
    today=datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    report={"trade_date":today,"daily_collection_status":"AVAILABLE",
            "scheduled_calendar_status":"AVAILABLE","event_gate":"CLEAR","symbols":[]}
    (tmp_path/"option_001_events.json").write_text(json.dumps(report))
    monkeypatch.setenv("ROBINHOOD_RESEARCH_SNAPSHOT_PATH",str(tmp_path/"snapshot.json"))
    monkeypatch.setattr(cli,"_event_report",lambda *_: (_ for _ in ()).throw(AssertionError("scan fetched news")))
    observed=[]
    def evaluate(**kwargs):
        observed.extend(kwargs["symbols"])
        assert kwargs["event_report"]["trade_date"]==today
        return tuple(EvaluatedSetup.unavailable(symbol,("EMPTY_OPTION_SURFACE",)) for symbol in kwargs["symbols"])
    monkeypatch.setattr(cli,"evaluate_live_scan",evaluate)
    assert cli.main(["scan-once",*args])==0
    assert observed[:2]==["SPX","XSP"]
    assert (tmp_path/"option_001_scan_events.json").is_file()
    assert json.loads((tmp_path/"option_001_scan_events.json").read_text())["trade_date"]==today


def test_cached_bea_block_is_reclassified_without_network(tmp_path):
    from option_bot.daily_events import daily_event_report
    report={"trade_date":"2026-10-06", "daily_collection_status":"AVAILABLE",
            "scheduled_calendar_status":"AVAILABLE", "event_gate":"BLOCKED",
            "reason_codes":["SCHEDULED_EVENT_TODAY"], "scheduled_events":[
                {"source":"BEA","title":"Data Services Supplied Through Affiliates, 2024"}],
            "symbols":[]}
    (tmp_path/"option_001_events.json").write_text(json.dumps(report))
    result=daily_event_report(tmp_path,"2026-10-06",collect=lambda: (_ for _ in ()).throw(AssertionError("network")))
    assert result["event_gate"] == "CLEAR"
    assert result["scheduled_events"] == []
    assert json.loads((tmp_path/"option_001_events.json").read_text())["event_gate"] == "CLEAR"
