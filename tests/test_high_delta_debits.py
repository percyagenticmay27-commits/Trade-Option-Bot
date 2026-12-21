"""Directional debit policy: short-leg delta proxy and natural-price return."""
from decimal import Decimal as D
import pytest
from test_structures import contract, evidence
from option_bot.domain import StructureType
from option_bot.providers.base import Availability, OptionSurface
from option_bot.structures import StructureConfig, StructureGenerator

def generate(bias, delta=".80", debit="4.00"):
    right = "CALL" if bias == "BULLISH" else "PUT"
    sign = D(1) if right == "CALL" else D(-1)
    long_strike, short_strike = (100, 105) if right == "CALL" else (105, 100)
    chain = (
        contract(right, long_strike, sign * D(".90"), str(D(debit)+D("9.80")), str(D(debit)+D("10"))),
        contract(right, short_strike, sign * D(delta), "10", "10.20"),
    )
    return StructureGenerator.generate(
        OptionSurface("AAPL", "2026-09-14", chain, "indicative", Availability.AVAILABLE),
        evidence(), StructureConfig(bias, D("90"), D("110"), D("90"), D("110"), D("500")),
    )

@pytest.mark.parametrize("bias,kind", [
    ("BULLISH", StructureType.CALL_DEBIT_SPREAD),
    ("BEARISH", StructureType.PUT_DEBIT_SPREAD),
])
def test_high_delta_debit_uses_short_leg_proxy_and_natural_return(bias, kind):
    candidates = [c for c in generate(bias).candidates if c.structure_type is kind]
    assert candidates, "High-delta directional debit must be discovered"
    assert all(c.probability_of_profit == D(".80") for c in candidates)
    assert all(c.probability_model_version == "short-leg-absolute-delta-proxy-v1" for c in candidates)
    assert all(c.net_debit.amount == D("4") for c in candidates)

@pytest.mark.parametrize("bias", ["BULLISH", "BEARISH"])
def test_debit_short_delta_floor_and_twenty_percent_cost_return(bias):
    assert not generate(bias, delta=".74").candidates
    assert generate(bias, delta=".75", debit="4.16").candidates
    result = generate(bias, debit="4.17")
    assert not result.candidates
    assert any("DEBIT_PROFIT_TO_COST_BELOW_MINIMUM" in a.reason_codes for a in result.attempts)

def test_screenshot_four_fifty_debit_does_not_meet_twenty_percent_return():
    result = generate("BULLISH", delta=".8024", debit="4.50")
    assert not result.candidates
    assert any("DEBIT_PROFIT_TO_COST_BELOW_MINIMUM" in a.reason_codes for a in result.attempts)
