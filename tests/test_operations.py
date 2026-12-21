"""Failure injection for unattended paper collection, isolation and truthful health."""
import asyncio, copy, json
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace
import pytest
from option_bot.operations import (BOOKS,ET,phase,validate_document,publish_capture,
                                  write_lane,status_report,attach_health,held_positions)
from option_bot.local_paper import FLAGS,_atomic
NOW=datetime(2026,12,21,15,0,20,tzinfo=timezone.utc)
CONFIG={"entry_start":"09:45","entry_end":"12:00","mandatory_exit":"15:30"}

def document(*,count=53):
    current=[datetime(2026,12,21,14,30,tzinfo=timezone.utc)+timedelta(minutes=5*i) for i in range(6)]
    # Prior-session warmup is distinct from current-session completion.
    prior=[datetime(2026,12,18,14,30,tzinfo=timezone.utc)+timedelta(minutes=5*i) for i in range(78)]
    if count>84:
        prior=[datetime(2026,12,day,14,30,tzinfo=timezone.utc)+timedelta(minutes=5*i)
               for day in (10,11,14,15,16,17,18) for i in range(78)]
    stamps=(prior+current)[-count:]
    bars=[{"timestamp":t.isoformat(),"open":"100","high":"102","low":"99","close":"101","volume":100} for t in stamps]
    symbols={}
    for s in ("SPX","XSP"):
        contracts=[]
        for right in ("call","put"):
            q={"instrument_id":s+right,"updated_at":NOW.isoformat(),
               "bid_price":"1","ask_price":"1.1","bid_size":10,"ask_size":10,"mark_price":"1.05",
               "delta":".2" if right=="call" else "-.2","gamma":".01","theta":"-.1",
               "vega":".1","rho":".01","implied_volatility":".2","volume":100,"open_interest":100}
            contracts.append({"symbol":s+right,"instrument_id":s+right,
               "chain_symbol":"SPXW" if s=="SPX" else s,"settle_on_open":False,
               "trade_value_multiplier":"100","exercise_style":"european","expiration_date":"2026-12-21",
               "type":right,"strike_price":"100","quote":q})
        symbols[s]={"bar_source_symbol":"SPY","bars":copy.deepcopy(bars),"contracts":contracts}
    return {**FLAGS,"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,
      "generated_at_utc":NOW.isoformat(),"symbols":symbols,
      "market_context":{"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,
        "order_submission_enabled":False,"benchmark_bars":{"SPY":copy.deepcopy(bars),"QQQ":copy.deepcopy(bars)},
        "reference_quotes":{s:{"symbol":s,"price":"100","timestamp":NOW.isoformat()} for s in ("SPY","SPX","XSP")}}}

def plan():
    return {"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,"order_submission_enabled":False,
        "generated_at_et":NOW.isoformat(),"symbols":{s:{"candidate_option_types":["call"],
        "status":"AVAILABLE","last_completed_bar":"2026-12-21T14:55:00Z"} for s in ("SPX","XSP")}}

def setup_root(tmp_path):
    (tmp_path/"configs").mkdir()
    _atomic(tmp_path/"configs/option-001.json",CONFIG)
    (tmp_path/"results").mkdir()
    return tmp_path

def test_calendar_preserves_window_seconds_and_early_closes():
    assert phase(datetime(2026,12,21,14,45,44,tzinfo=timezone.utc),CONFIG)=="MANAGEMENT_ONLY"
    assert phase(datetime(2026,12,21,14,45,45,tzinfo=timezone.utc),CONFIG)=="ENTRY_WINDOW"
    assert phase(datetime(2026,12,21,17,0,1,tzinfo=timezone.utc),CONFIG)=="MANAGEMENT_ONLY"
    assert phase(datetime(2026,12,25,15,tzinfo=timezone.utc),CONFIG)=="MARKET_CLOSED"
    assert phase(datetime(2026,11,27,18,3,tzinfo=timezone.utc),CONFIG)=="MARKET_CLOSED"

def test_entry_gate_requires_two_current_products_and_completed_native_bars():
    assert validate_document(document(),NOW)==(True,"CURRENT")
    assert validate_document(document(),NOW,ema=True)[0] is False
    assert validate_document(document(count=450),NOW,ema=True)==(True,"CURRENT")

