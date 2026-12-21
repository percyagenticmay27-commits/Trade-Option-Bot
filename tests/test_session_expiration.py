"""Expired paper positions cease exposure without invented liquidation fills."""
import json
from datetime import datetime
import pytest
from test_local_paper_runtime import runtime, ET

@pytest.mark.parametrize("expiry,closing", [
    ("2026-10-12", datetime(2026,10,12,16,0,tzinfo=ET)),
    ("2026-11-27", datetime(2026,11,27,13,0,tzinfo=ET)),
])
def test_session_close_expires_without_quotes_and_is_idempotent(runtime, expiry, closing):
    clock, setup, snapshot, run, report, root = runtime
    item=setup()
    snapshot([item])
    assert run(setups=[item]) == 0
    ledger=root/"option_001_paper_ledger.json"
    state=json.loads(ledger.read_text())
    for leg in state["open"][0]["legs"]: leg["expiration"]=expiry
    ledger.write_text(json.dumps(state))
    clock["now"]=closing
    assert run("manage-once") == 0
    result=report()
    assert result["open"] == []
    trade=result["completed"][-1]
    assert trade["status"] == "EXPIRED"
    assert trade["settlement_status"] == "PENDING"
    assert trade["realized_pnl"] is None
    assert trade["exit_fills"] == []
    assert trade["exit_pending"] is False
    assert result["new_events"][0]["action"] == "PAPER_EXPIRE"
    assert run("manage-once") == 0
    assert report()["new_events"] == []
    assert len(report()["completed"]) == 1
    clock["now"]=closing.replace(day=closing.day+1,hour=10)
    assert run("manage-once") == 0
    assert report()["daily_entry_count"] == 0
    assert report()["daily_defined_loss"] == "0.00"

def test_position_remains_open_before_close_even_without_quotes(runtime):
    clock, setup, snapshot, run, report, root = runtime
    item=setup(); snapshot([item]); assert run(setups=[item]) == 0
    clock["now"]=clock["now"].replace(hour=15,minute=59)
    run("manage-once")
    assert len(report()["open"]) == 1
    assert report()["completed"] == []

def test_expiration_report_discloses_unbooked_settlement(runtime):
    clock, setup, snapshot, run, report, root = runtime
    item=setup();snapshot([item]);assert run(setups=[item]) == 0
    clock["now"]=clock["now"].replace(hour=16,minute=0)
    assert run("manage-once") == 0
    summary=json.loads((root/"option_001_summary.json").read_text())
    assert summary.get("settlement_pending_count") == 1
    assert summary["paper_execution_status"] == "AVAILABLE"
