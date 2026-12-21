import json
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from option_bot.cli import main


CONFIG = Path(__file__).parents[1] / "configs" / "option-001.json"


def environment() -> dict[str, str]:
    return {
        "APCA_API_KEY_ID": "paper-key",
        "APCA_API_SECRET_KEY": "paper-secret",
        "APCA_API_BASE_URL": "https://paper-api.alpaca.markets",
        "OPTION_BOT_TIMEZONE": "America/New_York",
    }


def test_health_uses_only_validated_robinhood_snapshot(monkeypatch, capsys) -> None:
    monkeypatch.setattr("option_bot.cli.os.environ", environment())
    monkeypatch.setattr(
        "option_bot.cli.validate_research_snapshot",
        lambda *args, **kwargs: (True, "CURRENT"),
    )
    monkeypatch.setattr(
        "option_bot.cli.build_json_transport",
        lambda *_: (_ for _ in ()).throw(AssertionError("Alpaca must not be called")),
    )

    assert main(["health", "--config", str(CONFIG)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["provider_status"] == "READY"
    assert payload["provider_checks"] == {
        "market_data_provider": "ROBINHOOD_MCP_RESEARCH",
        "research_snapshot": "CURRENT",
        "broker_execution_enabled": False,
        "live_trading_enabled": False,
    }


def test_health_fails_closed_when_robinhood_snapshot_is_stale(
    monkeypatch, capsys
) -> None:
    monkeypatch.setattr("option_bot.cli.os.environ", environment())
    monkeypatch.setattr(
        "option_bot.cli.validate_research_snapshot",
        lambda *args, **kwargs: (False, "STALE_RESEARCH_SNAPSHOT"),
    )

    assert main(["health", "--config", str(CONFIG)]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["provider_status"] == "UNAVAILABLE"
    assert payload["provider_checks"]["research_snapshot"] == "STALE_RESEARCH_SNAPSHOT"


def test_coverage_once_writes_governed_read_only_report(monkeypatch, tmp_path, capsys) -> None:
    def transport(base_url, *_):
        def request(method, path, params, body):
            if path == "/v2/options/contracts":
                symbol = params["underlying_symbols"]
                return 200, {"option_contracts": [{
                    "symbol": f"{symbol}260914P00100000",
                    "style": "american",
                    "settlement_type": "physical",
                }]}
            return 200, {"snapshots": {}}
        return request

    monkeypatch.setattr("option_bot.cli.os.environ", environment())
    monkeypatch.setattr("option_bot.cli.build_json_transport", transport)

    assert main([
        "coverage-once", "--config", str(CONFIG), "--trade-date", "2026-09-14",
        "--output-dir", str(tmp_path),
    ]) == 0
    payload = json.loads((tmp_path / "option_001_coverage.json").read_text())
    assert len(payload["symbols"]) == 13
    assert payload["order_submission_enabled"] is False
    assert "13 governed symbols" in capsys.readouterr().out


def test_events_once_writes_fail_closed_source_attributed_report(
    monkeypatch, tmp_path, capsys
) -> None:
    env = environment()

    class Client:
        def get_json(self, url):
            raise AssertionError("Alpha Vantage must not be called")

        def get_bytes(self, url):
            return b"<rss><channel/></rss>"

    monkeypatch.setattr("option_bot.cli.os.environ", env)
    monkeypatch.setattr("option_bot.cli.PublicHttpClient", Client)

    assert main([
        "events-once", "--config", str(CONFIG), "--output-dir", str(tmp_path)
    ]) == 0
    payload = json.loads((tmp_path / "option_001_events.json").read_text())
    assert payload["event_gate"] == "UNAVAILABLE"
    assert payload["order_submission_enabled"] is False
    assert len(payload["symbols"]) == 13
    assert payload["scheduled_calendar_status"] == "UNAVAILABLE"
    assert "13 governed symbols" in capsys.readouterr().out


def test_events_once_uses_current_official_calendars_without_alpha_key(
    monkeypatch, tmp_path, capsys
) -> None:
    class Client:
        def get_json(self, url):
            raise AssertionError("Alpha Vantage must not be called")

        def get_bytes(self, url):
            if "federalreserve.gov/newsevents/" in url:
                month = datetime.now(ZoneInfo("America/New_York")).strftime("%B %Y")
                return ("<h1>" + month + "</h1>").encode()
            if "federalreserve.gov" in url:
                return b"<h4>2026 FOMC Meetings</h4>September 15-16"
            if "bls.gov" in url:
                return b"BEGIN:VCALENDAR\nEND:VCALENDAR"
            if "bea.gov" in url:
                return b"Release Schedule Year 2026"
            return b"<rss><channel/></rss>"

    monkeypatch.setattr("option_bot.cli.os.environ", environment())
    monkeypatch.setattr("option_bot.cli.PublicHttpClient", Client)
    assert main([
        "events-once", "--config", str(CONFIG), "--output-dir", str(tmp_path)
    ]) == 0
    payload = json.loads((tmp_path / "option_001_events.json").read_text())
    assert payload["scheduled_calendar_status"] == "AVAILABLE"
    assert payload["event_gate"] == "CLEAR"
    assert set(payload["scheduled_source_status"]) == {"FEDERAL_RESERVE", "BLS", "FED_CHAIR_CALENDAR"}
    assert all(status == "AVAILABLE" for status in payload["scheduled_source_status"].values())
    assert len(payload["symbols"]) == 13