@pytest.mark.parametrize("damage",[
 "stale_wrapper","stale_quote","future_quote","crossed_quote","missing_greek",
 "stale_bars","duplicate_bar","missing_xsp","wrong_expiry","incomplete_bar","wrong_governance",
 "missing_benchmark","gapped_session","interpolated_bar","wrong_proxy","missing_side"])
def test_entry_failure_injection_never_passes(damage):
    d=document();s=d["symbols"]["SPX"]
    if damage=="stale_wrapper":d["generated_at_utc"]=(NOW-timedelta(seconds=61)).isoformat()
    if damage=="stale_quote":s["contracts"][0]["quote"]["updated_at"]=(NOW-timedelta(seconds=61)).isoformat()
    if damage=="future_quote":s["contracts"][0]["quote"]["updated_at"]=(NOW+timedelta(seconds=6)).isoformat()
    if damage=="crossed_quote":s["contracts"][0]["quote"]["bid_price"]="5"
    if damage=="missing_greek":s["contracts"][0]["quote"]["delta"]=None
    if damage=="stale_bars":s["bars"].pop()
    if damage=="duplicate_bar":s["bars"].append(s["bars"][-1])
    if damage=="missing_xsp":d["symbols"].pop("XSP")
    if damage=="wrong_expiry":s["contracts"][0]["expiration_date"]="2026-12-22"
    if damage=="incomplete_bar":s["bars"][-1]["timestamp"]=NOW.isoformat()
    if damage=="wrong_governance":d["live_trading_enabled"]=True
    if damage=="missing_benchmark":d["market_context"]["benchmark_bars"].pop("QQQ")
    if damage=="gapped_session":s["bars"].pop(-2)
    if damage=="interpolated_bar":s["bars"][-1]["interpolated"]=True
    if damage=="wrong_proxy":s["bar_source_symbol"]="SPX"
    if damage=="missing_side":s["contracts"].pop()
    assert validate_document(d,NOW)[0] is False

def test_rejected_capture_does_not_replace_last_good_inputs(tmp_path):
    d=document();publish_capture(tmp_path,d,plan(),NOW)
    before={p.name:p.read_bytes() for p in tmp_path.glob("*.json")}
    d["generated_at_utc"]=(NOW-timedelta(days=1)).isoformat()
    with pytest.raises(ValueError):publish_capture(tmp_path,d,plan(),NOW)
    assert {p.name:p.read_bytes() for p in tmp_path.glob("*.json")}==before

def test_every_shadow_receives_the_same_capture_without_restamping(tmp_path):
    d=document();publish_capture(tmp_path,d,plan(),NOW)
    for name in {row[1] for row in BOOKS.values()}-{"robinhood_option_research.json"}:
        r=json.loads((tmp_path/name).read_text())
        assert r==d
        assert r["symbols"]["XSP"]["contracts"][0]["quote"]["updated_at"]==NOW.isoformat()
    base=json.loads((tmp_path/"robinhood_option_research.json").read_text())
    assert {r["type"] for r in base["symbols"]["SPX"]["contracts"]}=={"call"}

def test_old_book_report_cannot_count_as_current_evaluation(tmp_path):
    from option_bot.ops_runner import book_audit
    for _,(_,_,name) in BOOKS.items():
        _atomic(tmp_path/name,{"generated_at_et":(NOW-timedelta(minutes=5)).isoformat()})
    assert all(x["status"]=="BOOK_NOT_EVALUATED" for x in book_audit(tmp_path,NOW).values())

def test_watchdog_detects_dead_worker_independently_of_healthy_ledger(tmp_path):
    for lane,status in (("entry","EVALUATED"),("management","MANAGED"),("worker","RUNNING")):
        write_lane(tmp_path,lane,status,"OK",now=NOW-timedelta(minutes=8))
    r=status_report(tmp_path,CONFIG,NOW,watchdog=True)
    assert r["status"]=="DEGRADED" and r["new_entries_blocked"]
    summary={"operational_health":"HEALTHY"};attach_health(summary,tmp_path,NOW)
    assert summary["operational_health"]=="DEGRADED"
    assert (tmp_path/"option_001_ops_alerts.jsonl").exists()

