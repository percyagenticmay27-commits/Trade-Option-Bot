"""Pure, fail-closed Barney research decisions. No order or ledger mutation.

Control books retain existing entry and management rules. Experimental
alternatives are logged independently; they never silently change those rules.
"""
from __future__ import annotations
from decimal import Decimal, InvalidOperation
from datetime import datetime

CREDIT_FLOOR = Decimal('0.20')

# Only existing, supported research structures. Roll/replace/hedge comparisons
# require a real fresh option chain and cannot become execution by declaration.
STRATEGY_CHOICES = {
    'BULLISH': ('BULL_PUT_CREDIT','BULL_CALL_DEBIT','PUT_BROKEN_WING','LONG_CALL_OBSERVE_ONLY'),
    'BEARISH': ('BEAR_CALL_CREDIT','BEAR_PUT_DEBIT','CALL_BROKEN_WING','LONG_PUT_OBSERVE_ONLY'),
    'NEUTRAL': ('IRON_CONDOR','BROKEN_WING_WITH_VERIFIED_TARGET'),
}

def ema50_experiment(signal:dict) -> dict:
    """Side-by-side entry experiment; does not edit the control paper ledger."""
    evidence=signal.get('evidence') or {}
    direction=signal.get('direction')
    result={'experiment':'EMA50_CONFIRMATION_V1','control_strategy':'EARLY_REVERSAL_EMA9_20_SHADOW',
            'control_direction':direction,'status':'DATA_UNAVAILABLE','test_allows_entry':False,
            'test_reason':'EMA50_EVIDENCE_UNAVAILABLE','paper_only':True,'broker_submissions':0}
    if direction not in ('BULLISH','BEARISH') or signal.get('status') not in ('SIGNAL_OBSERVED','STRUCTURE_EVALUATED'):
        result.update(status='NO_CONTROL_SIGNAL',test_reason='CONTROL_SIGNAL_ABSENT');return result
    try:
        values=[Decimal(str(evidence[k])) for k in ('price','vwap','ema50','ema50_slope')]
        if not all(v.is_finite() for v in values):return result
    except (KeyError,ValueError,TypeError,InvalidOperation):return result
    price,vwap,ema50,slope=values
    passed=(price>vwap and price>ema50 and slope>0) if direction=='BULLISH' else (price<vwap and price<ema50 and slope<0)
    result.update(status='TEST_PASS' if passed else 'TEST_REJECT',test_allows_entry=passed,
                  test_reason='EMA50_PRICE_AND_SLOPE_CONFIRMED' if passed else 'EMA50_TREND_NOT_CONFIRMED',
                  evidence={'price':str(price),'vwap':str(vwap),'ema50':str(ema50),'ema50_slope':str(slope)})
    return result


def close_vs_defend(position:dict, proposal:dict|None, now:datetime) -> dict:
    """Compare known economics; no fake expected value, forecast, or fills."""
    result={'experiment':'BARNEY_CLOSE_HOLD_DEFEND_V1','status':'DATA_UNAVAILABLE',
            'selected_action':'UNDETERMINED','paper_only':True,'broker_submissions':0,
            'structures_by_direction':STRATEGY_CHOICES,
            'research_candidates':('CLOSE_NOW','HOLD_WITH_EXISTING_STOP','OPPOSITE_SIDE_IRON_CONDOR',
                                   'PUT_BROKEN_WING','CALL_BROKEN_WING',
                                   'BULL_CALL_DEBIT','BEAR_PUT_DEBIT','LONG_OPTION_OBSERVE_ONLY'),
            'notice':'Research only. No estimate of probability or expected P/L without verified distribution and leg quotes.'}
    try:
        credit=Decimal(str(position['entry_price']));buyback=Decimal(str(position['current_price']))
        risk=Decimal(str(position['maximum_loss']));mult=Decimal(str(position['product']['multiplier']))
        if not all(x.is_finite() for x in (credit,buyback,risk,mult)) or min(credit,buyback,risk,mult)<=0:
            return result
    except (KeyError,ValueError,TypeError,InvalidOperation):return result
    close_pnl=(credit-buyback)*mult
    result.update(status='OBSERVED',selected_action='COMPARE_ONLY',
                  close_now_gross_pnl_usd=str(close_pnl),
                  hold_original_max_loss_usd=str(risk),
                  original_credit_usd=str(credit*mult),
                  current_buyback_usd=str(buyback*mult),
                  observation_at=now.isoformat())
    if proposal is not None:
        try:
            new_risk=Decimal(str(proposal['max_risk']));added_credit=Decimal(str(proposal['credit']))
            if new_risk>0 and new_risk<=risk and added_credit>0 and new_risk.is_finite() and added_credit.is_finite():
                result.update(proposed_defense='DEFINED_RISK_OPPOSITE_CREDIT',
                              defend_max_loss_usd=str(new_risk),
                              maximum_loss_reduction_usd=str(risk-new_risk),
                              added_credit_usd=str(added_credit*mult),
                              selected_action='RESEARCH_DEFENSE_VS_CLOSE',
                              defense_status='NEEDS_VERIFIED_PRICE_LEVELS_AND_OUTCOME_DISTRIBUTION')
            else:result.update(defense_status='DEFENSE_NOT_BETTER_DEFINED_RISK')
        except (KeyError,ValueError,TypeError,InvalidOperation):result.update(defense_status='INVALID_DEFENSE_ECONOMICS')
    else:result.update(defense_status='NO_VERIFIED_DEFENSE_PROPOSAL')
    return result
