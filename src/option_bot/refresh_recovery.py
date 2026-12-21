"""Resume a blocked paper cycle after actual connector data is published.

Market collection stays in the authorized Robinhood connector. This module
never obtains credentials, calls a broker, changes quote times, or fetches news.
"""
from datetime import datetime, timezone, time
import json
from pathlib import Path
from zoneinfo import ZoneInfo
from option_bot.local_paper import FLAGS, _atomic
from option_bot.refresh_queue import request_refresh

ET = ZoneInfo("America/New_York")

def recover_cycle(source, output_dir, command, *, publish, validate, run,
                  now=None, config=None):
    if command not in {"scan-once", "manage-once", "close-all-paper"}:
        raise ValueError("UNSUPPORTED_REFRESH_COMMAND")
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    target = root / "robinhood_option_research.json"
    def observed():
        return now if now is not None else datetime.now(timezone.utc)
    result = {**FLAGS, "schema_version": "1.0", "requested_command": command,
              "generated_at_utc": observed().isoformat()}
    def finish(status, reason, executed=None, code=None):
        result.update(status=status, reason=reason, executed_command=executed,
                      exit_code=code, generated_at_utc=observed().isoformat())
        _atomic(root / "option_001_refresh_recovery.json", result)
        return result
    try:
        publish(source, target)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        reason = str(exc)
        request_refresh(root, command, reason)
        return finish("REFRESH_RETRY_REQUIRED", reason)
    allowed, reason = validate(target, now=observed(), max_age_seconds=60)
    if not allowed:
        request_refresh(root, command, reason)
        return finish("REFRESH_RETRY_REQUIRED", reason)
    config = config or {"entry_start": "09:45", "entry_end": "12:00"}
    local = observed().astimezone(ET)
    effective = command
    late = command == "scan-once" and local.time().replace(tzinfo=None) > time.fromisoformat(config["entry_end"])
    if late:
        effective = "manage-once"
    if command == "scan-once" and local.time().replace(tzinfo=None) < time.fromisoformat(config["entry_start"]):
        return finish("WAIT_ENTRY_WINDOW", "BEFORE_ENTRY_WINDOW")
    code = run(effective)
    if code == 66:
        request_refresh(root, effective, "STALE_DURING_CYCLE")
        return finish("REFRESH_RETRY_REQUIRED", "STALE_DURING_CYCLE", effective, code)
    if code != 0:
        return finish("CYCLE_FAILED", "CYCLE_EXIT_" + str(code), effective, code)
    if late:
        path = root / "option_001_refresh_request.json"
        if path.exists():
            pending = json.loads(path.read_text())
            if pending.get("command") == "scan-once":
                pending.update(status="MISSED_ENTRY_WINDOW", completed_at_utc=observed().isoformat(),
                               recovery_command=effective)
                _atomic(path, pending)
    return finish("RESUMED", "MISSED_ENTRY_WINDOW" if late else "FRESH_DATA_RETRY_COMPLETED", effective, code)