def test_entry_failure_is_visible_while_management_remains_healthy(tmp_path):
    write_lane(tmp_path,"worker","RUNNING","OK",now=NOW)
    write_lane(tmp_path,"entry","AUTH_REQUIRED","SEPARATE_SERVER_AUTH_REQUIRED",now=NOW)
    write_lane(tmp_path,"management","MANAGED","HELD_QUOTES_FRESH",now=NOW)
    r=status_report(tmp_path,CONFIG,NOW,watchdog=True)
    assert r["new_entries_blocked"] and r["entry"]["status"]=="AUTH_REQUIRED"
    assert r["management"]["status"]=="MANAGED"
    assert r["status"]=="DEGRADED"

def test_reporting_refuses_a_stale_watchdog_even_when_saved_status_is_healthy(tmp_path):
    _atomic(tmp_path/"option_001_operations.json",{"at":(NOW-timedelta(minutes=3)).isoformat(),
      "status":"MONITORING","entry":{"status":"EVALUATED"},"new_entries_blocked":False})
    s={"operational_health":"HEALTHY"}
    attach_health(s,tmp_path,NOW)
    assert s["operational_health"]=="DEGRADED"
    assert s["entry_scanning_blocked"] is True

def test_refresh_requests_retain_original_age_and_count_retries(tmp_path):
    from option_bot.refresh_queue import request_refresh
    a=request_refresh(tmp_path,"scan-once","STALE_RESEARCH_SNAPSHOT")
    b=request_refresh(tmp_path,"scan-once","STALE_RESEARCH_QUOTES")
    assert a["request_id"]==b["request_id"]
    assert a["requested_at_utc"]==b["requested_at_utc"]
    assert b["attempt_count"]==2

def test_management_request_does_not_overwrite_unfinished_entry_request(tmp_path):
    from option_bot.refresh_queue import request_refresh
    a=request_refresh(tmp_path,"scan-once","STALE_RESEARCH_SNAPSHOT")
    request_refresh(tmp_path,"manage-once","HELD_LEG_QUOTES_REQUIRED")
    assert json.loads((tmp_path/"option_001_refresh_request.json").read_text())["request_id"]==a["request_id"]
    assert (tmp_path/"option_001_management_refresh_request.json").exists()

def test_market_data_client_rejects_an_order_even_if_server_advertises_it():
    from option_bot.ops_mcp import ReadOnlySession
    called=[]
    client=ReadOnlySession(SimpleNamespace(call_tool=lambda *a:called.append(a)),{})
    with pytest.raises(ValueError,match="ALLOWLIST"):
        asyncio.run(client.call("place_option_order",{}))
    assert not called

def test_provider_envelope_and_quote_mapping_preserve_original_fields():
    from option_bot.ops_collector import data,quote_map,native_bars
    q=document()["symbols"]["SPX"]["contracts"][0]["quote"]
    assert quote_map({"data":{"results":[{"quote":q}]}})=={q["instrument_id"]:q}
    with pytest.raises(ValueError):native_bars({"interval":"minute","bounds":"regular"},NOW)
    assert data({"data":{"data":{"results":[]}}})=={"results":[]}

def test_management_lane_runs_while_entry_collection_is_stuck(tmp_path,monkeypatch):
    from option_bot import ops_service as service
    root=setup_root(tmp_path);supervisor=service.Supervisor(root);called=[]
    monkeypatch.setattr(service,"phase",lambda *a:"ENTRY_WINDOW")
    async def exercise():
        done=asyncio.Event()
        async def collect(lane):
            if lane=="entry":await asyncio.Event().wait()
            return {},{}
        async def runner(mode,*args,**kwargs):
            called.append(mode);done.set();return 0
        supervisor.collect=collect;supervisor.runner=runner
        a=asyncio.create_task(supervisor.entry_loop());b=asyncio.create_task(supervisor.management_loop())
        await asyncio.wait_for(done.wait(),1)
        a.cancel();b.cancel()
        await asyncio.gather(a,b,return_exceptions=True)
    asyncio.run(exercise())
    assert called==["manage"]

