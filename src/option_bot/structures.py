"""Enumerate governed 0DTE structures across the complete delta ladder."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from option_bot.domain import Money, OptionLeg, OptionRight, StructureType, TradeCandidate, TradeSide
from option_bot.evidence import EvidenceBundle
from option_bot.payoff import PayoffProfile
from option_bot.providers.base import Availability, NormalizedOptionContract, OptionSurface


MIN_CREDIT_PROFIT_TO_MAX_LOSS = Decimal("0.20")

BASE_DELTAS = tuple(Decimal(value) for value in ("0.08", "0.10", "0.12", "0.15", "0.18", "0.20"))


@dataclass(frozen=True)
class StructureConfig:
    bias: str
    support: Decimal
    resistance: Decimal
    expected_lower: Decimal
    expected_upper: Decimal
    max_loss: Decimal
    allow_delta_25: bool = False
    landing_zone: Decimal | None = None
    delta_tolerance: Decimal = Decimal("0.025")
    max_gamma: Decimal = Decimal("0.20")
    min_size: int = 1
    max_relative_spread: Decimal = Decimal("0.50")
    max_credit_short_delta: Decimal = Decimal("0.25")
    min_credit_profit_to_max_loss: Decimal = MIN_CREDIT_PROFIT_TO_MAX_LOSS
    min_debit_short_delta: Decimal = Decimal("0.75")
    min_debit_profit_to_cost: Decimal = Decimal("0.20")
    directional_credit_only: bool = False
    call_debit_enabled: bool = False
    condor_lower: Decimal | None = None
    condor_upper: Decimal | None = None


@dataclass(frozen=True)
class StructureAttempt:
    target_delta: Decimal
    accepted: bool
    reason_codes: frozenset[str]
    candidate: TradeCandidate | None = None
    observed: dict | None = None


@dataclass(frozen=True)
class StructureGeneration:
    attempts: tuple[StructureAttempt, ...]
    butterfly_body: Decimal | None = None

    @property
    def candidates(self) -> tuple[TradeCandidate, ...]:
        return tuple(item.candidate for item in self.attempts if item.candidate is not None)


def _mid(contract: NormalizedOptionContract) -> Decimal:
    return (Decimal(contract.bid) + Decimal(contract.ask)) / 2


def _nearest(contracts, target):
    return min(contracts, key=lambda item: abs(abs(Decimal(item.delta)) - target), default=None)


def _leg(contract, side, quantity=1):
    return OptionLeg(contract.symbol, OptionRight(contract.right), side, Decimal(contract.strike), contract.expiration, quantity)


def _quality_reasons(contract: NormalizedOptionContract, config: StructureConfig) -> set[str]:
    reasons = set()
    bid, ask = Decimal(contract.bid), Decimal(contract.ask)
    midpoint = (bid + ask) / 2
    if contract.bid_size < config.min_size or contract.ask_size < config.min_size or midpoint <= 0 or (ask - bid) / midpoint > config.max_relative_spread:
        reasons.add("LIQUIDITY_REJECTED")
    if abs(Decimal(contract.gamma)) > config.max_gamma:
        reasons.add("GAMMA_REJECTED")
    return reasons


def _directional_debit_attempts(surface, config, calls, puts):
    """Use the short leg's absolute delta as a conservative finish-profit proxy.

    This is an explicitly authorized delta proxy, not a calibrated POP model
    or a probability of reaching the runtime's early profit target.
    """
    bullish = config.bias == "BULLISH"
    contracts = calls if bullish else puts
    structure = StructureType.CALL_DEBIT_SPREAD if bullish else StructureType.PUT_DEBIT_SPREAD
    shorts = [c for c in contracts
              if Decimal("0") < abs(Decimal(c.delta)) <= Decimal("1")
              and abs(Decimal(c.delta)) >= config.min_debit_short_delta
              and (Decimal(c.delta) > 0 if bullish else Decimal(c.delta) < 0)]
    if not shorts:
        return (StructureAttempt(config.min_debit_short_delta, False,
                frozenset({"DEBIT_SHORT_DELTA_FLOOR_NOT_FOUND"})),)
    attempts = []
    for short in shorts:
        target = abs(Decimal(short.delta))
        longs = [c for c in contracts
                 if c.expiration == short.expiration and c.product == short.product
                 and (Decimal(c.strike) < Decimal(short.strike) if bullish
                      else Decimal(c.strike) > Decimal(short.strike))]
        if not longs:
            attempts.append(StructureAttempt(target, False, frozenset({"LONG_WING_UNAVAILABLE"})))
        for long in longs:
            observed = {"structure": structure.value, "short_delta": str(abs(Decimal(short.delta))), "long_strike": long.strike, "short_strike": short.strike, "width": str(abs(Decimal(long.strike)-Decimal(short.strike))), "long_ask": long.ask, "short_bid": short.bid}
            reasons = _quality_reasons(long, config) | _quality_reasons(short, config)
            debit = Decimal(long.ask) - Decimal(short.bid)
            candidate = None
            observed["net_debit"] = str(debit)
            if debit <= 0:
                reasons.add("INVALID_NET_DEBIT")
            else:
                try:
                    legs = (_leg(long, TradeSide.BUY), _leg(short, TradeSide.SELL))
                    profile = PayoffProfile.evaluate_debit(legs, debit, long.product.multiplier)
                    observed.update(maximum_loss=str(profile.maximum_loss.amount), maximum_profit=str(profile.maximum_profit.amount), profit_to_cost=str(profile.maximum_profit.amount/profile.maximum_loss.amount))
                    if profile.maximum_loss.amount > config.max_loss:
                        reasons.add("MAX_LOSS_LIMIT")
                    if profile.maximum_profit.amount / profile.maximum_loss.amount < config.min_debit_profit_to_cost:
                        reasons.add("DEBIT_PROFIT_TO_COST_BELOW_MINIMUM")
                    if not reasons:
                        candidate = TradeCandidate(
                            f"{surface.symbol}-{structure.value}-{long.strike}-{short.strike}",
                            surface.symbol, legs, long.product,
                            structure_type=structure, net_debit=Money(debit),
                            probability_of_profit=target,
                            probability_model_version="short-leg-absolute-delta-proxy-v1",
                        )
                except (ValueError, ArithmeticError):
                    reasons.add("INVALID_PAYOFF")
            attempts.append(StructureAttempt(target, not reasons, frozenset(reasons), candidate, observed))
    return tuple(attempts)


def _neutral_butterfly_attempts(
    surface: OptionSurface,
    config: StructureConfig,
    calls: list[NormalizedOptionContract],
    puts: list[NormalizedOptionContract],
) -> tuple[StructureAttempt, ...]:
    target = Decimal("0.50")
    if config.landing_zone is None or not calls:
        return (StructureAttempt(target, False, frozenset({"LANDING_ZONE_UNAVAILABLE"})),)
    body_call = min(calls, key=lambda item: abs(Decimal(item.strike) - config.landing_zone))
    body_strike = Decimal(body_call.strike)
    lower_calls = [item for item in calls if Decimal(item.strike) < body_strike]
    upper_calls = [item for item in calls if Decimal(item.strike) > body_strike]
    attempts: list[StructureAttempt] = []
    if not lower_calls or not upper_calls:
        attempts.append(StructureAttempt(target, False, frozenset({"BUTTERFLY_WINGS_UNAVAILABLE"})))
    else:
        lower_call = max(lower_calls, key=lambda item: Decimal(item.strike))
        upper_call = min(upper_calls, key=lambda item: Decimal(item.strike))
        reasons = _quality_reasons(lower_call, config) | _quality_reasons(body_call, config) | _quality_reasons(upper_call, config)
        debit = Decimal(lower_call.ask) + Decimal(upper_call.ask) - (Decimal(body_call.bid) * 2)
        candidate = None
        if debit <= 0:
            reasons.add("INVALID_NET_DEBIT")
        else:
            try:
                legs = (
                    _leg(lower_call, TradeSide.BUY),
                    _leg(body_call, TradeSide.SELL, 2),
                    _leg(upper_call, TradeSide.BUY),
                )
                profile = PayoffProfile.evaluate_debit(legs, debit, body_call.product.multiplier)
                if profile.maximum_loss.amount > config.max_loss:
                    reasons.add("MAX_LOSS_LIMIT")
                if not reasons:
                    candidate = TradeCandidate(
                        f"{surface.symbol}-{StructureType.DEBIT_BUTTERFLY.value}-{body_strike}",
                        surface.symbol,
                        legs,
                        body_call.product,
                        structure_type=StructureType.DEBIT_BUTTERFLY,
                        net_debit=Money(debit),
                    )
            except ValueError:
                reasons.add("INVALID_PAYOFF")
        attempts.append(StructureAttempt(target, not reasons, frozenset(reasons), candidate))

    body_put = next((item for item in puts if Decimal(item.strike) == body_strike), None)
    lower_puts = [item for item in puts if Decimal(item.strike) < body_strike]
    if body_put is None or not lower_puts or not upper_calls:
        attempts.append(StructureAttempt(target, False, frozenset({"IRON_BUTTERFLY_WINGS_UNAVAILABLE"})))
    else:
        lower_put = max(lower_puts, key=lambda item: Decimal(item.strike))
        upper_call = min(upper_calls, key=lambda item: Decimal(item.strike))
        reasons = (
            _quality_reasons(lower_put, config)
            | _quality_reasons(body_put, config)
            | _quality_reasons(body_call, config)
            | _quality_reasons(upper_call, config)
        )
        credit = Decimal(body_put.bid) + Decimal(body_call.bid) - Decimal(lower_put.ask) - Decimal(upper_call.ask)
        candidate = None
        if credit <= 0:
            reasons.add("INSUFFICIENT_CREDIT")
        else:
            try:
                legs = (
                    _leg(lower_put, TradeSide.BUY),
                    _leg(body_put, TradeSide.SELL),
                    _leg(body_call, TradeSide.SELL),
                    _leg(upper_call, TradeSide.BUY),
                )
                profile = PayoffProfile.evaluate(legs, credit, body_call.product.multiplier)
                if profile.maximum_loss.amount > config.max_loss:
                    reasons.add("MAX_LOSS_LIMIT")
                if not reasons:
                    candidate = TradeCandidate(
                        f"{surface.symbol}-{StructureType.IRON_BUTTERFLY.value}-{body_strike}",
                        surface.symbol,
                        legs,
                        body_call.product,
                        Money(credit),
                        structure_type=StructureType.IRON_BUTTERFLY,
                    )
            except ValueError:
                reasons.add("INVALID_PAYOFF")
        attempts.append(StructureAttempt(target, not reasons, frozenset(reasons), candidate))
    return tuple(attempts)


class StructureGenerator:
    @staticmethod
    def generate(surface: OptionSurface, evidence: EvidenceBundle, config: StructureConfig) -> StructureGeneration:
        del evidence
        # The 0.25 target applies to directional credit spreads only.
        deltas = BASE_DELTAS if config.bias == "NEUTRAL" else BASE_DELTAS + (Decimal("0.25"),)
        if surface.availability is not Availability.AVAILABLE:
            return StructureGeneration(tuple(StructureAttempt(delta, False, frozenset({"SURFACE_UNAVAILABLE"})) for delta in deltas), config.landing_zone)
        puts = [item for item in surface.contracts if item.right == "PUT"]
        calls = [item for item in surface.contracts if item.right == "CALL"]
        attempts = []
        for target in deltas:
            if config.bias == "BEARISH":
                eligible_shorts = [item for item in calls if abs(Decimal(item.delta)) <= config.max_credit_short_delta]
                short = _nearest(eligible_shorts, target)
                wings = [item for item in calls if short and Decimal(item.strike) > Decimal(short.strike)]
                structure = StructureType.CALL_CREDIT_SPREAD
            elif config.bias == "NEUTRAL":
                short_put, short_call = _nearest(puts, target), _nearest(calls, target)
                put_wings = [item for item in puts if short_put and Decimal(item.strike) < Decimal(short_put.strike)]
                call_wings = [item for item in calls if short_call and Decimal(item.strike) > Decimal(short_call.strike)]
                if (short_put is None or short_call is None
                    or abs(abs(Decimal(short_put.delta)) - target) > config.delta_tolerance
                    or abs(abs(Decimal(short_call.delta)) - target) > config.delta_tolerance):
                    attempts.append(StructureAttempt(target, False, frozenset({"NO_NEAR_DELTA_CONTRACT"})))
                    continue
                if Decimal(short_put.strike) >= Decimal(short_call.strike):
                    attempts.append(StructureAttempt(target, False, frozenset({"OVERLAPPING_SHORT_STRIKES"})))
                    continue
                short = short_put
                wings = put_wings
                structure = StructureType.IRON_CONDOR
            else:
                eligible_shorts = [item for item in puts if abs(Decimal(item.delta)) <= config.max_credit_short_delta]
                short = _nearest(eligible_shorts, target)
                wings = [item for item in puts if short and Decimal(item.strike) < Decimal(short.strike)]
                structure = StructureType.PUT_CREDIT_SPREAD
            reasons: set[str] = set()
            if short is None or abs(abs(Decimal(short.delta)) - target) > config.delta_tolerance:
                all_shorts = calls if structure is StructureType.CALL_CREDIT_SPREAD else puts
                closest = _nearest(all_shorts, target)
                over_limit = closest is not None and abs(abs(Decimal(closest.delta)) - target) <= config.delta_tolerance and abs(Decimal(closest.delta)) > config.max_credit_short_delta
                code = "SHORT_DELTA_LIMIT" if structure in {StructureType.PUT_CREDIT_SPREAD, StructureType.CALL_CREDIT_SPREAD} and over_limit else "NO_NEAR_DELTA_CONTRACT"
                attempts.append(StructureAttempt(target, False, frozenset({code})))
                continue
            if structure is StructureType.IRON_CONDOR and config.condor_lower is not None and config.condor_upper is not None:
                if Decimal(short_put.strike) >= config.condor_lower or Decimal(short_call.strike) <= config.condor_upper:
                    reasons.add("BOLLINGER_CONDOR_CLEARANCE_REJECTED")
            reasons |= _quality_reasons(short, config)
            if structure in {StructureType.PUT_CREDIT_SPREAD, StructureType.CALL_CREDIT_SPREAD} and abs(Decimal(short.delta)) > config.max_credit_short_delta:
                reasons.add("SHORT_DELTA_LIMIT")
            strike = Decimal(short.strike)
            if structure is StructureType.PUT_CREDIT_SPREAD and (strike >= config.support or strike >= config.expected_lower):
                reasons.add("TECHNICAL_CLEARANCE_REJECTED")
            if structure is StructureType.CALL_CREDIT_SPREAD and (strike <= config.resistance or strike <= config.expected_upper):
                reasons.add("TECHNICAL_CLEARANCE_REJECTED")
            if not wings:
                reasons.add("PROTECTIVE_WING_UNAVAILABLE")
                attempts.append(StructureAttempt(target, False, frozenset(reasons)))
                continue
            wing = max(wings, key=lambda item: Decimal(item.strike)) if structure in {StructureType.PUT_CREDIT_SPREAD, StructureType.IRON_CONDOR} else min(wings, key=lambda item: Decimal(item.strike))
            reasons |= _quality_reasons(wing, config)
            legs = (_leg(short, TradeSide.SELL), _leg(wing, TradeSide.BUY))
            credit = Decimal(short.bid) - Decimal(wing.ask)
            if structure is StructureType.IRON_CONDOR:
                short_call = _nearest(calls, target)
                call_wings = [item for item in calls if short_call and Decimal(item.strike) > Decimal(short_call.strike)]
                if short_call is None or not call_wings:
                    reasons.add("PROTECTIVE_WING_UNAVAILABLE")
                else:
                    call_wing = min(call_wings, key=lambda item: Decimal(item.strike))
                    reasons |= _quality_reasons(short_call, config) | _quality_reasons(call_wing, config)
                    legs += (_leg(short_call, TradeSide.SELL), _leg(call_wing, TradeSide.BUY))
                    credit += Decimal(short_call.bid) - Decimal(call_wing.ask)
            observed = {"structure": structure.value, "short_delta": str(abs(Decimal(short.delta))), "short_strike": short.strike, "wing_strike": wing.strike, "width": str(abs(Decimal(short.strike)-Decimal(wing.strike))), "net_credit": str(credit), "legs": [{"instrument_id": leg.contract_symbol, "strike": str(leg.strike), "side": leg.side.value} for leg in legs]}
            candidate = None
            probability_of_profit = Decimal("1") - abs(Decimal(short.delta))
            if structure is StructureType.IRON_CONDOR and short_call is not None:
                probability_of_profit -= abs(Decimal(short_call.delta))
            probability_of_profit = max(Decimal("0"), probability_of_profit)
            observed["probability_proxy"] = str(probability_of_profit)
            if credit <= 0:
                reasons.add("INSUFFICIENT_CREDIT")
            else:
                try:
                    profile = PayoffProfile.evaluate(legs, credit, surface.contracts[0].product.multiplier)
                    observed.update(maximum_loss=str(profile.maximum_loss.amount), maximum_profit=str(profile.maximum_profit.amount), profit_to_max_loss=str(profile.maximum_profit.amount/profile.maximum_loss.amount) if profile.maximum_loss.amount else None)
                    if profile.maximum_loss.amount > config.max_loss:
                        reasons.add("MAX_LOSS_LIMIT")
                    if structure in {StructureType.PUT_CREDIT_SPREAD, StructureType.CALL_CREDIT_SPREAD, StructureType.IRON_CONDOR} and profile.maximum_loss.amount > 0 and profile.maximum_profit.amount / profile.maximum_loss.amount < max(MIN_CREDIT_PROFIT_TO_MAX_LOSS, config.min_credit_profit_to_max_loss):
                        reasons.add("PROFIT_TO_MAX_LOSS_BELOW_MINIMUM")
                    if not reasons:
                        candidate = TradeCandidate(
                            f"{surface.symbol}-{structure.value}-{target}", surface.symbol,
                            legs, surface.contracts[0].product, Money(credit),
                            structure_type=structure,
                            probability_of_profit=probability_of_profit,
                            probability_model_version="short-delta-implied-pop-v1",
                        )
                except ValueError:
                    reasons.add("INVALID_PAYOFF")
            attempts.append(StructureAttempt(target, not reasons, frozenset(reasons), candidate, observed))
        if ((config.bias == "BULLISH" and config.call_debit_enabled)
                or (config.bias in {"BULLISH", "BEARISH"} and not config.directional_credit_only)):
            attempts.extend(_directional_debit_attempts(surface, config, calls, puts))
        elif config.bias == "NEUTRAL":
            attempts.extend(_neutral_butterfly_attempts(surface, config, calls, puts))
        return StructureGeneration(tuple(attempts), config.landing_zone)
