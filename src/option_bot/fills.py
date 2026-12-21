"""Conservative paper fill model that never assumes midpoint execution."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from decimal import Decimal
from typing import Sequence
from zoneinfo import ZoneInfo

from option_bot.domain import PremiumType


ET = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class MultiLegQuote:
    timestamp: datetime
    natural_credit: Decimal
    midpoint_credit: Decimal
    complete: bool
    natural_debit: Decimal | None = None
    midpoint_debit: Decimal | None = None


@dataclass(frozen=True)
class FillDecision:
    filled: bool
    fill_credit: Decimal | None
    reason_code: str
    observed_at: datetime | None
    fill_debit: Decimal | None = None


class FillModel:
    def __init__(self, entry_deadline: time = time(12, 0)):
        self.entry_deadline = entry_deadline

    def evaluate(
        self,
        limit_price: Decimal,
        quote_sequence: Sequence[MultiLegQuote],
        premium_type: PremiumType = PremiumType.CREDIT,
    ) -> FillDecision:
        if limit_price <= 0:
            return FillDecision(False, None, "INVALID_LIMIT", None)
        for quote in quote_sequence:
            if quote.timestamp.tzinfo is None:
                return FillDecision(False, None, "QUOTE_TIME_NOT_AWARE", quote.timestamp)
            observed = quote.timestamp.astimezone(ET)
            if observed.time().replace(tzinfo=None) > self.entry_deadline:
                return FillDecision(False, None, "ENTRY_WINDOW_EXPIRED", observed)
            if not quote.complete:
                return FillDecision(False, None, "INCOMPLETE_MULTI_LEG_QUOTE", observed)
            if premium_type is PremiumType.DEBIT:
                if quote.natural_debit is None or quote.midpoint_debit is None:
                    return FillDecision(False, None, "INCOMPLETE_MULTI_LEG_QUOTE", observed)
                if quote.natural_debit <= limit_price:
                    fill = max(quote.natural_debit, quote.midpoint_debit)
                    fill = min(fill, limit_price)
                    return FillDecision(True, None, "NATURAL_LIMIT_FILLED", observed, fill)
            elif quote.natural_credit >= limit_price:
                fill = min(quote.natural_credit, quote.midpoint_credit)
                fill = max(fill, limit_price)
                return FillDecision(True, fill, "NATURAL_LIMIT_FILLED", observed)
        observed = quote_sequence[-1].timestamp if quote_sequence else None
        return FillDecision(False, None, "LIMIT_NOT_MARKETABLE", observed)