def test_unknown_scan_timeout_pauses_entries_before_any_retry(tmp_path,monkeypatch):
    from option_bot import ops_service as service
    root=setup_root(tmp_path);supervisor=service.Supervisor(root)
    class Proc:
        pid=999999999
        async def wait(self):await asyncio.Event().wait()
    async def create(*args,**kw):return Proc()
    monkeypatch.setattr(service.asyncio,"create_subprocess_exec",create)
    monkeypatch.setattr(service.os,"killpg",lambda *a:None)
    # The process teardown waits are mocked only after the initial real timeout.
    actual=asyncio.wait_for
    calls=[]
    async def wait_for(coro,timeout):
        calls.append(timeout)
        return await actual(coro,0.001)
    monkeypatch.setattr(service.asyncio,"wait_for",wait_for)
    # The final reap should finish after SIGKILL.
    count=[0]
    async def reap(self):
        count[0]+=1
        if count[0]<3:await asyncio.Event().wait()
        return -9
    monkeypatch.setattr(Proc,"wait",reap)
    with pytest.raises(TimeoutError):
        asyncio.run(supervisor.runner("scan",timeout=.001))
    r=json.loads((root/"results/operations/control.json").read_text())
    assert r["entries_paused"] and r["reason"]=="RECONCILE_UNKNOWN_LOCAL_CYCLE_RESULT"

def test_missing_authorization_reports_blocked_entry_without_a_scan(tmp_path,monkeypatch):
    from option_bot import ops_service as service
    root=setup_root(tmp_path);supervisor=service.Supervisor(root)
    async def exercise():
        with pytest.raises(PermissionError):await supervisor.collect("entry")
    asyncio.run(exercise())
    supervisor.fail("entry",PermissionError("NO_AUTH"))
    r=json.loads((root/"results/option_001_ops_entry.json").read_text())
    assert r["status"]=="AUTH_REQUIRED"
    assert all(x["status"]=="DATA_UNAVAILABLE" for x in r["books"].values())


def test_collector_uses_verified_symbol_fallback_and_opaque_cursor(tmp_path):
    from option_bot.ops_collector import Collector
    seen=[]
    async def call(name,args):
        seen.append((name,args))
        if name=="get_option_chains":
            return {"data":{"chains":[{"id":"native-chain","symbol":"SPXW","settle_on_open":False,
              "can_open_position":True,"expiration_dates":["2026-12-21"],"trade_value_multiplier":"100"}]}}
        assert name=="get_option_instruments" and "tradability" not in args
        if "chain_id" in args:return {"data":{"instruments":[]}}
        right=args["type"]
        row={"id":right+str(args.get("cursor","first")),"chain_id":"native-chain","chain_symbol":"SPXW",
          "expiration_date":"2026-12-21","type":right,"state":"active","tradability":"tradable","strike_price":"100"}
        return {"data":{"instruments":[row],"next":None if args.get("cursor") else "opaque-second"}}
    c=Collector(tmp_path,call,clock=lambda:NOW)
    got=asyncio.run(c.discover("SPX","2026-12-21"))
    assert len(got)==4
    assert any(args.get("cursor")=="opaque-second" for _,args in seen)
    assert all(r["chain_symbol"]=="SPXW" for r in got)

def test_held_exits_do_not_depend_on_entry_greeks_or_volume():
    from option_bot.ops_collector import executable_quote,fresh_quote
    q={"instrument_id":"held-id","updated_at":NOW.isoformat(),
       "bid_price":"1","ask_price":"1.1","bid_size":10,"ask_size":10}
    assert executable_quote(q,NOW)
    assert not fresh_quote(q,NOW)
    q["updated_at"]=(NOW-timedelta(seconds=61)).isoformat()
    assert not executable_quote(q,NOW)

def test_quote_requests_remain_bounded_and_reject_unrequested_ids(tmp_path):
    from option_bot.ops_collector import Collector
    seen=[]
    async def call(name,args):
        seen.append(args["instrument_ids"])
        return {"data":{"results":[{"quote":{"instrument_id":i,"updated_at":NOW.isoformat()}} for i in args["instrument_ids"]]}}
    c=Collector(tmp_path,call,clock=lambda:NOW)
    got=asyncio.run(c.quotes([str(i) for i in range(45)]))
    assert len(got)==45 and [len(a) for a in seen]==[20,20,5]

