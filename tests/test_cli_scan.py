import json

from option_bot import cli


def test_scan_once_writes_current_paper_only_reports(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ALPHA_VANTAGE_API_KEY", raising=False)
    monkeypatch.setenv("OPTION_BOT_TIMEZONE", "America/New_York")
    monkeypatch.setenv("OPTION_BOT_DB_PATH", str(tmp_path / "audit.sqlite3"))
    snapshot = tmp_path / "robinhood_option_research.json"
    snapshot.write_text(json.dumps({
        "source": "ROBINHOOD_MCP_RESEARCH",
        "research_only": True,
        "order_submission_enabled": False,
        "symbols": {
            symbol: {"contracts": [], "reason_codes": ["NO_EXPIRATION_TODAY"], "bars": []}
            for symbol in ("SPX", "XSP", "MRUT", "MBTX", "DJX", "NVDA", "GOOGL",
                           "AAPL", "MSFT", "AMZN", "META", "AVGO", "TSLA")
        },
    }))
    monkeypatch.setenv("ROBINHOOD_RESEARCH_SNAPSHOT_PATH", str(snapshot))
    monkeypatch.setattr(
        cli, "_event_report",
        lambda *_: {"scheduled_calendar_status": "AVAILABLE",
                    "event_gate": "CLEAR", "symbols": []},
    )
    (tmp_path / "option_001_events.json").write_text(json.dumps({
        "trade_date": "2026-09-25", "daily_collection_status": "AVAILABLE",
        "scheduled_calendar_status": "AVAILABLE", "event_gate": "CLEAR", "symbols": [],
    }))
    result = cli.main([
        "scan-once", "--trade-date", "2026-09-25",
        "--output-dir", str(tmp_path), "--config", "configs/option-001.json",
    ])

    assert result == 0
    summary = json.loads((tmp_path / "option_001_summary.json").read_text())
    leaderboard = json.loads((tmp_path / "option_001_leaderboard.json").read_text())
    assert summary["trade_date"] == "2026-09-25"
    assert summary["paper_only"] is True
    assert summary["order_submission_enabled"] is False
    assert len(leaderboard["leaderboard"]) == 13
    assert all(row["decision"] == "DATA_UNAVAILABLE" for row in leaderboard["leaderboard"])
    assert all(row["reason"] != "EVENT_GATE_UNAVAILABLE" for row in leaderboard["leaderboard"])
