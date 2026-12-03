from datetime import datetime,timedelta
from decimal import Decimal as D
from dataclasses import replace
from zoneinfo import ZoneInfo
import json
import pytest
from option_bot.indicators import Bar
from option_bot.vwap_two_candle_signal import evaluate,entry_guard,STRATEGY,PREFIX
from option_bot.vwap_two_candle_cycle import run_cycle
from test_reversal_shadow_cycle import configuration
ET=ZoneInfo("America/New_York")
DAY=datetime(2026,12,4,9,30,tzinfo=ET)
def fixture(bear=False):
 def b(i,o,h,l,c):return Bar(DAY+timedelta(minutes=5*i),D(o),D(h),D(l),D(c),1000)
 rows=[b(0,"99","100","98","99"),b(1,"100","102","100","101"),
       b(2,"102","105","101.9","104.8")]
 if bear:rows=[replace(x,open=D(200)-x.open,high=D(200)-x.low,low=D(200)-x.high,close=D(200)-x.close) for x in rows]
 return rows,DAY+timedelta(minutes=15,seconds=15)
@pytest.mark.parametrize("bear",[False,True])
def test_symmetric_confirmation_without_ema_or_opening_range(bear):
 rows,now=fixture(bear);r=evaluate("SPX",None,rows,now)
 assert r["status"]=="SIGNAL_OBSERVED",r
 assert r["direction"]==("BEARISH" if bear else "BULLISH")
 assert r["evidence"]["ema_filter"] is False and r["evidence"]["opening_range_filter"] is False

def test_unfinished_candle_cannot_confirm():
 rows,now=fixture()
 assert evaluate("SPX",None,rows,now-timedelta(seconds=30))["status"]!="SIGNAL_OBSERVED"

def test_wick_only_and_equal_first_high_fail():
 rows,now=fixture()
 rows[-1]=replace(rows[-1],close=rows[-2].high)
 assert evaluate("SPX",None,rows,now)["status"]!="SIGNAL_OBSERVED"

@pytest.mark.parametrize("changes",[
 {"open":D("101"),"close":D("102.1")},
 {"low":D("97")},
 {"high":D("108")},
 {"open":D("99")},
 {"open":D("104.9")},
])
def test_body_wick_and_vwap_side_filters(changes):
 rows,now=fixture();rows[-1]=replace(rows[-1],**changes)
 assert evaluate("SPX",None,rows,now)["status"]!="SIGNAL_OBSERVED"

def test_flat_vwap_fails():
 rows,now=fixture()
 rows=[replace(b,open=D(100),high=D(101),low=D(99),close=D(100)) for b in rows]
 assert evaluate("SPX",None,rows,now)["status"]!="SIGNAL_OBSERVED"

def test_missing_opening_grid_and_duplicates_fail():
 rows,now=fixture()
 assert evaluate("SPX",None,rows[1:],now)["status"]!="SIGNAL_OBSERVED"
 assert evaluate("SPX",None,[*rows,rows[-1]],now)["reason"]=="SESSION_GRID_INCOMPLETE"

def test_late_signal_cannot_be_backfilled():
 rows,now=fixture()
 assert evaluate("SPX",None,rows,now+timedelta(minutes=1))["reason"]=="NEXT_BAR_ENTRY_WINDOW_MISSED"

def guard_fixture():
 rows,now=fixture();item=evaluate("SPX",None,rows,now)
 start=item["evidence"]["next_bar_start"]
 research={"entry_open_evidence":{"SPY":{"symbol":"SPY","source":"ROBINHOOD_MCP_RESEARCH",
 "synthetic":False,"bar_start":start,"observed_at":now.isoformat(),"open":"104.9"}},
 "market_context":{"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,"order_submission_enabled":False,
 "reference_quotes":{"SPY":{"symbol":"SPY","price":"105","timestamp":now.isoformat()}}}}
 return item,research,now

def test_missing_next_open_fails():
 item,research,now=guard_fixture()
 assert entry_guard(item,{},now)[0] is False

def test_real_next_open_and_fresh_quote_required():
 item,research,now=guard_fixture()
 assert entry_guard(item,research,now)[0] is True
 research["entry_open_evidence"]["SPY"]["open"]="90"
 assert entry_guard(item,research,now)[0] is False

def test_quote_before_confirmation_fails():
 item,research,now=guard_fixture()
 research["market_context"]["reference_quotes"]["SPY"]["timestamp"]=(now-timedelta(minutes=1)).isoformat()
 assert entry_guard(item,research,now)[0] is False