def test_complete_provider_to_publication_roundtrip_preserves_native_evidence(tmp_path):
    from option_bot.ops_collector import Collector
    from option_bot.research_gate import validate_research_snapshot
    root=tmp_path/"results";root.mkdir()
    d=document(count=450);source=d["symbols"]["SPX"]["bars"];calls=[]
    instruments={}
    async def call(name,args):
        calls.append(name)
        if name=="get_equity_historicals":
            bars=[{"begins_at":b["timestamp"],"open_price":b["open"],"high_price":b["high"],
              "low_price":b["low"],"close_price":b["close"],"volume":b["volume"],"session":"reg","interpolated":False} for b in source]
            return {"data":{"results":[{"symbol":s,"interval":"5minute","bounds":"regular","bars":bars} for s in ("SPY","QQQ")]}}
        if name=="get_option_chains":
            s=args["underlying_symbol"]
            return {"data":{"chains":[{"id":s,"symbol":"SPXW" if s=="SPX" else s,"settle_on_open":False,
              "can_open_position":True,"expiration_dates":["2026-12-21"],"trade_value_multiplier":"100"}]}}
        if name=="get_option_instruments":
            s=args["chain_id"];right=args["type"];items=[]
            for i in range(2):
                ident=s+right+str(i)
                instruments[ident]={**d["symbols"][s]["contracts"][0]["quote"],"instrument_id":ident}
                items.append({"id":ident,"chain_id":s,"chain_symbol":"SPXW" if s=="SPX" else s,
                 "expiration_date":"2026-12-21","type":right,"state":"active","tradability":"tradable","strike_price":str(100+i)})
            return {"data":{"instruments":items}}
        if name=="get_indexes":
            return {"data":{"indexes":[{"id":s,"symbol":s} for s in ("SPX","XSP")]}}
        if name=="get_equity_quotes":
            return {"data":{"results":[{"quote":{"symbol":s,"last_trade_price":"100","venue_last_trade_time":NOW.isoformat(),
              "state":"active","has_traded":True}} for s in ("SPY","QQQ")]}}
        if name=="get_index_quotes":
            return {"data":{"quotes":[{"symbol":s,"instrument_id":s,"value":"100","venue_timestamp":NOW.isoformat(),"state":"active"} for s in ("SPX","XSP")]}}
        if name=="get_option_quotes":
            return {"data":{"results":[{"quote":instruments[i]} for i in args["instrument_ids"]]}}
        raise AssertionError(name)
    c=Collector(root,call,clock=lambda:NOW)
    capture,plans=asyncio.run(c.entry())
    assert validate_document(capture,NOW,ema=True)==(True,"CURRENT")
    publish_capture(root,capture,plans,NOW)
    assert validate_research_snapshot(root/"robinhood_option_research.json",now=NOW)==(True,"CURRENT")
    assert capture["symbols"]["SPX"]["bars"][-1]["timestamp"]==source[-1]["timestamp"]
    assert capture["acquisition"]["coverage"]["XSP"]["full_universe_quotes"] is True
    private=tmp_path/".ops-private/raw"
    assert len(list(private.glob("*.json")))==1
    assert not (root/"operations/private").exists()
    assert set(calls).issubset({"get_equity_historicals","get_option_chains","get_option_instruments",
      "get_indexes","get_equity_quotes","get_index_quotes","get_option_quotes"})

def test_management_collects_every_book_and_retains_missing_quote_failure(tmp_path):
    from option_bot.ops_collector import Collector
    root=tmp_path/"results";root.mkdir()
    p={"symbol":"XSP","paper_only":True,"product":{"multiplier":100,"exercise_style":"EUROPEAN"},
      "legs":[{"instrument_id":"held","contract_symbol":"held-name","right":"CALL","strike":"100","expiration":"2026-12-21"}]}
    _atomic(root/BOOKS["vwap_linreg20"][0],{"paper_only":True,"open":[p]})
    async def call(name,args):return {"data":{"results":[]}}
    c=Collector(root,call,clock=lambda:NOW)
    books,acq=asyncio.run(c.management())
    assert set(books)==set(BOOKS)
    assert books["vwap_linreg20"]["issues"]==["HELD_LEG_QUOTES_UNAVAILABLE"]
    assert all(x["document"]["collection_scope"]=="HELD_LEG_MANAGEMENT_ONLY" for x in books.values())
    assert acq["held_leg_count"]==1

