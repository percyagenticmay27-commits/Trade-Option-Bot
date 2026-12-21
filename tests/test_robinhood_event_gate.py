import json

from option_bot import cli
from option_bot.live_scan import EvaluatedSetup


def test_scan_without_alpha_key_uses_current_event_report(tmp_path, monkeypatch):
    monkeypatch.delenv("ALPHA_VANTAGE_API_KEY", raising=False)
    monkeypatch.setenv("OPTION_BOT_TIMEZONE", "America/New_York")
    monkeypatch.setenv("OPTION_BOT_DB_PATH", str(tmp_path / "audit.sqlite3"))
    monkeypatch.setenv("ROBINHOOD_RESEARCH_SNAPSHOT_PATH", str(tmp_path / "research.json"))
    called = []

    def current_events(config, as_of):
        called.append("events")
        return {"scheduled_calendar_status": "AVAILABLE", "event_gate": "CLEAR", "symbols": []}

    def evaluate(**kwargs):
        called.append("evaluation")
        return tuple(EvaluatedSetup.unavailable(s, ("NO_EXPIRATION_TODAY",)) for s in kwargs["symbols"])

    monkeypatch.setattr(cli, "_event_report", current_events)
    monkeypatch.setattr(cli, "evaluate_live_scan", evaluate)
    assert cli.main(["events-once", "--trade-date", "2026-09-25",
                     "--output-dir", str(tmp_path), "--config", "configs/option-001.json"]) == 0
    result = cli.main(["scan-once", "--trade-date", "2026-09-25",
                       "--output-dir", str(tmp_path), "--config", "configs/option-001.json"])
    assert result == 0
    assert called == ["events", "evaluation"]
    leaderboard = json.loads((tmp_path / "option_001_leaderboard.json").read_text())
    assert len(leaderboard["leaderboard"]) == 13
    assert all(row["reason"] == "NO_EXPIRATION_TODAY" for row in leaderboard["leaderboard"])
