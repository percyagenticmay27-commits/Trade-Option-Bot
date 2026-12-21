from datetime import datetime,timedelta
from decimal import Decimal as D
from dataclasses import replace
from zoneinfo import ZoneInfo
from types import SimpleNamespace as NS
import json
import pytest
from option_bot.indicators import Bar
from option_bot.vwap_linreg20_signal import linreg_endpoint,evaluate,entry_guard,STRATEGY,PREFIX
from option_bot.vwap_linreg20_cycle import run_cycle
from test_reversal_shadow_cycle import configuration
ET=ZoneInfo("America/New_York")
DAY=datetime(2026,12,4,9,30,tzinfo=ET)
def fixture(bear=False):
 prior=[Bar(DAY-timedelta(days=1)+timedelta(minutes=i*5),D(100),D(101),D(99),D(100),1000) for i in range(20)]
 today=[Bar(DAY+timedelta(minutes=i*5),D(100),D(101),D(99),D(100),1000) for i in range(2)]
 # Deliberately a zero-body candle with huge wicks. Only line crossing matters.
 today.append(Bar(DAY+timedelta(minutes=10),D(101),D(110),D(90),D(101),1000))
 rows=prior+today
 if bear:rows=[replace(b,open=D(200)-b.open,high=D(200)-b.low,low=D(200)-b.high,close=D(200)-b.close) for b in rows]
 return rows,DAY+timedelta(minutes=15,seconds=20)

def test_linreg_constant_and_exact_linear_endpoint():
 assert linreg_endpoint([D(7)]*20)==7
 assert linreg_endpoint([D(i*3+2) for i in range(20)])==59

def test_linreg_known_impulse_endpoint():
 assert abs(linreg_endpoint([D(0)]*19+[D(1)])-D(13)/70)<D("1e-24")

@pytest.mark.parametrize("bear",[False,True])
def test_bull_bear_cross_and_no_candle_shape_requirement(bear):
 rows,now=fixture(bear);r=evaluate("SPX",None,rows,now)
 assert r["status"]=="SIGNAL_OBSERVED",r
 assert r["direction"]==("BEARISH" if bear else "BULLISH")
 assert r["evidence"]["candle_body_wick_filters"] is False
 assert r["evidence"]["vwap_slope_required"] is False

