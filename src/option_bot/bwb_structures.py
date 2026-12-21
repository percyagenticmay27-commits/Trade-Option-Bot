"""Natural-price, three-leg directional credit broken-wing butterflies only."""
import json
from datetime import datetime
from decimal import Decimal as D
from option_bot.domain import Money,StructureType,TradeCandidate,TradeSide
from option_bot.payoff import PayoffProfile
from option_bot.structures import StructureAttempt,StructureGeneration,_leg,_quality_reasons
from option_bot.providers.base import Availability

def generate(surface,evidence,c):
 if surface.availability is not Availability.AVAILABLE or c.bias not in {"BULLISH","BEARISH"}:
  return StructureGeneration((StructureAttempt(D(".25"),False,frozenset({"BWB_DIRECTIONAL_SIGNAL_REQUIRED"})),))
 up=c.bias=="BULLISH"
 spot=None
 if up:
  try:
   context=json.loads((surface.evidence or {})['market_context_json'])
   quote=context['reference_quotes'][surface.symbol]
   spot=D(str(quote['price']))
   stamp=datetime.fromisoformat(quote['timestamp'].replace('Z','+00:00'))
   received=max(x.received_time for x in surface.contracts)
   if quote['symbol']!=surface.symbol or not spot.is_finite() or spot<=0 or not -5<=(received-stamp).total_seconds()<=60:
    raise ValueError('invalid reference')
  except (ValueError,KeyError,TypeError,ArithmeticError):
   return StructureGeneration((StructureAttempt(D('.25'),False,frozenset({'BWB_FRESH_INDEX_SPOT_REQUIRED'})),))
 right="PUT" if up else "CALL";attempts=[]
 contracts=[x for x in surface.contracts if x.right==right and x.expiration==surface.expiration]
 bodies=[x for x in contracts if D(".08")<=abs(D(x.delta))<=D(".25") and (D(x.delta)<0 if up else D(x.delta)>0)]
 max_width=D("20") if surface.symbol=="SPX" else D("3")
 for body in bodies:
  b=D(body.strike);target=abs(D(body.delta))
  lower=sorted((x for x in contracts if x.product==body.product and D(0)<b-D(x.strike)<=max_width),key=lambda x:b-D(x.strike))[:8]
  upper=sorted((x for x in contracts if x.product==body.product and D(0)<D(x.strike)-b<=max_width),key=lambda x:D(x.strike)-b)[:8]
  for lo in lower:
   for hi in upper:
    lw=b-D(lo.strike);uw=D(hi.strike)-b
    if not (lw>uw if up else uw>lw):continue
    reasons=_quality_reasons(lo,c)|_quality_reasons(body,c)|_quality_reasons(hi,c)
    if body.bid_size<2 or body.ask_size<2:reasons.add("BWB_BODY_SIZE_TWO_REQUIRED")
    if up:
     # Peak at/just below confirmed support, within one narrow-wing width.
     # Current spot must be at/above the higher long put: rally-side credit.
     if b>=spot or D(hi.strike)>spot:reasons.add('BWB_PUT_TENT_MUST_BE_BELOW_SPOT')
     if c.support>=spot or b>c.support or c.support-b>uw:
      reasons.add('BWB_BODY_MUST_BE_NEAR_CONFIRMED_SUPPORT')
    elif b<=c.resistance or b<=c.expected_upper:
     reasons.add("TECHNICAL_CLEARANCE_REJECTED")
    credit=D(body.bid)*2-D(lo.ask)-D(hi.ask)
    observed=dict(structure="BROKEN_WING_BUTTERFLY",bias=c.bias,right=right,
      strikes=[lo.strike,body.strike,hi.strike],quantities=[1,2,1],lower_width=str(lw),upper_width=str(uw),
      net_credit=str(credit),probability_proxy=str(1-target),
      placement_policy='PUT_PEAK_BELOW_SPOT_NEAR_SUPPORT_V2' if up else 'BEAR_CALL_CLEARANCE_V1',
      current_index_spot=str(spot) if spot is not None else None,
      confirmed_support=str(c.support) if up else None,
      body_distance_below_support=str(c.support-b) if up else None,
      body_distance_below_spot=str(spot-b) if up else None,
      probability_notice="Conservative short-body delta proxy; not calibrated win probability.")
    candidate=None
    if credit<=0:reasons.add("BWB_POSITIVE_NATURAL_CREDIT_REQUIRED")
    else:
     legs=(_leg(lo,TradeSide.BUY),_leg(body,TradeSide.SELL,2),_leg(hi,TradeSide.BUY))
     try:
      payoff=PayoffProfile.evaluate(legs,credit,body.product.multiplier)
      observed.update(maximum_loss=str(payoff.maximum_loss.amount),maximum_profit=str(payoff.maximum_profit.amount),
        breakevens=[str(x) for x in payoff.breakevens])
      if payoff.maximum_loss.amount<=0 or payoff.maximum_profit.amount<=0:reasons.add("INVALID_DEFINED_RISK_PAYOFF")
      if payoff.maximum_loss.amount>min(c.max_loss,D("100")):reasons.add("BWB_MAX_LOSS_100")
      if payoff.maximum_loss.amount>0 and credit*body.product.multiplier/payoff.maximum_loss.amount<c.min_credit_profit_to_max_loss:
       reasons.add("BWB_CREDIT_TO_RISK_BELOW_MINIMUM")
      if not reasons:
       candidate=TradeCandidate(f"{surface.symbol}-BWB-{right}-{lo.strike}-{body.strike}-{hi.strike}",surface.symbol,legs,body.product,
        structure_type=StructureType.BROKEN_WING_BUTTERFLY,net_credit=Money(credit),
        probability_of_profit=1-target,probability_model_version="bwb-short-body-delta-conservative-proxy-v1")
     except (ValueError,ArithmeticError):reasons.add("INVALID_PAYOFF")
    attempts.append(StructureAttempt(target,not reasons,frozenset(reasons),candidate,observed))
 if not attempts:attempts=[StructureAttempt(D(".25"),False,frozenset({"BWB_THREE_COMPATIBLE_STRIKES_REQUIRED"}))]
 # Eligible bullish bodies nearest confirmed support first; then smaller risk.
 attempts.sort(key=lambda a:(a.candidate is not None,
  -D(a.observed.get('body_distance_below_support') or '0') if up and a.observed else D(0),
  -D(a.observed.get('maximum_loss','999999')) if a.observed else D('-999999')),reverse=True)
 return StructureGeneration(tuple(attempts))
