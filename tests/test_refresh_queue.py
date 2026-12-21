import json
from datetime import datetime, timezone
import importlib.util
from pathlib import Path


def test_stale_scan_records_refresh_needed_without_reusing_or_redating_snapshot(tmp_path):
    from option_bot import cli
    # The scheduler must expose a connector refresh request, not silently reuse an old file.
    assert hasattr(cli, "request_refresh")
    old = tmp_path / "research.json"
    old.write_text(json.dumps({"generated_at_utc": "2026-10-09T14:00:00Z"}))
    before = old.read_text()
    result = cli.request_refresh(tmp_path, "scan-once", "STALE_RESEARCH_SNAPSHOT")
    assert result["status"] == "PENDING_CONNECTOR_REFRESH"
    assert result["required_link_id"] == "link_6a3586f6545081919c953dc9772415f6"
    assert result["broker_execution_enabled"] is False
    assert old.read_text() == before
    assert json.loads((tmp_path / "option_001_refresh_request.json").read_text()) == result


def test_management_quote_publisher_preserves_actual_timestamps_and_contract_identity(tmp_path):
    root = Path(__file__).parents[1]
    script = root / "scripts/publish_paper_management_quotes.py"
    assert script.exists(), "No way to publish fresh held-leg quotes for management"
    spec = importlib.util.spec_from_file_location("publisher", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    now = datetime.now(timezone.utc)
    quote = {"instrument_id": "fixture-uuid", "updated_at": now.isoformat(),
             "bid_price": ".90", "ask_price": "1.00", "bid_size": 10, "ask_size": 10}
    ledger = {"open": [{"symbol": "MSFT", "product": {"multiplier": 100,
        "exercise_style": "AMERICAN"}, "legs": [{"contract_symbol": "MSFT-LONG",
        "instrument_id": "fixture-uuid", "right": "CALL", "strike": "100",
        "expiration": now.date().isoformat(), "quantity": 1}]}]}
    ledger_path, source, destination = (tmp_path / name for name in ("ledger.json", "quotes.json", "snapshot.json"))
    ledger_path.write_text(json.dumps(ledger))
    source.write_text(json.dumps({"quotes": [quote]}))
    module.publish(source, ledger_path, destination)
    result = json.loads(destination.read_text())
    retained = result["symbols"]["MSFT"]["contracts"][0]
    assert retained["symbol"] == "MSFT-LONG"
    assert retained["quote"]["updated_at"] == quote["updated_at"]
    assert retained["instrument_id"] == "fixture-uuid"
    assert result["research_only"] is True
    assert result["order_submission_enabled"] is False


def test_management_cannot_mark_pending_scan_refresh_as_completed(tmp_path):
    from option_bot.refresh_queue import request_refresh, complete_refresh
    request_refresh(tmp_path, "scan-once", "STALE_RESEARCH_SNAPSHOT")
    result = {"paper_execution_status": "AVAILABLE", "generated_at_utc": "2026-10-12T17:00:00Z",
              "new_events": [], "command": "manage-once"}
    complete_refresh(tmp_path, result)
    assert json.loads((tmp_path / "option_001_refresh_request.json").read_text())["status"] == "PENDING_CONNECTOR_REFRESH"
