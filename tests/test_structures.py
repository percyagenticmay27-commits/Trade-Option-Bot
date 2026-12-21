from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from option_bot.evidence import EvidenceBundle
from option_bot.providers.base import Availability, NormalizedOptionContract, OptionSurface
from option_bot.domain import ExerciseStyle, ProductMetadata, SettlementType, StructureType
from option_bot.structures import StructureConfig, StructureGenerator


ET = ZoneInfo("America/New_York")
PRODUCT = ProductMetadata("AAPL", 100, ExerciseStyle.AMERICAN, SettlementType.PHYSICAL, "16:00")


def contract(right, strike, delta, bid="0.30", ask="0.32", gamma="0.03", size=20):
    symbol = f"AAPL-{right}-{strike}"
    return NormalizedOptionContract(symbol, "2026-09-14", right, str(strike), bid, ask, size, size, str(delta), gamma, "-0.2", "0.03", "0.35", 100, 200, datetime(2026, 9, 14, 10, 0, tzinfo=ET), datetime(2026, 9, 14, 10, 0, tzinfo=ET), PRODUCT)


def surface():
    puts = [contract("PUT", 320+i, -d) for i, d in enumerate((.08, .10, .12, .15, .18, .20, .25))]
    calls = [contract("CALL", 340+i, d) for i, d in enumerate((.08, .10, .12, .15, .18, .20, .25))]
    wings = [contract("PUT", 319, -.04, "0.05", "0.06"), contract("CALL", 347, .04, "0.05", "0.06")]
    return OptionSurface("AAPL", "2026-09-14", tuple(puts+calls+wings+[contract("CALL", 310, ".90", ".90", "1.00"), contract("CALL", 311, ".80", ".20", ".22")]), "indicative", Availability.AVAILABLE)


def evidence(direction=90, range_score=20):
    return EvidenceBundle(True, direction, range_score, 80, Decimal("1"), "v1", "hash", (), None, None)


def test_enumerates_governed_delta_ladder_and_preserves_rejections() -> None:
    result = StructureGenerator.generate(surface(), evidence(), StructureConfig("BULLISH", Decimal("330"), Decimal("350"), Decimal("331"), Decimal("351"), Decimal("100")))
    attempted = {item.target_delta for item in result.attempts}
    assert attempted == {Decimal("0.08"), Decimal("0.10"), Decimal("0.12"), Decimal("0.15"), Decimal("0.18"), Decimal("0.20"), Decimal("0.25"), Decimal("0.80"), Decimal("0.90")}
    structures = {item.candidate.structure_type for item in result.attempts if item.candidate}
    assert StructureType.PUT_CREDIT_SPREAD in structures
    assert StructureType.CALL_DEBIT_SPREAD in structures
    assert all(item.accepted or item.reason_codes for item in result.attempts)


def test_bearish_direction_generates_call_credit_and_put_debit_spreads() -> None:
    chain = (
        contract("CALL", 340, .10, "0.30", "0.32"),
        contract("CALL", 341, .04, "0.05", "0.06"),
        contract("PUT", 320, -.10, "0.30", "0.32"),
        contract("PUT", 319, -.04, "0.05", "0.06"),
        contract("PUT", 350, -.90, ".90", "1.00"),
        contract("PUT", 349, -.80, ".20", ".22"),
    )
    result = StructureGenerator.generate(
        OptionSurface("AAPL", "2026-09-14", chain, "indicative", Availability.AVAILABLE), evidence(),
        StructureConfig("BEARISH", Decimal("318"), Decimal("339"), Decimal("317"), Decimal("338"), Decimal("100")),
    )
    structures = {item.candidate.structure_type for item in result.attempts if item.candidate}
    assert StructureType.CALL_CREDIT_SPREAD in structures
    assert StructureType.PUT_DEBIT_SPREAD in structures


def test_strong_direction_conditionally_searches_025_and_rejects_risky_width() -> None:
    result = StructureGenerator.generate(surface(), evidence(95), StructureConfig("BULLISH", Decimal("318"), Decimal("350"), Decimal("317"), Decimal("351"), Decimal("40"), allow_delta_25=True))
    assert Decimal("0.25") in {item.target_delta for item in result.attempts}
    assert any("MAX_LOSS_LIMIT" in item.reason_codes for item in result.attempts)


def test_range_regime_generates_asymmetric_condor_and_butterfly_uses_landing_zone() -> None:
    config = StructureConfig("NEUTRAL", Decimal("318"), Decimal("350"), Decimal("317"), Decimal("351"), Decimal("600"), landing_zone=Decimal("340"))
    result = StructureGenerator.generate(surface(), evidence(20, 90), config)
    assert any(item.candidate and item.candidate.structure_type is StructureType.IRON_CONDOR for item in result.attempts)
    assert result.butterfly_body == Decimal("340")


