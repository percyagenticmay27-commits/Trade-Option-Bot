"""Isolated paper-only VWAP LINREG20 crossover runner.

Read-only research evidence, standalone paper ledgers, standard same-cycle
position management. No impact on original baseline or existing shadow books.
"""
from __future__ import annotations
import json
from dataclasses import replace
from datetime import datetime,timedelta
from decimal import Decimal as D
from pathlib import Path
from typing import Mapping
from option_bot.evidence import EvidenceEngine
from option_bot.domain import Decision
from option_bot.live_scan import SetupEvaluator,indicators_for_bars
from option_bot.local_paper import LocalPaperSimulation,_atomic,_fresh
from option_bot.market_context import alignment_context,project_structure_config
from option_bot.providers.base import Availability,EventGateEvidence
from option_bot.providers.robinhood_research import load_robinhood_research_bars,load_robinhood_research_surface
from option_bot.opening_range_shadow_cycle import generate_credit_structures
from option_bot.structures import StructureConfig
from option_bot.intraday_clearance import clearance_levels
from option_bot.vwap_linreg20_signal import STRATEGY,PREFIX,evaluate,entry_guard

VARIANTS={STRATEGY:(PREFIX,evaluate)}

def run_cycle(config,root:Path,now:datetime,*,strategy:str,allow_entries:bool,events:Mapping|None=None,
              force_close:bool=False,force_expiry_holds:bool=False):
 if strategy not in VARIANTS:raise ValueError('UNKNOWN_SHADOW_VARIANT')
 prefix,signal_fn=VARIANTS[strategy]
 root=Path(root);root.mkdir(parents=True,exist_ok=True)
 specific=root/(prefix+'_research.json')
 feed_health=None
 snapshot=specific
 try:research=json.loads(snapshot.read_text())
 except (OSError,ValueError):research={}
 fresh=(_fresh(research.get('generated_at_utc'),now) and research.get('research_only') is True
        and research.get('source')=='ROBINHOOD_MCP_RESEARCH'
        and research.get('order_submission_enabled') is False)
 assessments=[];bars_by_symbol={}
 for symbol in ('SPX','XSP'):
  item={'strategy':strategy,'symbol':symbol,'at':now.isoformat(),
        'status':'DATA_UNAVAILABLE','reason':'FRESH_PROVIDER_SNAPSHOT_REQUIRED',
        'paper_only':True,'broker_submissions':0}
  bars=tuple(b for b in load_robinhood_research_bars(snapshot,symbol)
             if b.timestamp+timedelta(minutes=5)<=now)
  # Management cycles retain leg-manager responsibility without demanding
  # fresh EMA/ORB entry bars; an entry still fails closed on stale bars.
  if not allow_entries or force_close:
   item.update(status='MANAGEMENT_ONLY',reason='ENTRY_TECHNICALS_NOT_EVALUATED_MANAGEMENT_ONLY',
               most_recent_completed_bar_at=bars[-1].timestamp.isoformat() if bars else None)
  else:
   indicators=indicators_for_bars(bars)
   item.update(signal_fn(symbol,indicators,bars,now))
   if item.get('status')=='SIGNAL_OBSERVED' and not fresh:
    item.update(status='DATA_UNAVAILABLE',reason='FRESH_OPTION_SNAPSHOT_REQUIRED')
   if item.get('status')=='SIGNAL_OBSERVED':
    valid,reason=entry_guard(item,research,now)
    if not valid:item.update(status='WAIT',reason=reason)
   bars_by_symbol[symbol]=(bars,indicators)
  assessments.append(item)
 model=EvidenceEngine.from_file(Path(__file__).resolve().parents[2]/'configs/evidence-model-v1.json')
 clock_date=now.date().isoformat()
 event_ok=((events or {}).get('trade_date')==clock_date and
   (events or {}).get('scheduled_calendar_status')=='AVAILABLE' and
   (events or {}).get('event_gate')=='CLEAR')
 event_rows={x.get('symbol'):x for x in (events or {}).get('symbols',[]) if isinstance(x,dict)}
 qualified=[]
 for item in assessments:
  symbol=item['symbol']
  if item.get('status')!='SIGNAL_OBSERVED' or not fresh:continue
  if not event_ok or event_rows.get(symbol,{}).get('earnings_gate') not in ('CLEAR',None):
   item.update(status='BLOCKED',reason='EVENT_GATE_NOT_VERIFIED');continue
  try:
   bars,indicators=bars_by_symbol[symbol]
   surface=load_robinhood_research_surface(snapshot,symbol,clock_date,now)
   if surface.availability is not Availability.AVAILABLE:
    item.update(status='DATA_UNAVAILABLE',reason='SHADOW_OPTION_CHAIN_NOT_COLLECTED',
                quote_reasons=list(surface.reason_codes));continue
   if research.get('symbols',{}).get(symbol,{}).get('bar_source_symbol')!='SPY':
    item.update(status='DATA_UNAVAILABLE',reason='SPY_NATIVE_BARS_REQUIRED');continue
   decision_close=datetime.fromisoformat(item['evidence']['decision_bar_close_at'])
   contracts=research.get('symbols',{}).get(symbol,{}).get('contracts',[])
   right='PUT' if item['direction']=='BULLISH' else 'CALL'
   fresh_contracts=[]
   for contract in contracts:
    if str(contract.get('type',contract.get('right',''))).upper()!=right:continue
    try:
     at=datetime.fromisoformat(str(contract.get('quote',{}).get('updated_at',contract.get('source_time',''))).replace('Z','+00:00'))
     if at.tzinfo is not None and decision_close<at<=now and (now-at).total_seconds()<=60:fresh_contracts.append(contract)
    except (ValueError,TypeError):pass
   if len(fresh_contracts)<2:
    item.update(status='DATA_UNAVAILABLE',reason='POST_CONFIRMATION_OPTION_QUOTES_REQUIRED');continue
   # Surface normalizer and manager retain original provider timestamps.
   # Reject candidate legs later if either quote preceded confirmation.
   raw=json.loads((surface.evidence or {})['market_context_json'])
   _,audit=alignment_context(raw,now)
   if audit.get('status')!='AVAILABLE':raise ValueError('MARKET_ALIGNMENT_UNAVAILABLE')
   bias=item['direction']
   initial=StructureConfig(bias,min(indicators.opening_range_low,indicators.previous_low),
     max(indicators.opening_range_high,indicators.previous_high),
     indicators.price-D(str(indicators.atr14)),indicators.price+D(str(indicators.atr14)),
     config.loss_limit_for(symbol),landing_zone=indicators.price,
     directional_credit_only=True,call_debit_enabled=False)
   levels=clearance_levels(bars,now,bias)
   initial=replace(initial,
       support=levels['support'] if levels['support'] is not None else initial.support,
       resistance=levels['resistance'] if levels['resistance'] is not None else initial.resistance)
   projected,projection=project_structure_config(initial,symbol,surface.evidence['bar_source_symbol'],raw,now)
   evaluator=SetupEvaluator(score=model.score,generate=generate_credit_structures,
       trade_threshold=int(model.model['trade_threshold']),
       watch_threshold=int(model.model['watch_threshold']),
       max_loss=config.loss_limit_for(symbol),score_advisory=True)
   evaluated=evaluator.evaluate(symbol,indicators,surface,
     EventGateEvidence(symbol,Availability.AVAILABLE,False,(),()),projected)
   item.update(structure_decision=evaluated.decision.value,
     structure_reasons=list(evaluated.reason_codes),
     candidate_id=evaluated.trade_candidate.candidate_id if evaluated.trade_candidate else None,
     projection=projection,status='STRUCTURE_EVALUATED')
   if evaluated.decision is Decision.TRADE and evaluated.trade_candidate is not None:
    allowed={str(c.get('instrument_id',c.get('symbol'))) for c in fresh_contracts}
    legs=evaluated.trade_candidate.legs
    if all(str(leg.contract_symbol) in allowed for leg in legs):qualified.append(evaluated)
    else:item.update(status='DATA_UNAVAILABLE',reason='SELECTED_LEG_QUOTE_PRECEDES_CONFIRMATION')
  except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
   item.update(status='DATA_UNAVAILABLE',reason='SHADOW_EVIDENCE_UNVERIFIED',detail=str(exc)[:160])
 manager=LocalPaperSimulation(config)
 manager.path=root/prefix/(prefix+'_paper_ledger.json')
 paper=manager.cycle(qualified,snapshot,now,
   allow_entries=allow_entries and fresh and event_ok and not force_close,
   force_close=force_close,force_expiry_holds=force_expiry_holds)
 for item in assessments:
  item['paper_fills_this_cycle']=sum(x.get('action')=='PAPER_OPEN' and x.get('symbol')==item['symbol'] for x in paper['new_events'])
 completed=sorted((p for p in paper['completed'] if p.get('realized_pnl') is not None),key=lambda p:p.get('closed_at') or '')
 gains=[D(str(x['realized_pnl'])) for x in completed]
 cumulative=peak=drawdown=D(0)
 for gain in gains:
  cumulative+=gain;peak=max(peak,cumulative);drawdown=max(drawdown,peak-cumulative)
 performance={'closed_verified':len(gains),'wins':sum(g>0 for g in gains),
  'losses':sum(g<0 for g in gains),
  'win_rate_pct':str((D(100)*sum(g>0 for g in gains)/len(gains)).quantize(D('.01'))) if gains else None,
  'realized_pnl_usd':str(cumulative.quantize(D('.01'))),
  'closed_trade_sequence_max_drawdown_usd':str(drawdown.quantize(D('.01'))),
  'unresolved_settlements':sum(p.get('realized_pnl') is None for p in paper['completed']),
  'drawdown_scope':'CLOSED_TRADE_SEQUENCE_ONLY_NOT_INTRATRADE'}
 report={'strategy':strategy,'generated_at_et':now.isoformat(),'trade_date':clock_date,
   'mode':'INDEPENDENT_SHADOW_PAPER_SIMULATION','paper_only':True,'broker_submissions':0,
   'entry_window':'SAME_AS_OPTION_001','management_window':'EVERY_OPTION_001_MANAGEMENT_CYCLE',
   'results':assessments,'new_events':paper['new_events'],
   'open_count':len(paper['open']),'completed_count':len(paper['completed']),
   'realized_pnl':paper['realized_pnl'],'performance':performance,
   'execution_rejections':paper['execution_rejections'],
   'baseline_untouched':True,'entry_model':'CONFIRMED_SESSION_CROSS_THEN_FRESH_OPTION_QUOTES_NO_NATIVE_OPEN',
   'shadow_option_positions_file':prefix+'/'+prefix+'_paper_ledger.json',
   'quote_source_file':snapshot.name}
 if feed_health is not None:report['research_feed_health']=feed_health
 _atomic(root/(prefix+'_latest.json'),report)
 with (root/(prefix+'_observations.jsonl')).open('a') as out:out.write(json.dumps(report,default=str)+'\n')
 return report

def main():
 import argparse,os,fcntl
 from zoneinfo import ZoneInfo
 from option_bot.config import OptionBotConfig
 parser=argparse.ArgumentParser()
 parser.add_argument("--output-dir",default="results")
 parser.add_argument("--config",default="configs/option-001.json")
 parser.add_argument("--manage-only",action="store_true")
 args=parser.parse_args()
 root=Path(args.output_dir);root.mkdir(parents=True,exist_ok=True)
 with (root/(PREFIX+".lock")).open("w") as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  config=OptionBotConfig.load({**os.environ,"OPTION_BOT_TIMEZONE":"America/New_York"},Path(args.config))
  now=datetime.now(ZoneInfo("America/New_York"))
  try:events=json.loads((root/"option_001_scan_events.json").read_text())
  except (OSError,ValueError):events={}
  report=run_cycle(config,root,now,strategy=STRATEGY,allow_entries=not args.manage_only,events=events)
  print(json.dumps(report,default=str))
if __name__=="__main__":main()
