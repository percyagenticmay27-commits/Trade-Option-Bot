"""Durable refresh handoff to the authorized read-only Robinhood connector."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from option_bot.local_paper import FLAGS, _atomic


def request_refresh(output_dir, command, reason):
    now = datetime.now(timezone.utc)
    payload = {**FLAGS, "schema_version": "1.0", "module_id": "OPTION-001",
        "status": "PENDING_CONNECTOR_REFRESH", "command": command,
        "reason": reason, "requested_at_utc": now.isoformat(),
        "required_link_id": "link_6a3586f6545081919c953dc9772415f6",
        "freshness_limit_seconds": 60,
        "required_sequence": ["FETCH_ACTUAL_ROBINHOOD_DATA", "ATOMIC_PUBLISH",
                              "VALIDATE_FRESHNESS", command.upper()],
        "notice": "Host has no broker credentials; connector owns market-data collection."}
    _atomic(Path(output_dir) / "option_001_refresh_request.json", payload)
    return payload


def complete_refresh(output_dir, result):
    path = Path(output_dir) / "option_001_refresh_request.json"
    if (path.exists() and result["paper_execution_status"] == "AVAILABLE"
            and result.get("snapshot_fresh") is True):
        payload = json.loads(path.read_text())
        if payload.get("command") != result.get("command"):
            return
        payload.update(status="CYCLE_COMPLETED", completed_at_utc=result["generated_at_utc"],
                       new_paper_event_count=len(result["new_events"]))
        _atomic(path, payload)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command")
    parser.add_argument("reason")
    parser.add_argument("--output-dir", default="results")
    args = parser.parse_args()
    print(json.dumps(request_refresh(args.output_dir, args.command, args.reason), sort_keys=True))


if __name__ == "__main__":
    main()