def test_neutral_regime_emits_debit_and_iron_butterflies_from_landing_zone() -> None:
    chain = (
        contract("CALL", 335, .65, "6.80", "7.00"),
        contract("CALL", 340, .50, "3.50", "3.70"),
        contract("CALL", 345, .30, "1.80", "2.00"),
        contract("PUT", 335, -.30, "1.80", "2.00"),
        contract("PUT", 340, -.50, "3.50", "3.70"),
        contract("PUT", 345, -.65, "6.80", "7.00"),
    )
    result = StructureGenerator.generate(
        OptionSurface("AAPL", "2026-09-14", chain, "indicative", Availability.AVAILABLE),
        evidence(20, 90),
        StructureConfig("NEUTRAL", Decimal("330"), Decimal("350"), Decimal("330"), Decimal("350"), Decimal("500"), landing_zone=Decimal("340")),
    )
    candidates = {item.candidate.structure_type: item.candidate for item in result.attempts if item.candidate}
    assert candidates[StructureType.DEBIT_BUTTERFLY].net_debit.amount == Decimal("2.00")
    assert candidates[StructureType.IRON_BUTTERFLY].net_credit.amount == Decimal("3.00")


def test_gamma_liquidity_and_boundary_clearance_fail_closed() -> None:
    bad = list(surface().contracts)
    bad[1] = contract("PUT", 321, -.10, bid="0.00", ask="1.00", gamma="0.50", size=0)
    result = StructureGenerator.generate(OptionSurface("AAPL", "2026-09-14", tuple(bad), "indicative", Availability.AVAILABLE), evidence(), StructureConfig("BULLISH", Decimal("320"), Decimal("350"), Decimal("319"), Decimal("351"), Decimal("100")))
    attempt = next(item for item in result.attempts if item.target_delta == Decimal("0.10"))
    assert {"LIQUIDITY_REJECTED", "GAMMA_REJECTED", "TECHNICAL_CLEARANCE_REJECTED"}.issubset(attempt.reason_codes)


def test_vertical_credit_floor_and_absolute_short_delta_ceiling() -> None:
    def attempt(short_delta: str, short_bid: str):
        chain = (
            contract("CALL", 340, short_delta, short_bid, "1.00"),
            contract("CALL", 345, ".04", ".20", ".22"),
        )
        result = StructureGenerator.generate(
            OptionSurface("AAPL", "2026-09-14", chain, "indicative", Availability.AVAILABLE),
            evidence(),
            StructureConfig("BEARISH", Decimal("318"), Decimal("339"), Decimal("317"), Decimal("338"), Decimal("500")),
        )
        return next(row for row in result.attempts if row.target_delta == Decimal("0.25"))

    # .68 / 4.32 = 15.74% must now be rejected.
    assert "PROFIT_TO_MAX_LOSS_BELOW_MINIMUM" in attempt("0.25", "0.90").reason_codes
    accepted = attempt("0.25", "1.10")  # .88 / 4.12 = 21.36%
    assert accepted.candidate and accepted.candidate.structure_type is StructureType.CALL_CREDIT_SPREAD
    assert "PROFIT_TO_MAX_LOSS_BELOW_MINIMUM" in attempt("0.25", "0.80").reason_codes
    assert "SHORT_DELTA_LIMIT" in attempt("0.26", "1.10").reason_codes
    mixed = OptionSurface("AAPL", "2026-09-14", (
        contract("CALL", 340, ".26", ".90", "1.00"),
        contract("CALL", 341, ".24", "1.10", "1.12"),
        contract("CALL", 346, ".04", ".20", ".22"),
    ), "indicative", Availability.AVAILABLE)
    result = StructureGenerator.generate(mixed, evidence(), StructureConfig(
        "BEARISH", Decimal("318"), Decimal("339"), Decimal("317"), Decimal("338"), Decimal("500"),
    ))
    selected = next(row for row in result.attempts if row.target_delta == Decimal("0.25"))
    assert selected.candidate and selected.candidate.legs[0].contract_symbol == "AAPL-CALL-341"


def test_neutral_ladder_and_butterflies_do_not_inherit_vertical_return_floor() -> None:
    result = StructureGenerator.generate(surface(), evidence(20, 90), StructureConfig(
        "NEUTRAL", Decimal("318"), Decimal("350"), Decimal("317"), Decimal("351"), Decimal("600"),
        landing_zone=Decimal("340"),
    ))
    assert Decimal("0.25") not in {row.target_delta for row in result.attempts}
    assert all("PROFIT_TO_MAX_LOSS_BELOW_MINIMUM" not in row.reason_codes for row in result.attempts)
