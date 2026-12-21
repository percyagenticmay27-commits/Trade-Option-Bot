"""OPTION-001 collection/recovery supervisor. No strategy or broker execution code."""
from __future__ import annotations
import argparse, asyncio, fcntl, json, os, signal, time
from datetime import timedelta
from pathlib import Path
from option_bot.operations import (BOOKS, VERSION, utc, ET, read, phase, write_lane, status_report)
from option_bot.local_paper import _atomic
from option_bot.ops_mcp import connect, ReadOnlySession, authorize, is_auth_error
from option_bot.ops_collector import Collector
from option_bot.refresh_queue import request_refresh

class Supervisor:
    def __init__(self,root):
        self.root=Path(root);self.results=self.root/"results"
        self.private=self.root/".ops-private"
        self.private.mkdir(parents=True,exist_ok=True,mode=0o700)
        os.chmod(self.private,0o700)
        self.config=read(self.root/"configs/option-001.json")
        self.history_cache={};self.instrument_cache={};self.index_cache=None
        self.tasks=set()
    def authorized(self):
        return (self.private/"market_data_only_authorized.json").exists()
    async def runner(self,mode,staged=None,timeout=120):
        args=[str(self.root/".venv/bin/python"),"-m","option_bot.ops_runner",mode,"--root",str(self.root)]
        if staged:args+=["--input",str(staged)]
        proc=await asyncio.create_subprocess_exec(*args,cwd=self.root,
            stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True)
        try:return await asyncio.wait_for(proc.wait(),timeout)
        except asyncio.TimeoutError:
            try:os.killpg(proc.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:await asyncio.wait_for(proc.wait(),10)
            except asyncio.TimeoutError:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                await proc.wait()
            if mode=="scan":
                _atomic(self.results/"operations/control.json",{
                    "entries_paused":True,"reason":"RECONCILE_UNKNOWN_LOCAL_CYCLE_RESULT",
                    "at":utc().isoformat(),"paper_only":True})
            raise TimeoutError("PAPER_RUNTIME_TIMEOUT")
    async def collect(self,lane):
        if not self.authorized():raise PermissionError("SERVER_OAUTH_REQUIRED")
        async with connect(self.private) as session:
            ro=await ReadOnlySession.create(session)
            collector=Collector(self.results,ro.call)
            if lane=="entry":
                collector.bar_cache=self.history_cache
                collector.instruments=self.instrument_cache
                collector.indexes=self.index_cache
                try:
                    d=await collector.entry()
                    return d
                finally:
                    self.history_cache=collector.bar_cache
                    self.instrument_cache=collector.instruments
                    self.index_cache=collector.indexes
            return await collector.management()
    def fail(self,lane,exc):
        auth=isinstance(exc,PermissionError) or is_auth_error(exc)
        status="AUTH_REQUIRED" if auth else "COLLECTION_FAILED"
        # Allowlisted validation codes are safe; arbitrary provider error bodies never reach reports.
        reason="SEPARATE_SERVER_AUTH_REQUIRED" if auth else "PROVIDER_OR_VALIDATION_FAILURE"
        if isinstance(exc,ValueError) and str(exc).split(":")[0] in {
            "COMPLETED_BARS_STALE_OR_GAPPED","STALE_RESEARCH_QUOTES","BOTH_SHADOW_OPTION_SIDES_REQUIRED",
            "RESEARCH_GOVERNANCE_INVALID","NATIVE_SPY_BARS_REQUIRED","BAR_WARMUP_INCOMPLETE",
            "VERIFIED_PM_CHAIN_UNAVAILABLE","NO_NATIVE_CONTRACTS","PROVIDER_TOOL_FAILED",
            "RAW_PROVIDER_REQUIRES_UNSUPPORTED_LINK_SELECTION","REQUIRED_MARKET_DATA_TOOLS_UNAVAILABLE"}:
            reason=str(exc)
        if lane=="entry":request_refresh(self.results,"scan-once",reason)
        write_lane(self.results,lane,status,reason,error_type=type(exc).__name__,
                   books={b:{"status":"DATA_UNAVAILABLE","reason":reason} for b in BOOKS})
        status_report(self.results,self.config)
    async def entry_loop(self):
        completed=None;attempts=0;last_bucket=None
        while True:
            now=utc()
            if phase(now,self.config)!="ENTRY_WINDOW":
                await asyncio.sleep(5);continue
            bucket=int((now.timestamp()-8)//300)
            if bucket!=last_bucket:attempts=0;last_bucket=bucket
            control=read(self.results/"operations/control.json",{}) or {}
            if control.get("entries_paused"):
                write_lane(self.results,"entry","RECONCILIATION_REQUIRED","ENTRIES_PAUSED_BY_CONTROL")
                await asyncio.sleep(30);continue
            persisted=read(self.results/"option_001_ops_entry_checkpoint.json",{}) or {}
            if completed==bucket or persisted.get("completed_bucket")==bucket or attempts>=3:
                await asyncio.sleep(5);continue
            attempts+=1
            write_lane(self.results,"entry","COLLECTING","FRESH_ENTRY_COLLECTION_IN_PROGRESS",attempt=attempts)
            try:
                document,plan=await asyncio.wait_for(self.collect("entry"),150)
            except Exception as exc:
                self.fail("entry",exc)
                await asyncio.sleep(min(15*2**(attempts-1),60));continue
            # Publication and revalidation happen under the paper runtime lock.
            staged=self.private/"entry-stage.json"
            _atomic(staged,{"document":document,"plan":plan});os.chmod(staged,0o600)
            try:
                code=await self.runner("scan",staged)
                if code==75:
                    await asyncio.sleep(3);continue
                if code==66:
                    # Freshness lost while waiting for runtime: recollect before any retry.
                    await asyncio.sleep(5);continue
                if code:
                    write_lane(self.results,"entry","CYCLE_FAILED","PAPER_SCAN_EXIT_"+str(code))
                completed=bucket
                _atomic(self.results/"option_001_ops_entry_checkpoint.json",{
                    "completed_bucket":bucket,"at":utc().isoformat(),"exit_code":code})
            except TimeoutError:
                write_lane(self.results,"entry","RECONCILIATION_REQUIRED","SCAN_TIMEOUT_RECONCILE_BEFORE_RETRY")
                completed=bucket
            finally:staged.unlink(missing_ok=True)
    async def management_loop(self):
        while True:
            started=time.monotonic()
            if phase(utc(),self.config)=="MARKET_CLOSED":
                await asyncio.sleep(10);continue
            try:
                books,acquisition=await asyncio.wait_for(self.collect("management"),75)
                staged=self.private/"management-stage.json"
                _atomic(staged,{"books":books,"acquisition":acquisition});os.chmod(staged,0o600)
                try:
                    code=await self.runner("manage",staged,timeout=90)
                    if code==75:
                        write_lane(self.results,"management","DATA_UNAVAILABLE","MANAGEMENT_RUNTIME_BUSY_RETRY_PENDING")
                    if code not in (0,75):
                        write_lane(self.results,"management","CYCLE_FAILED","PAPER_MANAGEMENT_EXIT_"+str(code))
                finally:staged.unlink(missing_ok=True)
            except Exception as exc:
                self.fail("management",exc)
                # Missing quotes must still reach calendar/time-exit bookkeeping.
                # This envelope contains no cached prices or manufactured fills.
                try:
                    from option_bot.operations import held_positions
                    from option_bot.local_paper import FLAGS
                    held=held_positions(self.results)
                    books={book:{"document":{**FLAGS,"source":"ROBINHOOD_MCP_RESEARCH",
                        "research_only":True,"generated_at_utc":utc().isoformat(),"symbols":{},
                        "collection_scope":"MANAGEMENT_PROVIDER_FAILURE_NO_QUOTES"},
                        "issues":["PROVIDER_UNAVAILABLE"],"open_count":len(held[book])} for book in BOOKS}
                    staged=self.private/"management-failure-stage.json"
                    _atomic(staged,{"books":books,"acquisition":{"status":"PROVIDER_UNAVAILABLE","quotes_received":0}})
                    os.chmod(staged,0o600)
                    try:await self.runner("manage",staged,timeout=90)
                    finally:staged.unlink(missing_ok=True)
                except Exception:
                    pass
                # Retain the provider/auth failure even if calendar bookkeeping succeeded.
                self.fail("management",exc)
            await asyncio.sleep(max(1,30-(time.monotonic()-started)))
    async def events_loop(self):
        while True:
            local=utc().astimezone(ET);report=read(self.results/"option_001_events.json",{}) or {}
            from option_bot.session_expiration import _calendar
            if (_calendar(local.year).is_session(local.date().isoformat())
                and (9,15)<=(local.hour,local.minute)<(12,0)
                and (report.get("trade_date")!=local.date().isoformat() or report.get("daily_collection_status")!="AVAILABLE")):
                try:
                    code=await self.runner("events",timeout=180)
                    write_lane(self.results,"events","AVAILABLE" if code==0 else "DATA_UNAVAILABLE",
                               "EVENT_COLLECTION_COMPLETED" if code==0 else "EXISTING_EVENT_GATE_NOT_READY")
                except TimeoutError:write_lane(self.results,"events","DATA_UNAVAILABLE","EVENT_COLLECTION_TIMEOUT")
            await asyncio.sleep(60)
    async def heartbeat_loop(self):
        next_keepalive=0
        while True:
            write_lane(self.results,"worker","RUNNING","SUPERVISOR_HEARTBEAT",pid=os.getpid())
            if not self.authorized():
                for lane in ("entry","management"):
                    write_lane(self.results,lane,"AUTH_REQUIRED","SEPARATE_SERVER_AUTH_REQUIRED",
                        books={b:{"status":"DATA_UNAVAILABLE","reason":"SEPARATE_SERVER_AUTH_REQUIRED"} for b in BOOKS})
            status_report(self.results,self.config)
            if phase(utc(),self.config)=="MARKET_CLOSED" and self.authorized() and time.monotonic()>=next_keepalive:
                # Initialization only; no quote/history requests off-session.
                next_keepalive=time.monotonic()+1800
                try:
                    async with connect(self.private):pass
                except Exception as exc:
                    if is_auth_error(exc):self.fail("entry",exc)
            await asyncio.sleep(10)
    async def run(self):
        lock=(self.results/".option_ops_service.lock").open("a")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # A worker restart must not advertise an old management heartbeat as current.
        for lane in ("entry","management"):
            write_lane(self.results,lane,"STARTING","AWAITING_CURRENT_COLLECTION")
        await asyncio.gather(self.entry_loop(),self.management_loop(),
                             self.events_loop(),self.heartbeat_loop())

def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=str(Path(__file__).resolve().parents[2]))
    p.add_argument("--authorize",action="store_true")
    p.add_argument("--diagnose",action="store_true")
    a=p.parse_args(argv);root=Path(a.root)
    private=root/".ops-private"
    try:
        if a.authorize:asyncio.run(authorize(private))
        elif a.diagnose:
            marker=read(private/"market_data_only_authorized.json",{}) or {}
            write_lane(root/"results","entry","STARTING" if marker.get("verified") else "AUTH_REQUIRED",
                       "LIVE_COLLECTION_PROOF_PENDING" if marker.get("verified") else "SEPARATE_SERVER_AUTH_REQUIRED")
            report=status_report(root/"results",read(root/"configs/option-001.json"),watchdog=True)
            print(json.dumps({"ops_version":VERSION,"status":report["status"],
                "authorized":marker.get("verified",False),"new_entries_blocked":report["new_entries_blocked"]}))
        else:asyncio.run(Supervisor(root).run())
    except Exception as exc:
        # Token and callback response bodies never go into console, logs or Git.
        print(json.dumps({"status":"AUTH_REQUIRED" if is_auth_error(exc) else "OPERATIONS_STOPPED",
                          "error_type":type(exc).__name__,"paper_only":True}),flush=True)
        return 1
    return 0

if __name__=="__main__":raise SystemExit(main())