def test_fresh_data_and_live_watchdog_make_readiness_explicit(tmp_path):
    write_lane(tmp_path,"entry","EVALUATED","OK",now=NOW,source_acquired_at=NOW.isoformat())
    write_lane(tmp_path,"management","MANAGED","OK",now=NOW)
    write_lane(tmp_path,"worker","RUNNING","OK",now=NOW)
    good=status_report(tmp_path,CONFIG,NOW,watchdog=True)
    assert good["new_entries_blocked"] is False
    old=status_report(tmp_path,CONFIG,NOW+timedelta(seconds=61),watchdog=True)
    assert old["new_entries_blocked"] is True

def test_idle_after_close_is_not_misreported_as_a_missed_entry(tmp_path):
    for lane,status in (("entry","EVALUATED"),("management","MANAGED"),("worker","RUNNING")):
        write_lane(tmp_path,lane,status,"OK",now=NOW)
    closed=NOW.replace(hour=22)
    write_lane(tmp_path,"worker","RUNNING","OK",now=closed)
    r=status_report(tmp_path,CONFIG,closed,watchdog=True)
    assert r["phase"]=="MARKET_CLOSED" and r["status"]=="MARKET_CLOSED"

def test_new_credentials_and_checkpoint_are_outside_served_results(tmp_path):
    from option_bot.ops_service import Supervisor
    root=setup_root(tmp_path);s=Supervisor(root)
    assert s.private==root/".ops-private"
    assert s.private.stat().st_mode&0o777==0o700


def test_provider_failure_still_runs_quote_unavailable_management_bookkeeping(tmp_path,monkeypatch):
    from option_bot import ops_service as service
    root=setup_root(tmp_path);supervisor=service.Supervisor(root);observed=[]
    monkeypatch.setattr(service,"phase",lambda *a:"ENTRY_WINDOW")
    async def exercise():
        done=asyncio.Event()
        async def collect(lane):raise ConnectionError("provider down")
        async def runner(mode,staged,*args,**kwargs):
            d=json.loads(Path(staged).read_text());observed.append((mode,d));done.set();return 0
        supervisor.collect=collect;supervisor.runner=runner
        task=asyncio.create_task(supervisor.management_loop())
        await asyncio.wait_for(done.wait(),1)
        await asyncio.sleep(0)
        task.cancel();await asyncio.gather(task,return_exceptions=True)
    asyncio.run(exercise())
    assert observed[0][0]=="manage"
    for b in observed[0][1]["books"].values():
        assert b["document"]["symbols"]=={}
        assert b["document"]["collection_scope"]=="MANAGEMENT_PROVIDER_FAILURE_NO_QUOTES"
        assert b["issues"]==["PROVIDER_UNAVAILABLE"]
    r=json.loads((root/"results/option_001_ops_management.json").read_text())
    assert r["status"]=="COLLECTION_FAILED"

def test_entry_runner_blocks_before_reading_payload_when_watchdog_is_missing(tmp_path,monkeypatch):
    from option_bot import ops_runner as runner
    root=setup_root(tmp_path)
    monkeypatch.setattr(runner,"utc",lambda:NOW)
    assert runner.scan(root,root/"nonexistent-payload.json")==66
    r=json.loads((root/"results/option_001_ops_entry.json").read_text())
    assert r["status"]=="WATCHDOG_STALE"
    assert not list((root/"results").glob("*paper_ledger.json"))

def test_quote_identity_mismatch_cannot_pass_collection_gate():
    d=document();d["symbols"]["SPX"]["contracts"][0]["quote"]["instrument_id"]="different-contract"
    ok,reason=validate_document(d,NOW)
    assert not ok and reason.startswith("QUOTE_IDENTITY_MISMATCH")
