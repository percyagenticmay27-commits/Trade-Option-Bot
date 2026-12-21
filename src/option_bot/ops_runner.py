"""Serialized operations runners reuse existing paper engines and strategy rules."""
from __future__ import annotations
import argparse, fcntl, json, os, subprocess
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from option_bot.operations import (BOOKS, ET, utc, read, stamp, phase, publish_capture,
                                   validate_document, write_lane, status_report, attach_health)
from option_bot.local_paper import LocalPaperSimulation, _atomic
from option_bot.config import OptionBotConfig
from option_bot.refresh_queue import request_refresh

def environment(root):
    return {**os.environ,"OPTION_BOT_TIMEZONE":"America/New_York",
        "OPTION_BOT_DB_PATH":str(root/"results/option_bot.sqlite3"),
        "ROBINHOOD_RESEARCH_SNAPSHOT_PATH":str(root/"results/robinhood_option_research.json")}

def paper_config(root):
    return OptionBotConfig.load(environment(root),root/"configs/option-001.json")

def book_audit(results, started, *, waiting=False):
    audit={}
    for book,(_,_,name) in BOOKS.items():
        try:
            r=read(results/name,{}) or {}
            observed=stamp(r.get("generated_at_et") or r.get("generated_at_utc"))
            if observed < started:
                raise ValueError("OLD_REPORT")
            assessments=r.get("results",[])
            missing=[x.get("reason") for x in assessments if x.get("status")=="DATA_UNAVAILABLE"]
            status="DATA_UNAVAILABLE" if missing else "EVALUATED"
            reason=";".join(sorted(set(str(x) for x in missing))) if missing else "CURRENT_CYCLE_RECORDED"
            if book=="baseline" and waiting:status="VALID_MARKET_WAIT";reason="VWAP_EMA50_TREND_CONFLICT"
            if book=="baseline_bwb" and not assessments:
                status="WAIT_PARENT_SIGNAL";reason="NO_PARENT_CANDIDATE_EVALUATED"
            if r.get("status")=="DATA_UNAVAILABLE":status="DATA_UNAVAILABLE";reason=r.get("reason")
            audit[book]={"status":status,"reason":reason,"at":observed.isoformat(),
                         "results":[{k:x.get(k) for k in ("symbol","status","reason","decision","structure_reasons")}
                                    for x in assessments]}
        except (OSError,ValueError,TypeError,KeyError):
            audit[book]={"status":"BOOK_NOT_EVALUATED","reason":"NO_CURRENT_CYCLE_REPORT"}
    return audit

