from decimal import Decimal
import pytest
from option_bot.domain import Decision, ExerciseStyle, Money, OptionLeg, OptionRight, ProductMetadata, SettlementType, StructureType, TradeCandidate, TradeSide
from option_bot.evidence import EvidenceBundle
from option_bot.live_scan import SetupEvaluator
from option_bot.providers.base import Availability, EventGateEvidence, OptionSurface

@pytest.mark.parametrize("debit,score,expected,decision,reasons", [
    ("3.80",90,"-5.0000",Decision.TRADE,()),
    ("3.75",90,"0.0000",Decision.TRADE,()),
    ("2.00",90,"175.0000",Decision.TRADE,()),
    ("2.00",60,"175.0000",Decision.WATCH,("SCORE_BELOW_THRESHOLD",)),
    ("3.80",60,"-5.0000",Decision.WATCH,("SCORE_BELOW_THRESHOLD",)),
])
def test_pop_qualified_candidates_are_not_vetoed_by_fixed_expected_value(debit,score,expected,decision,reasons):
    expiry="2026-10-16"
    candidate=TradeCandidate("test","AAPL",(
        OptionLeg("C100",OptionRight.CALL,TradeSide.BUY,Decimal("100"),expiry,1),
        OptionLeg("C105",OptionRight.CALL,TradeSide.SELL,Decimal("105"),expiry,1)),
        ProductMetadata("AAPL",100,ExerciseStyle.AMERICAN,SettlementType.PHYSICAL,"16:00"),
        structure_type=StructureType.CALL_DEBIT_SPREAD,net_debit=Money(Decimal(debit)),
        probability_of_profit=Decimal(".80"),probability_model_version="test-verified")
    evidence=EvidenceBundle(True,score,20,80,Decimal("1"),"v1","hash",(),None,None)
    evaluator=SetupEvaluator(score=lambda *_:evidence,generate=lambda *_:(candidate,),trade_threshold=75,watch_threshold=55,max_loss=Decimal("500"))
    result=evaluator.evaluate("AAPL",None,OptionSurface("AAPL",expiry,(),"robinhood_mcp_research",Availability.AVAILABLE),EventGateEvidence("AAPL",Availability.AVAILABLE,False,()))
    assert result.expected_value is None
    assert result.decision is decision
    assert result.reason_codes==reasons
    assert result.probability_of_profit==Decimal(".80")
