from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from option_bot.config import PAPER_BASE_URL
from option_bot.domain import (
    ExerciseStyle, Money, OptionLeg, OptionRight, PaperMultiLegOrder,
    PortfolioRiskState, Position, ProductMetadata, SettlementType,
    TradeCandidate, TradeSide,
)
from option_bot.fills import FillModel, MultiLegQuote
from option_bot.positions import PositionManager, PositionSnapshot
from option_bot.providers.alpaca_paper import AlpacaPaperClient
from option_bot.risk import RiskGovernor


ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 9, 14, 10, 0, tzinfo=ET)


def test_debit_candidate_completes_paper_entry_fill_and_exit_lifecycle() -> None:
    product = ProductMetadata(
        "AAPL", 100, ExerciseStyle.AMERICAN,
        SettlementType.PHYSICAL, "16:00",
    )
    legs = (
        OptionLeg("C100B", OptionRight.CALL, TradeSide.BUY, Decimal("100"), "2026-09-14", 1),
        OptionLeg("C105S", OptionRight.CALL, TradeSide.SELL, Decimal("105"), "2026-09-14", 1),
    )
    candidate = TradeCandidate(
        "AAPL-CALL-DEBIT", "AAPL", legs, product,
        net_debit=Money(Decimal("2.00")),
    )
    risk = RiskGovernor(
        per_trade_limit=Decimal("500"),
        daily_limit=Decimal("500"),
    ).validate_candidate(
        candidate,
        PortfolioRiskState("2026-09-14", 0, Money(Decimal("0"))),
        NOW,
    )
    assert risk.allowed

    order = PaperMultiLegOrder(
        "paper-local-1", candidate, Money(Decimal("2.00")), NOW
    )
    sent = []
    client = AlpacaPaperClient(
        PAPER_BASE_URL,
        lambda method, path, params, body: (
            sent.append(body) or (201, {"id": "paper-1", "status": "accepted"})
        ),
    )
    assert client.submit_multileg(order).status == "accepted"
    assert len(sent) == 1
    quote = MultiLegQuote(
        NOW, Decimal("0"), Decimal("0"), True,
        natural_debit=Decimal("1.90"),
        midpoint_debit=Decimal("1.75"),
    )
    fill = FillModel().evaluate(
        order.limit_price.amount, (quote,), order.premium_type
    )
    assert fill.filled and fill.fill_debit == Decimal("1.90")

    position = Position(
        "position-1", candidate, NOW,
        entry_price=Money(fill.fill_debit),
    )
    snapshot = PositionSnapshot(
        option_data_fresh=True,
        current_debit=Decimal("3.45"),
        underlying_price=Decimal("102"),
        thesis_intact=True,
        invalidation_level=Decimal("99"),
        daily_stop_hit=False,
    )
    action = PositionManager().evaluate(
        position, snapshot, datetime(2026, 9, 14, 11, 0, tzinfo=ET)
    )
    assert action.action == "CLOSE"
    assert action.reason_code == "PROFIT_TARGET"
