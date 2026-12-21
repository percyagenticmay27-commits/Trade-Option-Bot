"""Regression checks for publish/validate/resume after connector refresh."""
import json
from datetime import datetime, timezone
from pathlib import Path
from option_bot.refresh_queue import request_refresh, complete_refresh

def test_stale_same_command_cannot_complete_refresh(tmp_path):
    request_refresh(tmp_path, "scan-once", "STALE_RESEARCH_SNAPSHOT")
    complete_refresh(tmp_path, {"command": "scan-once", "paper_execution_status": "AVAILABLE",
        "snapshot_fresh": False, "generated_at_utc": "2026-10-13T14:00:00Z", "new_events": []})
    assert json.loads((tmp_path/"option_001_refresh_request.json").read_text())["status"] == "PENDING_CONNECTOR_REFRESH"

def test_refresh_publishes_then_revalidates_before_retry(tmp_path):
    from option_bot.refresh_recovery import recover_cycle
    calls=[]
    def publish(source, destination): calls.append("publish")
    def validate(path, **kwargs): calls.append("validate"); return True, "CURRENT"
    def run(command): calls.append(command); return 0
    result=recover_cycle("candidate", tmp_path, "scan-once", publish=publish,
        validate=validate, run=run, now=datetime(2026,10,13,14,0,tzinfo=timezone.utc))
    assert calls == ["publish", "validate", "scan-once"]
    assert result["status"] == "RESUMED"
    assert result["broker_execution_enabled"] is False

def test_stale_publication_requests_recollection_without_running(tmp_path):
    from option_bot.refresh_recovery import recover_cycle
    calls=[]
    result=recover_cycle("candidate", tmp_path, "scan-once", publish=lambda *a:None,
        validate=lambda *a,**kw:(False,"STALE_RESEARCH_QUOTES"), run=lambda c:calls.append(c),
        now=datetime(2026,10,13,14,0,tzinfo=timezone.utc))
    assert calls == []
    assert result["status"] == "REFRESH_RETRY_REQUIRED"
    assert result["reason"] == "STALE_RESEARCH_QUOTES"

def test_late_refresh_manages_without_opening_late_entry(tmp_path):
    from option_bot.refresh_recovery import recover_cycle
    calls=[]
    result=recover_cycle("candidate", tmp_path, "scan-once", publish=lambda *a:None,
        validate=lambda *a,**kw:(True,"CURRENT"), run=lambda c:calls.append(c) or 0,
        now=datetime(2026,10,13,17,0,tzinfo=timezone.utc))
    assert calls == ["manage-once"]
    assert result["reason"] == "MISSED_ENTRY_WINDOW"
    assert result["executed_command"] == "manage-once"

def test_runtime_stale_race_requests_refresh_again(tmp_path):
    from option_bot.refresh_recovery import recover_cycle
    result=recover_cycle("candidate", tmp_path, "scan-once", publish=lambda *a:None,
        validate=lambda *a,**kw:(True,"CURRENT"), run=lambda c:66,
        now=datetime(2026,10,13,14,0,tzinfo=timezone.utc))
    assert result["status"] == "REFRESH_RETRY_REQUIRED"
