from dataclasses import replace
from decimal import Decimal as D
from datetime import datetime
from zoneinfo import ZoneInfo
from option_bot.bwb_structures import generate
from option_bot.providers.base import OptionSurface,Availability
from option_bot.structures import StructureConfig
from option_bot.domain import StructureType
from test_structures import contract,evidence
import pytest

@pytest.mark.parametrize('bias,right,strikes,deltas',[
 ('BULLISH','PUT',(318,320,321),(-.04,-.20,-.30)),
 ('BEARISH','CALL',(339,340,342),(.30,.20,.04))])
def test_directional_butterfly_exact_risk(bias,right,strikes,deltas):
 chain=tuple(contract(right,k,d,*q) for k,d,q in zip(strikes,deltas,[('.09','.10'),('.59','.60'),('.68','.70')]))
 # Mirror quote ordering for call side: lower call is the expensive wing.
 if right=='CALL':chain=(replace(chain[0],bid='.68',ask='.70'),chain[1],replace(chain[2],bid='.09',ask='.10'))
 chain=tuple(replace(x,product=replace(x.product,symbol='XSP')) for x in chain)
 import json
 surface=OptionSurface('XSP','2026-09-14',chain,'indicative',Availability.AVAILABLE,
  evidence={'market_context_json':json.dumps({'reference_quotes':{'XSP':{'symbol':'XSP','price':'325','timestamp':chain[0].received_time.isoformat()}}})})
 cfg=StructureConfig(bias,D(321) if bias=='BULLISH' else D(330),D(335),D(331),D(334),D(100))
 result=generate(surface,evidence(),cfg)
 assert len(result.candidates)==1
 c=result.candidates[0]
 assert c.structure_type is StructureType.BROKEN_WING_BUTTERFLY
 assert [x.quantity for x in c.legs]==[1,2,1]
 assert c.net_credit.amount==D('.38')
 assert result.attempts[0].observed['maximum_loss']=='62.00'
 assert not generate(surface,evidence(),replace(cfg,max_loss=D(50))).candidates
 assert not generate(replace(surface,contracts=(chain[0],replace(chain[1],bid_size=1),chain[2])),evidence(),cfg).candidates
 assert not generate(replace(surface,contracts=chain[:2]),evidence(),cfg).candidates
 assert not generate(surface,evidence(),replace(cfg,bias='NEUTRAL')).candidates


def test_isolated_books_missing_data(tmp_path):
 from option_bot.config import OptionBotConfig
 from option_bot.bwb_shadow_cycle import run_cycles
 from pathlib import Path
 cfg=OptionBotConfig.load({'OPTION_BOT_TIMEZONE':'America/New_York'},Path('configs/option-001.json'))
 cfg=replace(cfg,database_path=tmp_path/'test.sqlite')
 r=run_cycles(cfg,tmp_path,datetime(2026,12,10,14,tzinfo=ZoneInfo('America/New_York')))
 assert len(r)==2
 for name in ('baseline_bwb_shadow','early_reversal_bwb_shadow'):
  import json
  report=json.loads((tmp_path/('option_001_'+name+'_latest.json')).read_text())
  assert report.get('open_count')==0,report
  assert (tmp_path/(name+'_paper_ledger.json')).exists()
 assert not (tmp_path/'option_001_paper_ledger.json').exists()
 assert not (tmp_path/'early_reversal_shadow_paper_ledger.json').exists()

from test_local_paper_runtime import runtime

