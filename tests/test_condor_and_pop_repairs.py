from dataclasses import replace
from decimal import Decimal as D

import pytest

from option_bot.domain import Decision, StructureType, TradeCandidate, OptionLeg, OptionRight, TradeSide, Money
from option_bot.live_scan import SetupEvaluator
from option_bot.providers.base import OptionSurface, Availability, EventGateEvidence
from option_bot.structures import StructureGenerator, StructureConfig
from test_structures import contract, evidence, PRODUCT
from test_directional_gate import snapshot


def condor_surface(call_delta=".10"):
    return OptionSurface("AAPL","2026-09-14",(
        contract("PUT",7000,"-.01","0.05","0.10"),
        contract("PUT",7670,"-.04","1.40","1.50"),
        contract("PUT",7675,"-.10","2.20","2.30"),
        contract("CALL",7740,call_delta,"2.20","2.30"),
        contract("CALL",7745,".04","1.40","1.50"),
    ),"indicative",Availability.AVAILABLE)


def cfg():
    return StructureConfig("NEUTRAL",D("7660"),D("7750"),D("7665"),D("7745"),D("500"),landing_zone=D("7710"))


def test_condor_uses_nearest_lower_put_wing_instead_of_far_tail():
    result=StructureGenerator.generate(condor_surface(),evidence(20,100),cfg())
    candidates=[c for c in result.candidates if c.structure_type is StructureType.IRON_CONDOR]
    assert candidates
    assert all(c.legs[1].strike==D("7670") for c in candidates)
    assert any(c.probability_of_profit==D(".80") for c in candidates)


def test_condor_checks_call_delta_target_too():
    surface=condor_surface(".40")
    surface=replace(surface,contracts=surface.contracts[1:-1]+(replace(surface.contracts[-1],delta=".45"),))
    result=StructureGenerator.generate(surface,evidence(20,100),cfg())
    assert not any(c.structure_type is StructureType.IRON_CONDOR for c in result.candidates)


def candidate(name,prob,kind=StructureType.CALL_CREDIT_SPREAD,credit="1.00"):
    return TradeCandidate(name,"AAPL",(
        OptionLeg(name+"-short",OptionRight.CALL,TradeSide.SELL,D("340"),"2026-09-14",1),
        OptionLeg(name+"-wing",OptionRight.CALL,TradeSide.BUY,D("345"),"2026-09-14",1),
    ),PRODUCT,Money(D(credit)),structure_type=kind,
       probability_of_profit=prob,probability_model_version="test-verified" if prob is not None else None)


@pytest.mark.parametrize("bad_pop",[None,D(".60")])
def test_pop_ineligible_high_reward_candidate_cannot_hide_qualified_alternative(bad_pop):
    valid=candidate("valid",D(".80"))
    invalid=candidate("invalid",bad_pop,credit="4.00")
    ev=SetupEvaluator(score=lambda *a:evidence(90,100),generate=lambda *a:(invalid,valid),
                      trade_threshold=75,watch_threshold=55,max_loss=D("500"))
    result=ev.evaluate("AAPL",snapshot(),OptionSurface("AAPL","2026-09-14",(),"indicative",Availability.AVAILABLE),
                      EventGateEvidence("AAPL",Availability.AVAILABLE,False,()))
    assert result.decision is Decision.TRADE
    assert result.trade_candidate.candidate_id=="valid"


def test_missing_pop_cannot_be_reported_as_trade_even_for_butterfly():
    ev=SetupEvaluator(score=lambda *a:evidence(20,100),
        generate=lambda *a:(candidate("butterfly",None,StructureType.IRON_BUTTERFLY,credit="4.00"),),
        trade_threshold=75,watch_threshold=55,max_loss=D("500"))
    result=ev.evaluate("AAPL",snapshot(),OptionSurface("AAPL","2026-09-14",(),"indicative",Availability.AVAILABLE),
                      EventGateEvidence("AAPL",Availability.AVAILABLE,False,()))
    assert result.decision is not Decision.TRADE
    assert "PROBABILITY_OF_PROFIT_UNAVAILABLE" in result.reason_codes


def test_condor_below_twenty_percent_is_rejected_at_discovery():
    # At 0.50 credit with 5-point wings, profit/max-loss = 11.11%,
    # even if the candidate passes other technical/delta gates.
    surface=condor_surface()
    cheap=replace(surface,contracts=tuple(
        replace(c,bid='1.70',ask='1.80') if c.strike in ('7675','7740') else
        replace(c,bid='1.45',ask='1.50') if c.strike in ('7670','7745') else c
        for c in surface.contracts))
    r=StructureGenerator.generate(cheap,evidence(20,100),cfg())
    assert not any(x.candidate and x.candidate.structure_type is StructureType.IRON_CONDOR for x in r.attempts)
    assert any('PROFIT_TO_MAX_LOSS_BELOW_MINIMUM' in x.reason_codes
               for x in r.attempts if (x.observed or {}).get('structure')=='IRON_CONDOR')