def test_touch_equality_not_cross(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=fixture()
 rows=[replace(b,close=D(100),open=D(100)) for b in rows]
 monkeypatch.setattr(m,"linreg_endpoint",lambda *a:D(100))
 monkeypatch.setattr(m,"session_vwap",lambda *a:[D(100)]*3)
 assert evaluate("SPX",None,rows,now)["status"]=="WAIT"

def test_already_above_without_any_session_cross_is_not_entry(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=fixture();rows=[replace(b,close=D(100),open=D(100)) for b in rows]
 monkeypatch.setattr(m,"linreg_endpoint",lambda *a:D(101))
 monkeypatch.setattr(m,"session_vwap",lambda *a:[D(100)]*3)
 assert evaluate("SPX",None,rows,now)["status"]=="WAIT"


def test_no_vwap_slope_gate(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=fixture()
 monkeypatch.setattr(m,"session_vwap",lambda *a:[D(102),D(101),D("100.1")])
 assert evaluate("SPX",None,rows,now)["direction"]=="BULLISH"

def test_future_and_incomplete_candles_cannot_repaint():
 rows,now=fixture();original=evaluate("SPX",None,rows,now)
 future=Bar(now,D(999),D(1000),D(998),D(999),1000)
 assert evaluate("SPX",None,[*rows,future],now)==original
 assert evaluate("SPX",None,rows,now-timedelta(seconds=30))["status"]!="SIGNAL_OBSERVED"

def test_history_and_session_grid_fail_closed():
 rows,now=fixture()
 assert evaluate("SPX",None,rows[-20:],now)["reason"]=="LINREG20_TWO_WINDOWS_REQUIRE_21_BARS"
 assert evaluate("SPX",None,[b for b in rows if b.timestamp!=DAY+timedelta(minutes=5)],now)["reason"]=="CURRENT_SESSION_GRID_INCOMPLETE"
 assert evaluate("SPX",None,[*rows,rows[-1]],now)["reason"]=="INVALID_OR_DUPLICATE_5MIN_GRID"

def test_previous_day_to_open_reset_does_not_create_false_cross():
 rows,now=fixture()
 assert evaluate("SPX",None,rows,DAY+timedelta(minutes=5,seconds=20))["reason"]=="TWO_CURRENT_SESSION_CLOSES_REQUIRED"

def test_stale_bar_and_invalid_values_rejected():
 rows,now=fixture()
 assert evaluate("SPX",None,rows,now+timedelta(minutes=1))["reason"]=="NEXT_BAR_ENTRY_WINDOW_MISSED"
 rows[-1]=replace(rows[-1],volume=0)
 assert evaluate("SPX",None,rows,now)["reason"]=="INVALID_OHLC_OR_VOLUME"

def guard_fixture():
 rows,now=fixture();item=evaluate("SPX",None,rows,now)
 research={"entry_open_evidence":{"SPY":{"symbol":"SPY","source":"ROBINHOOD_MCP_RESEARCH",
 "synthetic":False,"bar_start":item["evidence"]["next_bar_start"],"observed_at":now.isoformat(),"open":"101"}},
 "market_context":{"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,"order_submission_enabled":False,
 "reference_quotes":{"SPY":{"symbol":"SPY","price":"101","timestamp":now.isoformat()}}}}
 return item,research,now

@pytest.mark.parametrize("mode",["missing","wrong_side","provider_failure"])
def test_confirmed_cross_does_not_require_native_open_or_price_side(mode):
 item,research,now=guard_fixture()
 if mode=="missing":research={}
 elif mode=="wrong_side":
  research["entry_open_evidence"]["SPY"]["open"]="90"
  research["market_context"]["reference_quotes"]["SPY"]["price"]="90"
 else:
  research["entry_open_evidence"]={}
  research["native_open_collection_status"]="NATIVE_FORMING_BAR_NOT_RETURNED"
 assert entry_guard(item,research,now)==(True,"CONFIRMED_SESSION_CROSS_NO_NATIVE_OPEN_REQUIRED")

def test_entry_guard_requires_confirmed_held_cross():
 item,research,now=guard_fixture()
 item["status"]="WAIT"
 assert not entry_guard(item,research,now)[0]
 item["status"]="SIGNAL_OBSERVED";item["evidence"]["held_cross_sources"]=[]
 assert not entry_guard(item,research,now)[0]

def test_own_ledger_and_no_baseline_changes(tmp_path):
 baseline=tmp_path/"option_001_paper_ledger.json";baseline.write_text('{"sentinel":true}')
 r=run_cycle(configuration(tmp_path),tmp_path,DAY+timedelta(minutes=15),strategy=STRATEGY,allow_entries=True)
 assert r["open_count"]==0 and r["broker_submissions"]==0
 assert baseline.read_text()=='{"sentinel":true}'
 assert (tmp_path/PREFIX/(PREFIX+"_paper_ledger.json")).exists()
 assert not (tmp_path/"position_observations").exists()
 assert not (tmp_path/"vwap_two_candle_shadow").exists()

@pytest.mark.parametrize("quote_offset,expected",[(1,2),(0,0),(-40,0)])
def test_cycle_selects_fresh_post_cross_option_quotes_only(tmp_path,monkeypatch,quote_offset,expected):
 import option_bot.vwap_linreg20_cycle as cycle
 from option_bot.providers.base import Availability
 from option_bot.domain import Decision
 item,research,now=guard_fixture();rows,_=fixture()
 research.pop("entry_open_evidence",None)
 research["native_open_collection_status"]="NATIVE_FORMING_BAR_NOT_RETURNED"
 at=(datetime.fromisoformat(item['evidence']['decision_bar_close_at'])+timedelta(seconds=quote_offset)).isoformat()
 research.update(source="ROBINHOOD_MCP_RESEARCH",research_only=True,order_submission_enabled=False,generated_at_utc=now.isoformat())
 research["symbols"]={s:{"bar_source_symbol":"SPY","contracts":[
 {"instrument_id":str(i),"type":"put","quote":{"updated_at":at}} for i in [1,2]]} for s in ["SPX","XSP"]}
 (tmp_path/(PREFIX+"_research.json")).write_text(json.dumps(research))
 monkeypatch.setattr(cycle,"load_robinhood_research_bars",lambda *a:rows)
 indicators=NS(opening_range_low=D(98),previous_low=D(98),opening_range_high=D(105),previous_high=D(105),price=D(101),atr14=1)
 monkeypatch.setattr(cycle,"indicators_for_bars",lambda *a:indicators)
 monkeypatch.setattr(cycle,"load_robinhood_research_surface",lambda *a:NS(
 availability=Availability.AVAILABLE,evidence={"market_context_json":"{}","bar_source_symbol":"SPY"}))
 monkeypatch.setattr(cycle,"alignment_context",lambda *a:({},{"status":"AVAILABLE"}))
 monkeypatch.setattr(cycle,"project_structure_config",lambda config,*a:(config,{}))
 monkeypatch.setattr(cycle,"clearance_levels",lambda *a:{"support":None,"resistance":None})
 candidate=NS(candidate_id="test",legs=[NS(contract_symbol="1"),NS(contract_symbol="2")])
 monkeypatch.setattr(cycle,"SetupEvaluator",lambda **k:NS(evaluate=lambda *a:NS(
 decision=Decision.TRADE,reason_codes=[],trade_candidate=candidate)))
 seen=[]
 class Manager:
  def __init__(self,*a):pass
  def cycle(self,qualified,*a,**k):
   seen.extend(qualified)
   return dict(new_events=[],completed=[],open=[],realized_pnl="0",execution_rejections=[])
 monkeypatch.setattr(cycle,"LocalPaperSimulation",Manager)
 run_cycle(configuration(tmp_path),tmp_path,now,strategy=STRATEGY,allow_entries=True,
 events={"trade_date":now.date().isoformat(),"scheduled_calendar_status":"AVAILABLE","event_gate":"CLEAR"})
 assert len(seen)==expected

def session_fixture(closes):
 prior=[Bar(DAY-timedelta(days=1)+timedelta(minutes=i*5),D(100),D(101),D(99),D(100),1000) for i in range(20)]
 today=[Bar(DAY+timedelta(minutes=i*5),D(str(x)),D(str(x))+1,D(str(x))-1,D(str(x)),1000) for i,x in enumerate(closes)]
 return prior+today,DAY+timedelta(minutes=5*len(today),seconds=20)

def test_price_cross_alone_remains_valid_at_later_cycle(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=session_fixture([100,101,102,103])
 monkeypatch.setattr(m,"linreg_endpoint",lambda *a:D(90))
 r=evaluate("SPX",None,rows,now)
 assert r["direction"]=="BULLISH" and r["status"]=="SIGNAL_OBSERVED"
 assert r["evidence"]["held_cross_sources"]==["PRICE"]
 assert r["evidence"]["cross_reused_at_later_cycle"]
 assert r["evidence"]["original_cross_at"]==(DAY+timedelta(minutes=10)).isoformat()
 assert r["evidence"]["next_bar_start"]==(DAY+timedelta(minutes=20)).isoformat()

def test_linreg_cross_alone_remains_valid_at_later_cycle(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=session_fixture([100,100,100,100]);values=iter(map(D,[99,101,102,103]))
 monkeypatch.setattr(m,"linreg_endpoint",lambda *a:next(values))
 r=evaluate("SPX",None,rows,now)
 assert r["direction"]=="BULLISH" and r["evidence"]["held_cross_sources"]==["LINREG20"]

def test_newer_opposite_cross_replaces_earlier_cross(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=session_fixture([100,101,102,99])
 monkeypatch.setattr(m,"linreg_endpoint",lambda *a:D(90))
 r=evaluate("SPX",None,rows,now)
 assert r["direction"]=="BEARISH"
 assert r["evidence"]["original_cross_at"]==(DAY+timedelta(minutes=20)).isoformat()

def test_touching_vwap_after_cross_does_not_reuse_old_direction(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=session_fixture([100,101,102,101])
 monkeypatch.setattr(m,"linreg_endpoint",lambda *a:D(90))
 r=evaluate("SPX",None,rows,now)
 assert r["reason"]=="MOST_RECENT_SESSION_CROSS_NOT_STILL_HELD"
 assert r["evidence"]["original_cross_at"]==(DAY+timedelta(minutes=10)).isoformat()
 assert r["evidence"]["held_cross_sources"]==[]
 assert r["evidence"]["decision_bar_close_at"]==(DAY+timedelta(minutes=20)).isoformat()

def test_same_bar_opposing_crosses_wait(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=session_fixture([100,101]);values=iter(map(D,[100,99]))
 monkeypatch.setattr(m,"linreg_endpoint",lambda *a:next(values))
 assert evaluate("SPX",None,rows,now)["reason"]=="OPPOSING_PRICE_AND_LINREG_CROSSES_ON_SAME_BAR"

def test_cross_does_not_carry_into_next_session(monkeypatch):
 import option_bot.vwap_linreg20_signal as m
 rows,now=session_fixture([100,101,102])
 monkeypatch.setattr(m,"linreg_endpoint",lambda *a:D(90))
 r=evaluate("SPX",None,rows,now+timedelta(days=1))
 assert r["status"]=="WAIT" and r["reason"]=="TWO_CURRENT_SESSION_CLOSES_REQUIRED"