def test_synthetic_open_fails():
 item,research,now=guard_fixture();research["entry_open_evidence"]["SPY"]["synthetic"]=True
 assert entry_guard(item,research,now)[0] is False

def test_isolated_ledger_no_baseline_mutation(tmp_path):
 original=tmp_path/"option_001_paper_ledger.json";original.write_text('{"sentinel":true}')
 result=run_cycle(configuration(tmp_path),tmp_path,DAY+timedelta(minutes=30),
 strategy=STRATEGY,allow_entries=True,events={})
 assert result["open_count"]==0 and result["broker_submissions"]==0
 assert (tmp_path/PREFIX/(PREFIX+"_paper_ledger.json")).exists()
 assert original.read_text()=='{"sentinel":true}'
 assert result["quote_source_file"]==PREFIX+"_research.json"

def test_management_only_does_not_evaluate_entries(tmp_path):
 result=run_cycle(configuration(tmp_path),tmp_path,DAY+timedelta(minutes=30),
 strategy=STRATEGY,allow_entries=False,events={})
 assert all(r["status"]=="MANAGEMENT_ONLY" for r in result["results"])
 assert not result["new_events"]


def test_shadow_never_writes_shared_position_observations(tmp_path):
 run_cycle(configuration(tmp_path),tmp_path,DAY+timedelta(minutes=30),strategy=STRATEGY,allow_entries=False)
 assert not (tmp_path/"position_observations").exists()
 assert (tmp_path/PREFIX/"position_observations").is_dir()

@pytest.mark.parametrize("old_quote,expected",[(False,2),(True,0)])
def test_cycle_accepts_only_post_confirmation_leg_quotes(tmp_path,monkeypatch,old_quote,expected):
 from types import SimpleNamespace as NS
 import option_bot.vwap_two_candle_cycle as cycle
 from option_bot.providers.base import Availability
 from option_bot.domain import Decision
 item,research,now=guard_fixture();rows,_=fixture()
 quote_at=(now-timedelta(minutes=1) if old_quote else now).isoformat()
 research.update(source="ROBINHOOD_MCP_RESEARCH",research_only=True,
 order_submission_enabled=False,generated_at_utc=now.isoformat())
 research["symbols"]={s:{"bar_source_symbol":"SPY","contracts":[
 {"instrument_id":str(i),"type":"put","quote":{"updated_at":quote_at}} for i in [1,2]]} for s in ["SPX","XSP"]}
 (tmp_path/(PREFIX+"_research.json")).write_text(json.dumps(research))
 monkeypatch.setattr(cycle,"load_robinhood_research_bars",lambda *a:rows)
 indicator=NS(opening_range_low=D(98),previous_low=D(98),opening_range_high=D(105),
 previous_high=D(105),price=D("104.8"),atr14=1)
 monkeypatch.setattr(cycle,"indicators_for_bars",lambda *a:indicator)
 monkeypatch.setattr(cycle,"load_robinhood_research_surface",lambda *a:NS(
 availability=Availability.AVAILABLE,evidence={"market_context_json":"{}","bar_source_symbol":"SPY"}))
 monkeypatch.setattr(cycle,"alignment_context",lambda *a:({},{"status":"AVAILABLE"}))
 monkeypatch.setattr(cycle,"project_structure_config",lambda config,*a:(config,{}))
 monkeypatch.setattr(cycle,"clearance_levels",lambda *a:{"support":None,"resistance":None})
 candidate=NS(candidate_id="test",legs=[NS(contract_symbol="1"),NS(contract_symbol="2")])
 monkeypatch.setattr(cycle,"SetupEvaluator",lambda **k:NS(evaluate=lambda *a:NS(
 decision=Decision.TRADE,reason_codes=[],trade_candidate=candidate)))
 captured=[]
 class Manager:
  def __init__(self,*a):pass
  def cycle(self,qualified,*a,**k):
   captured.extend(qualified)
   return dict(new_events=[],completed=[],open=[],realized_pnl="0",execution_rejections=[])
 monkeypatch.setattr(cycle,"LocalPaperSimulation",Manager)
 run_cycle(configuration(tmp_path),tmp_path,now,strategy=STRATEGY,allow_entries=True,
 events={"trade_date":now.date().isoformat(),"scheduled_calendar_status":"AVAILABLE","event_gate":"CLEAR"})
 assert len(captured)==expected
