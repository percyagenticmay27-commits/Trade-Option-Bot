"""Technical score may rank valid paper setups but must not veto them."""
from decimal import Decimal as D
from dataclasses import replace
from pathlib import Path
import json
import pytest
from option_bot.domain import Decision, ExerciseStyle, Money, OptionLeg, OptionRight, ProductMetadata, SettlementType, StructureType, TradeCandidate, TradeSide
from option_bot.evidence import EvidenceBundle
from option_bot.live_scan import SetupEvaluator, build_scan_report
from option_bot.providers.base import Availability, EventGateEvidence, OptionSurface

def evaluate(score=20, pop=".80", limit="500", available=True):
    expiry="2026-10-23"
    candidate=TradeCandidate("advisory-test","SPX",(
        OptionLeg("short",OptionRight.PUT,TradeSide.SELL,D("100"),expiry,1),
        OptionLeg("wing",OptionRight.PUT,TradeSide.BUY,D("95"),expiry,1)),
        ProductMetadata("SPX",100,ExerciseStyle.EUROPEAN,SettlementType.CASH,"16:00"),
        Money(D(".70")),structure_type=StructureType.PUT_CREDIT_SPREAD,
        probability_of_profit=D(pop),probability_model_version="short-delta-implied-pop-v1")
    evidence=EvidenceBundle(available,score,0,70,D("1"),"v1","hash",
        () if available else ("EVENT_RISK_BLOCKED",),None,None,score,0)
    evaluator=SetupEvaluator(score=lambda *_:evidence,generate=lambda *_:(candidate,),
        trade_threshold=75,watch_threshold=55,max_loss=D(limit),score_advisory=True)
    return evaluator.evaluate("SPX",None,
        OptionSurface("SPX",expiry,(),"robinhood_mcp_research",Availability.AVAILABLE),
        EventGateEvidence("SPX",Availability.AVAILABLE,not available,()))

@pytest.mark.parametrize("score",[0,20,60,70])
def test_low_score_valid_structure_is_eligible_and_score_stays_visible(score,tmp_path):
    result=evaluate(score)
    assert result.decision is Decision.TRADE
    assert result.direction_score==score
    assert "SCORE_BELOW_THRESHOLD" not in result.reason_codes
    row=build_scan_report(trade_date="2026-10-23",symbols=("SPX",),
        evaluations=(result,),output_dir=tmp_path,render=False).leaderboard[0]
    assert row["technical_score_policy"]=="ADVISORY_DIRECTION_AND_RANKING"
    assert row["direction_score"]==score

@pytest.mark.parametrize("kwargs,reason",[
    ({"pop":".74"},"PROBABILITY_OF_PROFIT_BELOW_MINIMUM"),
    ({"limit":"100"},"NO_VALID_STRUCTURE"),
    ({"available":False},"EVENT_RISK_BLOCKED"),
])
def test_advisory_score_does_not_bypass_other_gates(kwargs,reason):
    result=evaluate(**kwargs)
    assert result.decision is not Decision.TRADE
    assert reason in result.reason_codes

def test_deployed_paper_model_enables_advisory_score():
    model=json.loads((Path(__file__).parents[1]/"configs/evidence-model-v1.json").read_text())
    assert model["technical_score_policy"]=="ADVISORY_DIRECTION_AND_RANKING"
