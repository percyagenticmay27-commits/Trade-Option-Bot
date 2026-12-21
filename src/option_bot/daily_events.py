"""Once-per-trading-day event collection, separate from quote-sensitive scans."""
import fcntl
import json
import os
from pathlib import Path
from option_bot.config import ConfigError
from option_bot.scheduled_events import apply_scheduled_event_policy

MAX_DAILY_COLLECTION_ATTEMPTS = 4

def _write(path,payload):
    tmp=path.with_suffix(".json.tmp")
    with tmp.open("w") as handle:
        json.dump(payload,handle,indent=2,sort_keys=True)
        handle.write("\n");handle.flush();os.fsync(handle.fileno())
    os.replace(tmp,path)

def daily_event_report(output_dir, trade_date, *, collect=None, retrieved_at=None):
    root=Path(output_dir);root.mkdir(parents=True,exist_ok=True)
    path=root/"option_001_events.json"
    with (root/".option_daily_events.lock").open("a") as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
        try:
            report=json.loads(path.read_text())
        except (OSError,ValueError):
            report={}
        current_report = report.get("trade_date") == trade_date
        if current_report and report.get("daily_collection_status") == "AVAILABLE":
            updated = apply_scheduled_event_policy(report)
            if updated != report:
                _write(path, updated)
            return updated
        if collect is None:
            if current_report:
                raise ConfigError("DAILY_EVENT_REPORT_UNAVAILABLE")
            raise ConfigError("DAILY_EVENT_REPORT_MISSING_OR_STALE: run events-once before refreshing quotes")
        prior_attempts = int(report.get("daily_collection_attempt", 1)) if current_report else 0
        if prior_attempts >= MAX_DAILY_COLLECTION_ATTEMPTS:
            raise ConfigError("DAILY_EVENT_COLLECTION_ATTEMPTS_EXHAUSTED")
        attempt = prior_attempts + 1
        marker={"trade_date":trade_date,"retrieved_at_et":retrieved_at.isoformat(),
                "daily_collection_status":"UNAVAILABLE","daily_collection_attempt":attempt,
                "event_gate":"UNAVAILABLE","scheduled_calendar_status":"UNAVAILABLE","symbols":[],
                "reason_codes":["DAILY_EVENT_COLLECTION_INCOMPLETE"],
                "paper_only":True,"order_submission_enabled":False}
        # Persist each scheduled attempt before its network request.
        _write(path,marker)
        try:
            report=collect()
        except (OSError,ValueError) as exc:
            marker["reason_codes"]=["DAILY_EVENT_COLLECTION_FAILED"]
            marker["error_type"]=type(exc).__name__
            _write(path,marker)
            raise ConfigError("DAILY_EVENT_COLLECTION_FAILED") from exc
        report={**report,"trade_date":trade_date,"retrieved_at_et":retrieved_at.isoformat(),
                "daily_collection_status":"AVAILABLE","daily_collection_attempt":attempt,
                "paper_only":True,"order_submission_enabled":False}
        report = apply_scheduled_event_policy(report)
        _write(path,report)
        return report
