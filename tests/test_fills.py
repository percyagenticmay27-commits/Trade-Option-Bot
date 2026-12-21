from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from option_bot.domain import PremiumType
from option_bot.fills import FillModel, MultiLegQuote


ET = ZoneInfo("America/New_York")


def quote(at, natural, midpoint, complete=True, natural_debit=None, midpoint_debit=None):
    return MultiLegQuote(
        datetime(2026, 9, 14, *at, tzinfo=ET),
        Decimal(natural), Decimal(midpoint), complete,
        Decimal(natural_debit) if natural_debit is not None else None,
        Decimal(midpoint_debit) if midpoint_debit is not None else None,
    )


def test_does_not_assume_midpoint_fill() -> None:
    decision = FillModel().evaluate(Decimal("0.30"), [quote((10, 0), "0.20", "0.35")])
    assert not decision.filled and decision.reason_code == "LIMIT_NOT_MARKETABLE"


def test_natural_fill_and_price_improvement_are_bounded_by_midpoint() -> None:
    decision = FillModel().evaluate(Decimal("0.30"), [quote((10, 0), "0.32", "0.36")])
    assert decision.filled
    assert Decimal("0.30") <= decision.fill_credit <= Decimal("0.36")


def test_debit_fill_uses_natural_cost_and_never_assumes_midpoint() -> None:
    unfilled = FillModel().evaluate(
        Decimal("2.00"),
        [quote((10, 0), "0", "0", natural_debit="2.10", midpoint_debit="1.80")],
        PremiumType.DEBIT,
    )
    assert not unfilled.filled and unfilled.reason_code == "LIMIT_NOT_MARKETABLE"

    filled = FillModel().evaluate(
        Decimal("2.00"),
        [quote((10, 0), "0", "0", natural_debit="1.90", midpoint_debit="1.75")],
        PremiumType.DEBIT,
    )
    assert filled.filled
    assert filled.fill_debit == Decimal("1.90")
    assert filled.fill_credit is None


def test_incomplete_multileg_quote_rejected_and_unfilled_expires_at_noon_et() -> None:
    assert FillModel().evaluate(Decimal("0.30"), [quote((10, 0), "0.40", "0.45", False)]).reason_code == "INCOMPLETE_MULTI_LEG_QUOTE"
    expired = FillModel().evaluate(Decimal("0.30"), [quote((12, 1), "0.20", "0.35")])
    assert not expired.filled and expired.reason_code == "ENTRY_WINDOW_EXPIRED"
