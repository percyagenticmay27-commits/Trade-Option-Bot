"""Rank eligible bullish alternatives by quoted profit, then execution friction.

Only called after existing structure, probability and maximum-risk gates.
Maximum profit is an expiration payoff, not expected profit or a fill promise.
"""
from decimal import Decimal as D
from option_bot.domain import StructureType,TradeSide
from option_bot.payoff import PayoffProfile

POLICY='BULLISH_MAX_PROFIT_THEN_LIQUIDITY_V1_20261209'
BULLISH={StructureType.PUT_CREDIT_SPREAD,StructureType.CALL_DEBIT_SPREAD}


def metrics(candidate,surface):
 payoff=(PayoffProfile.evaluate(candidate.legs,candidate.net_credit.amount,candidate.product.multiplier)
  if candidate.net_credit is not None else
  PayoffProfile.evaluate_debit(candidate.legs,candidate.net_debit.amount,candidate.product.multiplier))
 quotes={c.symbol:c for c in surface.contracts}
 width=D(0);depth=[];verified=True
 for leg in candidate.legs:
  q=quotes.get(leg.contract_symbol)
  if q is None:
   verified=False;continue
  width+=(D(q.ask)-D(q.bid))*leg.quantity*candidate.product.multiplier
  depth.append((q.bid_size if leg.side is TradeSide.SELL else q.ask_size)//leg.quantity)
 return dict(candidate_id=candidate.candidate_id,structure=candidate.structure_type.value,
  premium_type='CREDIT' if candidate.net_credit is not None else 'DEBIT',
  maximum_profit_usd=str(payoff.maximum_profit.amount),maximum_loss_usd=str(payoff.maximum_loss.amount),
  profit_to_max_loss=str(payoff.maximum_profit.amount/payoff.maximum_loss.amount) if payoff.maximum_loss.amount else None,
  quoted_leg_spread_width_usd=str(width) if verified else None,
  minimum_executable_size=min(depth) if verified and depth else None,
  fee_slippage_adjusted=False,liquidity_is_fill_proxy_only=True)


def choose(scored,surface):
 rows=[]
 for rank,candidate in scored:
  if candidate.structure_type not in BULLISH:continue
  m=metrics(candidate,surface)
  key=(D(m['maximum_profit_usd']),
   -D(m['quoted_leg_spread_width_usd']) if m['quoted_leg_spread_width_usd'] is not None else D('-Infinity'),
   m['minimum_executable_size'] if m['minimum_executable_size'] is not None else -1,
   -D(m['maximum_loss_usd']))
  rows.append((key,rank,candidate,m))
 if not rows:raise ValueError('NO_ELIGIBLE_BULLISH_CANDIDATE')
 best=max(rows,key=lambda x:x[0])
 return (best[1],best[2]),dict(policy=POLICY,selected_candidate_id=best[2].candidate_id,
  comparison=[x[3] for x in rows],scope='ELIGIBLE_CANDIDATES_WITHIN_ONE_SYMBOL',
  ranking_order=['MAXIMUM_QUOTED_PROFIT','TIGHTER_LEG_BID_ASK','MORE_EXECUTABLE_SIZE','LOWER_MAXIMUM_LOSS'],
  notice='Expiration maximum profit before fees/slippage, not expected profit. No guaranteed fills.')
