from decimal import Decimal as D
from pathlib import Path
from dataclasses import replace
import pytest
from option_bot.indicators import IndicatorSnapshot
from option_bot.evidence import EvidenceEngine
from option_bot.live_scan import SetupEvaluator
from option_bot.providers.base import Availability, EventGateEvidence, OptionSurface
from option_bot.domain import Decision, ExerciseStyle, Money, OptionLeg, OptionRight, ProductMetadata, SettlementType, StructureType, TradeCandidate, TradeSide

ROOT = Path(__file__).parents[1]

def snapshot():
    return IndicatorSnapshot(True,D("90"),D("100"),D("91"),D("95"),25,40,2,1.2,D("102"),D("98"),D("105"),D("95"),0,False)

def evaluate(snap, structure):
    expiry="2026-10-01"
    product=ProductMetadata("SPX",100,ExerciseStyle.EUROPEAN,SettlementType.CASH,"16:00")
    right=OptionRight.PUT if structure is StructureType.PUT_CREDIT_SPREAD else OptionRight.CALL
    strikes=(D("85"),D("80")) if right is OptionRight.PUT else (D("105"),D("110"))
    candidate=TradeCandidate("test","SPX",(OptionLeg("short",right,TradeSide.SELL,strikes[0],expiry,1),OptionLeg("wing",right,TradeSide.BUY,strikes[1],expiry,1)),product,Money(D("1")),structure_type=structure,probability_of_profit=D(".80"),probability_model_version="test-verified")
    evaluator=SetupEvaluator(score=EvidenceEngine.from_file(ROOT/"configs/evidence-model-v1.json").score,generate=lambda *_:(candidate,),trade_threshold=75,watch_threshold=55,max_loss=D("500"))
    return evaluator.evaluate("SPX",snap,OptionSurface("SPX",expiry,(),"indicative",Availability.AVAILABLE),EventGateEvidence("SPX",Availability.AVAILABLE,False,()))

def test_bearish_price_evidence_approves_bearish_credit_spread():
    result=evaluate(snapshot(),StructureType.CALL_CREDIT_SPREAD)
    assert result.direction_score == 80
    assert result.decision is Decision.TRADE

def test_bearish_evidence_does_not_approve_bullish_credit_spread():
    result=evaluate(snapshot(),StructureType.PUT_CREDIT_SPREAD)
    assert result.decision is Decision.NO_TRADE

def test_valid_structure_below_watch_threshold_is_no_trade():
    snap=replace(snapshot(),price=D("100"),vwap=D("100"),ema9=D("100"),ema20=D("100"),previous_low=D("95"),adx14=25,relative_volume=0.5)
    assert evaluate(snap,StructureType.CALL_CREDIT_SPREAD).decision is Decision.NO_TRADE
