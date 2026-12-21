"""Explicit isolated connectivity/lifecycle test. No strategy or broker orders."""
import argparse,json
from datetime import datetime,time,timezone
from decimal import Decimal
from pathlib import Path
from option_bot.contract_metadata import enrich_contract
from option_bot.domain import Position,TradeCandidate,Money,OptionLeg,OptionRight,TradeSide,StructureType
from option_bot.fills import FillModel,MultiLegQuote
from option_bot.positions import PositionManager,PositionSnapshot
from option_bot.providers.robinhood_research import normalize_robinhood_research_surface
from option_bot.research_gate import validate_research_snapshot
from option_bot.storage import AuditRepository

def run(path,phase):
 root=Path(path).parent;now=datetime.now(timezone.utc);data=json.loads(Path(path).read_text())
 if phase=='open':
  ok,reason=validate_research_snapshot(path,now=now)
  if not ok:raise ValueError(reason)
  surface=normalize_robinhood_research_surface('SPX',now.date().isoformat(),{**data,**data['symbols']['SPX']},now)
  puts=sorted((x for x in surface.contracts if x.right=='PUT'),key=lambda x:Decimal(x.strike))
  long,short=next((a,b) for a in puts for b in puts if Decimal(b.strike)>Decimal(a.strike) and abs(Decimal(b.delta))<=Decimal("0.25") and Decimal(b.bid)>Decimal(a.ask) and (Decimal(b.strike)-Decimal(a.strike)-(Decimal(b.bid)-Decimal(a.ask)))*100<=500)
  credit=Decimal(short.bid)-Decimal(long.ask)
  if credit<=0:raise ValueError('NO_POSITIVE_TEST_CREDIT')
  fill=FillModel(entry_deadline=time(23,59)).evaluate(credit,(MultiLegQuote(now,credit,credit,True),))
  assert fill.filled
  report={'test_only':True,'production_signal_claimed':False,'paper_only':True,'live_trading_enabled':False,'broker_execution_enabled':False,'order_submission_enabled':False,'trade_date':now.date().isoformat(),'status':'OPEN','opened_at_utc':now.isoformat(),'short':next(r['instrument_id'] for r in data['symbols']['SPX']['contracts'] if r['type']=='put' and Decimal(r['strike_price'])==Decimal(short.strike)),'long':next(r['instrument_id'] for r in data['symbols']['SPX']['contracts'] if r['type']=='put' and Decimal(r['strike_price'])==Decimal(long.strike)),'short_strike':short.strike,'long_strike':long.strike,'entry_credit':str(fill.fill_credit),'opening_reason':'USER_REQUESTED_ISOLATED_LIFECYCLE_TEST','production_entry_window_bypassed_for_test_only':True,'max_profit':str(credit*100),'max_loss':str((Decimal(short.strike)-Decimal(long.strike)-credit)*100)}
 else:
  report=json.loads((root/'round_trip.json').read_text())
  quotes={q['instrument_id']:q for q in data['quotes']}
  for id in [report['short'],report['long']]:
   age=(now-datetime.fromisoformat(quotes[id]['updated_at'].replace('Z','+00:00'))).total_seconds()
   if not -5<=age<=60:raise ValueError('STALE_EXIT_QUOTES')
  debit=Decimal(quotes[report['short']]['ask_price'])-Decimal(quotes[report['long']]['bid_price'])
  report.update(status='CLOSED',closed_at_utc=now.isoformat(),exit_debit=str(debit),realized_pnl=str((Decimal(report['entry_credit'])-debit)*100),closing_reason='USER_REQUESTED_TEST_CLOSE')
 repo=AuditRepository(root/'test_audit.sqlite3')
 repo.record_position_event('metadata-round-trip-'+phase,report,'TEST_ONLY','VERIFIED_METADATA',now);repo.close()
 (root/'round_trip.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('path');p.add_argument('phase',choices=['open','close']);a=p.parse_args();run(a.path,a.phase)
