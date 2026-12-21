"""Durable refresh requests with separate entry and management recovery lanes."""
import argparse, fcntl, json, uuid
from datetime import datetime, timezone
from pathlib import Path
from option_bot.local_paper import FLAGS, _atomic

def request_refresh(output_dir, command, reason):
    root=Path(output_dir);root.mkdir(parents=True,exist_ok=True)
    now=datetime.now(timezone.utc)
    path=root/("option_001_refresh_request.json" if command=="scan-once" else "option_001_management_refresh_request.json")
    with (root/".option_refresh_queue.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:previous=json.loads(path.read_text())
        except (OSError,ValueError):previous={}
        continuing=previous.get("status")=="PENDING_CONNECTOR_REFRESH" and previous.get("command")==command
        payload={**FLAGS,"schema_version":"1.1","module_id":"OPTION-001",
            "request_id":previous.get("request_id",str(uuid.uuid4())) if continuing else str(uuid.uuid4()),
            "status":"PENDING_CONNECTOR_REFRESH","command":command,"reason":reason,
            "requested_at_utc":previous.get("requested_at_utc",now.isoformat()) if continuing else now.isoformat(),
            "last_attempt_at_utc":now.isoformat(),
            "attempt_count":int(previous.get("attempt_count",0))+1 if continuing else 1,
            "required_link_id":"link_6a3586f6545081919c953dc9772415f6",
            "freshness_limit_seconds":60,
            "required_sequence":["FETCH_ACTUAL_ROBINHOOD_DATA","ATOMIC_PUBLISH","VALIDATE_FRESHNESS",command.upper()],
            "notice":"Pending requests are not collection proof; entry and management recovery are independent."}
        _atomic(path,payload)
    # Scheduled wrapper failures must be visible before a successful report render.
    from option_bot.operations import write_lane
    write_lane(root,"entry" if command=="scan-once" else "management","DATA_UNAVAILABLE",reason,
               now=now,request_id=payload["request_id"],new_entries_blocked=True)
    return payload

def complete_refresh(output_dir,result):
    command=result.get("command")
    path=Path(output_dir)/("option_001_refresh_request.json" if command=="scan-once" else "option_001_management_refresh_request.json")
    if (path.exists() and result.get("paper_execution_status")=="AVAILABLE"
        and result.get("snapshot_fresh") is True):
        with (Path(output_dir)/".option_refresh_queue.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            payload=json.loads(path.read_text())
            if payload.get("command")!=command:return
            try:
                if datetime.fromisoformat(result["generated_at_utc"].replace("Z","+00:00")) < datetime.fromisoformat(payload["last_attempt_at_utc"].replace("Z","+00:00")):return
            except (KeyError,ValueError,TypeError):return
            payload.update(status="CYCLE_COMPLETED",completed_at_utc=result["generated_at_utc"],
                           new_paper_event_count=len(result["new_events"]))
            _atomic(path,payload)

def main():
    p=argparse.ArgumentParser();p.add_argument("command");p.add_argument("reason")
    p.add_argument("--output-dir",default="results");a=p.parse_args()
    print(json.dumps(request_refresh(a.output_dir,a.command,a.reason),sort_keys=True))
if __name__=="__main__":main()