def scan(root, staged):
    results=root/"results";rawconfig=read(root/"configs/option-001.json")
    now=utc()
    if phase(now,rawconfig)!="ENTRY_WINDOW":
        write_lane(results,"entry","MISSED_ENTRY_WINDOW","NO_LATE_ENTRY_REPLAY",now=now)
        return 0
    health=read(results/"option_001_operations.json",{}) or {}
    try:watchdog_fresh=-5 <= (now-stamp(health["watchdog_at"])).total_seconds() <= 120
    except (ValueError,TypeError,KeyError):watchdog_fresh=False
    if not watchdog_fresh:
        write_lane(results,"entry","WATCHDOG_STALE","INDEPENDENT_WATCHDOG_HEARTBEAT_REQUIRED",now=now)
        return 66
    control=read(results/"operations/control.json",{}) or {}
    if control.get("entries_paused"):
        write_lane(results,"entry","RECONCILIATION_REQUIRED","ENTRIES_PAUSED_BY_CONTROL",now=now)
        return 66
    capture=read(staged)
    ok,reason=validate_document(capture["document"],now)
    if not ok:
        request_refresh(results,"scan-once",reason)
        write_lane(results,"entry","DATA_UNAVAILABLE",reason,now=now)
        return 66
    publish_capture(results,capture["document"],capture["plan"],now)
    start=utc()
    env=environment(root)
    ran=subprocess.run(["bash",str(root/"scripts/run_option_bot.sh"),"scan-once"],
          cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
    if ran.returncode not in (0,2):
        write_lane(results,"entry","CYCLE_FAILED","SCAN_EXIT_"+str(ran.returncode),now=utc())
        return ran.returncode
    # VWAP has a separate ledger but must share the same scheduled entry and management.
    try:
        from option_bot.vwap_linreg20_cycle import run_cycle
        from option_bot.vwap_linreg20_signal import STRATEGY
        run_cycle(paper_config(root),results,utc().astimezone(ET),strategy=STRATEGY,
                  allow_entries=True,events=read(results/"option_001_scan_events.json",{}))
    except (OSError,ValueError,TypeError,KeyError,ArithmeticError):
        # Do not preserve an old healthy report as this cycle's result.
        _atomic(results/"vwap_linreg20_shadow_latest.json",
                {"generated_at_et":utc().astimezone(ET).isoformat(),"status":"DATA_UNAVAILABLE",
                 "reason":"VWAP_CYCLE_FAILED","paper_only":True,"broker_submissions":0})
    wait=read(results/"option_001_direction_wait.json",{}) or {}
    waiting=False
    try:waiting=stamp(wait["observed_at_utc"])>=start
    except (KeyError,ValueError,TypeError):pass
    audit=book_audit(results,start,waiting=waiting)
    bad=any(d["status"] in {"DATA_UNAVAILABLE","BOOK_NOT_EVALUATED"} for d in audit.values())
    status="CYCLE_FAILED" if bad or ran.returncode else "VALID_MARKET_WAIT" if waiting else "EVALUATED"
    reason="PER_BOOK_FAILURE_REQUIRES_REVIEW" if bad else "CURRENT_ENTRY_CYCLE_VERIFIED"
    write_lane(results,"entry",status,reason,now=utc(),books=audit,
        source_acquired_at=capture["document"]["generated_at_utc"],
        raw_acquisition=capture["document"].get("acquisition"),
        completed_bar_through=(stamp(capture["document"]["symbols"]["SPX"]["bars"][-1]["timestamp"])).isoformat())
    # Complete only this fresh entry request, never a management-only success.
    pending=read(results/"option_001_refresh_request.json",{})
    if not bad and pending and pending.get("command")=="scan-once":
        pending.update(status="CYCLE_COMPLETED",completed_at_utc=utc().isoformat(),
                       recovery_status=status)
        _atomic(results/"option_001_refresh_request.json",pending)
    return 0

def manage(root, staged):
    from option_bot.live_scan import refresh_paper_reports
    from option_bot.strategy_comparison import write_comparison
    results=root/"results";capture=read(staged);now=utc().astimezone(ET)
    config=paper_config(root);reports={};bad=False;baseline=None
    for book,(ledger,_,_) in BOOKS.items():
        item=capture["books"][book]
        output=root/".ops-private/management"/(book+".json")
        _atomic(output,item["document"])
        try:
            selected=config
            if book in {"baseline_bwb","early_bwb"}:
                selected=replace(config,max_loss_per_trade=min(config.max_loss_per_trade,Decimal(100)),
                                 spx_max_loss_per_trade=min(config.spx_max_loss_per_trade,Decimal(100)))
            manager=LocalPaperSimulation(selected);manager.path=results/ledger
            result=manager.cycle((),output,now,allow_entries=False)
            reports[book]={"status":result["paper_execution_status"],
                "open_count":len(result["open"]),"new_events":result["new_events"],
                "reasons":result["paper_execution_reasons"],
                "collection_issues":item["issues"],
                "quote_snapshot_at":item["document"].get("generated_at_utc")}
            bad|=bool(item["issues"]) or result["paper_execution_status"]=="DEGRADED"
            if book=="baseline":baseline=result
        except (OSError,ValueError,TypeError,KeyError,ArithmeticError):
            reports[book]={"status":"DATA_UNAVAILABLE","reason":"PAPER_MANAGEMENT_FAILED"}
            bad=True
    if baseline is not None:
        baseline["command"]="manage-once"
        refresh_paper_reports(results,baseline)
    write_comparison(results,now)
    write_lane(results,"management","DATA_UNAVAILABLE" if bad else "MANAGED",
        "HELD_QUOTE_OR_BOOK_FAILURE" if bad else "ALL_EIGHT_BOOK_MANAGERS_COMPLETED",
        now=utc(),books=reports,acquisition=capture.get("acquisition"))
    return 0

def refresh_summary(root):
    results=root/"results";path=results/"option_001_summary.json"
    summary=read(path)
    if summary:
        attach_health(summary,results)
        _atomic(path,summary)
        try:
            from option_bot.reporting import ReportBundle
            from option_bot.dashboard import DashboardRenderer
            leaderboard=read(results/"option_001_leaderboard.json",{"leaderboard":[]})
            positions=read(results/"option_001_positions.json",{})
            experience=read(results/"option_001_experience.json",{})
            bundle=ReportBundle(summary,leaderboard["leaderboard"],positions,experience)
            target=results/"option_001_dashboard.html"
            # A failed render must not leave half an HTML response.
            temp=target.with_suffix(".ops.tmp")
            temp.write_text(DashboardRenderer().render(bundle));os.replace(temp,target)
        except (OSError,ValueError,TypeError,KeyError):pass

def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["scan","manage","watchdog","events"])
    p.add_argument("--root",default=str(Path(__file__).resolve().parents[2]))
    p.add_argument("--input")
    args=p.parse_args(argv);root=Path(args.root);results=root/"results"
    results.mkdir(parents=True,exist_ok=True)
    if args.mode=="watchdog":
        d=status_report(results,read(root/"configs/option-001.json"),watchdog=True)
        refresh_summary(root)
        print(json.dumps({"status":d["status"],"phase":d["phase"],"new_entries_blocked":d["new_entries_blocked"]}))
        return 0
    if args.mode=="events":
        return subprocess.run([str(root/".venv/bin/python"),"-m","option_bot.cli",
            "events-once","--config",str(root/"configs/option-001.json")],
            cwd=root,env=environment(root),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode
    with (results/".option_ops_runtime.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 75
        code=scan(root,args.input) if args.mode=="scan" else manage(root,args.input)
        status_report(results,read(root/"configs/option-001.json"))
        refresh_summary(root)
        return code

if __name__=="__main__":raise SystemExit(main())
