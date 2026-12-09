from dataclasses import replace
from decimal import Decimal as D
from types import SimpleNamespace as NS
from option_bot.domain import Decision,Money,OptionLeg,OptionRight,StructureType,TradeCandidate,TradeSide
from option_bot.live_scan import SetupEvaluator
from option_bot.bullish_selection import choose
from option_bot.providers.base import OptionSurface,Availability,EventGateEvidence
from test_structures import contract,PRODUCT,evidence


def candidate(name,debit=False,price='1',width=5,pop='.80'):
 right=OptionRight.CALL if debit else OptionRight.PUT
 legs=(OptionLeg(name+'L',right,TradeSide.BUY,D(100), '2026-09-14',1),
       OptionLeg(name+'S',right,TradeSide.SELL,D(100)+D(width), '2026-09-14',1))
 return TradeCandidate(name,'AAPL',legs,PRODUCT,
  None if debit else Money(D(price)),
  structure_type=StructureType.CALL_DEBIT_SPREAD if debit else StructureType.PUT_CREDIT_SPREAD,
  net_debit=Money(D(price)) if debit else None,
  probability_of_profit=D(pop),probability_model_version='verified-test')


def quotes(candidates,widths=None,sizes=None):
 rows=[]
 for c in candidates:
  spread=(widths or {}).get(c.candidate_id,'.10');size=(sizes or {}).get(c.candidate_id,20)
  for i,leg in enumerate(c.legs):
   q=contract(leg.right.value,leg.strike,'.80' if leg.right is OptionRight.CALL else '-.15',
    bid='2',ask=str(D(2)+D(spread)),size=size)
   rows.append(replace(q,symbol=leg.contract_symbol))
 return OptionSurface('AAPL','2026-09-14',tuple(rows),'robinhood_mcp_research',Availability.AVAILABLE)


def evaluate(cs,limit=500,**kw):
 ev=SetupEvaluator(score=lambda *_:evidence(),generate=lambda *_:tuple(cs),trade_threshold=75,
  watch_threshold=55,max_loss=D(limit),score_advisory=True,bullish_profit_liquidity_ranking=True)
 return ev.evaluate('AAPL',None,quotes(cs,**kw),EventGateEvidence('AAPL',Availability.AVAILABLE,False,()),NS(bias='BULLISH'))


def test_debit_is_compared_by_width_minus_cost_not_premium_paid():
 credit=candidate('credit',price='1')       # max profit100, max loss400
 debit=candidate('debit',debit=True,price='3.50') # max profit150, max loss350
 r=evaluate([credit,debit])
 assert r.decision is Decision.TRADE and r.trade_candidate==debit
 comparison=r.decision_details['bullish_candidate_comparison']
 assert comparison['selected_candidate_id']=='debit'
 assert {x['candidate_id']:x['maximum_profit_usd'] for x in comparison['comparison']}=={'credit':'100.00','debit':'150.00'}


def test_paying_larger_debit_does_not_mean_larger_profit():
 cheap=candidate('cheap',debit=True,price='3')
 expensive=candidate('expensive',debit=True,price='4')
 assert evaluate([expensive,cheap]).trade_candidate==cheap


def test_credit_can_win_against_debit():
 credit=candidate('credit',price='1.50');debit=candidate('debit',debit=True,price='4')
 assert evaluate([debit,credit]).trade_candidate==credit


def test_equal_profit_prefers_tighter_quotes_then_more_executable_size():
 a=candidate('a',price='1');b=candidate('b',debit=True,price='4')
 assert evaluate([a,b],widths={'a':'.20','b':'.05'}).trade_candidate==b
 assert evaluate([a,b],sizes={'a':5,'b':50}).trade_candidate==b


def test_higher_profit_never_overrides_maximum_loss_or_probability_gate():
 good=candidate('good',price='1')
 risky=candidate('risky',debit=True,price='6',width=10) #400profit600risk
 low_pop=candidate('lowpop',price='2',pop='.74')
 assert evaluate([risky,low_pop,good]).trade_candidate==good


def test_one_complete_alternative_is_enough():
 credit=candidate('onlyput',price='1');debit=candidate('onlycall',debit=True,price='3')
 assert evaluate([credit]).trade_candidate==credit
 assert evaluate([debit]).trade_candidate==debit


def test_bullish_ranking_cannot_choose_bearish_call_credit():
 bullish=candidate('bull',price='1')
 bearish=replace(candidate('bear',price='2'),structure_type=StructureType.CALL_CREDIT_SPREAD)
 chosen,_=choose([(D(90),bearish),(D(80),bullish)],quotes([bullish,bearish]))
 assert chosen[1]==bullish