def test_butterfly_natural_fill_and_management(runtime,monkeypatch):
 from option_bot.domain import Money,OptionLeg,OptionRight,TradeSide
 from option_bot.config import OptionBotConfig
 from option_bot.local_paper import LocalPaperSimulation
 import json
 clock,setup,snapshot,run,report,root=runtime
 item=setup(); day=clock['now'].date().isoformat()
 legs=tuple(OptionLeg('BWB-'+str(k),OptionRight.CALL,side,D(k),day,qty)
            for k,side,qty in [(100,TradeSide.BUY,1),(101,TradeSide.SELL,2),(103,TradeSide.BUY,1)])
 c=replace(item.trade_candidate,legs=legs,structure_type=StructureType.BROKEN_WING_BUTTERFLY,
           net_debit=None,net_credit=Money(D('.38')))
 choice=replace(item.candidate,structure_type=StructureType.BROKEN_WING_BUTTERFLY,
                maximum_loss=D(62),maximum_profit=D(138),premium_type='CREDIT',entry_price=D('.38'))
 item=replace(item,trade_candidate=c,candidate=choice)
 snapshot([item]); path=root/'research.json'; raw=json.loads(path.read_text())
 for row,q in zip(raw['symbols']['MSFT']['contracts'],[('.68','.70'),('.59','.60'),('.09','.10')]):
  row['quote'].update(bid_price=q[0],ask_price=q[1])
 path.write_text(json.dumps(raw))
 cfg=OptionBotConfig.load({'OPTION_BOT_TIMEZONE':'America/New_York','OPTION_BOT_DB_PATH':str(root/'db')},__import__('pathlib').Path('configs/option-001.json'))
 manager=LocalPaperSimulation(cfg);manager.path=root/'bwb-only.json'
 result=manager.cycle([item],path,clock['now'],allow_entries=True)
 assert len(result['open'])==1,result['execution_rejections']
 assert result['open'][0]['maximum_loss']=='62.00'
 assert [x['quantity'] for x in result['open'][0]['legs']]==[1,2,1]
 closed=manager.cycle([],path,clock['now'],allow_entries=False,force_close=True)
 assert len(closed['completed'])==1 and not closed['open']
 assert not (root/'option_001_paper_ledger.json').exists()


def put_surface(spot='325',age_seconds=0):
 import json
 from datetime import timedelta
 chain=tuple(replace(contract('PUT',k,d,*q),product=replace(contract('PUT',k,d,*q).product,symbol='XSP'))
  for k,d,q in [(318,-.04,('.09','.10')),(320,-.20,('.59','.60')),(321,-.30,('.68','.70'))])
 return OptionSurface('XSP','2026-09-14',chain,'indicative',Availability.AVAILABLE,
  evidence={'market_context_json':json.dumps({'reference_quotes':{'XSP':{'symbol':'XSP','price':spot,
   'timestamp':(chain[0].received_time-timedelta(seconds=age_seconds)).isoformat()}}})})


def test_put_peak_is_near_support_below_real_spot_not_at_spot():
 cfg=StructureConfig('BULLISH',D(321),D(335),D(310),D(334),D(100))
 # New butterfly placement uses support; old vertical's expected-lower veto is not imported.
 r=generate(put_surface(),evidence(),cfg)
 assert r.candidates and r.attempts[0].observed['placement_policy']=='PUT_PEAK_BELOW_SPOT_NEAR_SUPPORT_V2'
 assert r.attempts[0].observed['body_distance_below_support']=='1'
 for spot in ('320','320.5'):
  z=generate(put_surface(spot),evidence(),cfg)
  assert not z.candidates
  assert any('BWB_PUT_TENT_MUST_BE_BELOW_SPOT' in x.reason_codes for x in z.attempts)
 assert not generate(put_surface(),evidence(),replace(cfg,support=D(322))).candidates
 assert not generate(put_surface(),evidence(),replace(cfg,support=D(319))).candidates
 assert generate(put_surface(),evidence(),replace(cfg,support=D(320))).candidates

@pytest.mark.parametrize('spot,age',[('325',61),('NaN',0),('0',0)])
def test_put_placement_requires_fresh_actual_index_reference(spot,age):
 cfg=StructureConfig('BULLISH',D(321),D(335),D(310),D(334),D(100))
 r=generate(put_surface(spot,age),evidence(),cfg)
 assert not r.candidates and r.attempts[0].reason_codes==frozenset({'BWB_FRESH_INDEX_SPOT_REQUIRED'})
