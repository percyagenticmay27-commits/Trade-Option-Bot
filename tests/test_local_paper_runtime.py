"""Real CLI lifecycle; only evaluation/clock are replaced at external seams."""
import json
from datetime import datetime as RealDatetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from option_bot import cli
from option_bot.domain import (Decision, ExerciseStyle, Money, OptionLeg, OptionRight,
    ProductMetadata, SettlementType, StructureType, TradeCandidate, TradeSide)
from option_bot.live_scan import EvaluatedSetup
from option_bot.portfolio import SelectableCandidate

ET = ZoneInfo("America/New_York")
DAY = "2026-10-12"


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    clock = {"now": RealDatetime(2026, 10, 12, 9, 50, tzinfo=ET)}
    class Clock(RealDatetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"].astimezone(tz) if tz else clock["now"].replace(tzinfo=None)
    monkeypatch.setattr(cli, "datetime", Clock)
    monkeypatch.setenv("OPTION_BOT_TIMEZONE", "America/New_York")
    monkeypatch.setenv("OPTION_BOT_DB_PATH", str(tmp_path / "audit.sqlite3"))
    path = tmp_path / "research.json"
    monkeypatch.setenv("ROBINHOOD_RESEARCH_SNAPSHOT_PATH", str(path))
    (tmp_path / "option_001_events.json").write_text(json.dumps({
        "trade_date": DAY, "daily_collection_status": "AVAILABLE",
        "scheduled_calendar_status": "AVAILABLE", "event_gate": "CLEAR",
        "scheduled_events": [], "symbols": [],
    }))
    def setup(symbol="MSFT", premium=Decimal(".50"), exposure="MEGACAP_TECH", pop=Decimal(".80")):
        legs = (OptionLeg(symbol + "-LONG", OptionRight.CALL, TradeSide.BUY,
                           Decimal("100"), DAY, 1),
                OptionLeg(symbol + "-SHORT", OptionRight.CALL, TradeSide.SELL,
                           Decimal("102.5"), DAY, 1))
        candidate = TradeCandidate(symbol + "-CALL", symbol, legs,
            ProductMetadata(symbol, 100, ExerciseStyle.AMERICAN, SettlementType.PHYSICAL, "16:00"),
            structure_type=StructureType.CALL_DEBIT_SPREAD, net_debit=Money(premium))
        selectable = SelectableCandidate(symbol, candidate.candidate_id, candidate.structure_type,
            Decimal("87"), premium * 100, exposure, maximum_profit=Decimal("200"),
            premium_type="DEBIT", entry_price=premium)
        return EvaluatedSetup(symbol, Decision.TRADE, selectable, 80, 0, 70,
                              Decimal("150"), (), "fixture-evidence", candidate, False,
                              pop, "fixture-pop-v1" if pop is not None else None)
    def snapshot(setups, stale=False, long_bid=".90", long_ask="1.00",
                 short_bid=".50", short_ask=".60"):
        timestamp = (clock["now"] - timedelta(seconds=120) if stale else clock["now"]).isoformat()
        symbols = {}
        for item in setups:
            symbols[item.symbol] = {"contracts": [{
                "symbol": leg.contract_symbol,
                "instrument_id": f"{item.symbol}-uuid-{index}",
                "chain_symbol": item.symbol, "expiration_date": DAY,
                "type": "call", "strike_price": str(leg.strike),
                "trade_value_multiplier": 100, "exercise_style": "american",
                "settle_on_open": False, "state": "active", "tradability": "tradable",
                "quote": {"instrument_id": f"{item.symbol}-uuid-{index}",
                    "updated_at": timestamp,
                    "bid_price": long_bid if index == 0 else short_bid,
                    "ask_price": long_ask if index == 0 else short_ask,
                    "bid_size": 10, "ask_size": 10, "mark_price": ".75",
                    "delta": ".20", "gamma": ".01", "theta": "-.1",
                    "vega": ".1", "rho": ".01", "implied_volatility": ".3",
                    "volume": 100, "open_interest": 100}
                } for index, leg in enumerate(item.trade_candidate.legs)], "bars": []}
        path.write_text(json.dumps({"source": "ROBINHOOD_MCP_RESEARCH", "research_only": True,
            "order_submission_enabled": False, "generated_at_utc": timestamp, "symbols": symbols}))
    def run(command="scan-once", setups=None):
        monkeypatch.setattr(cli, "evaluate_live_scan", lambda **_: tuple(setups or ()))
        return cli.main([command, "--output-dir", str(tmp_path),
                         "--config", "configs/option-001.json"])
    def report():
        return json.loads((tmp_path / "option_001_positions.json").read_text())
    return clock, setup, snapshot, run, report, tmp_path


def test_valid_robinhood_selection_opens_persistent_paper_position(runtime):
    clock, setup, snapshot, run, report, root = runtime
    item = setup()
    snapshot([item])
    assert run(setups=[item]) == 0
    positions = report()
    assert len(positions["open"]) == 1
    trade = positions["open"][0]
    assert trade["entry_price"] == "0.50"
    assert trade["maximum_loss"] == "50.00"
    assert trade["probability_of_profit"] == "0.80"
    assert trade["probability_model_version"] == "fixture-pop-v1"
    assert trade["minimum_probability_of_profit"] == "0.75"
    assert trade["legs"][0]["instrument_id"] == "MSFT-uuid-0"
    assert trade["paper_only"] is True
    assert trade["broker_execution_enabled"] is False
    assert run(setups=[item]) == 0
    assert len(report()["open"]) == 1
    summary = json.loads((root / "option_001_summary.json").read_text())
    assert summary["daily_entry_count"] == 1
    assert summary["open_count"] == 1


def test_missing_probability_of_profit_cannot_open(runtime):
    clock, setup, snapshot, run, report, root = runtime
    item = setup(pop=None)
    snapshot([item])
    assert run(setups=[item]) == 0
    assert report()["open"] == []
    assert report()["execution_rejections"] == [
        {"symbol": "MSFT", "reason": "PROBABILITY_OF_PROFIT_UNAVAILABLE"}
    ]


def test_probability_of_profit_below_75_percent_cannot_open(runtime):
    clock, setup, snapshot, run, report, root = runtime
    item = setup(pop=Decimal(".7499"))
    snapshot([item])
    assert run(setups=[item]) == 0
    assert report()["open"] == []
    assert report()["execution_rejections"] == [
        {"symbol": "MSFT", "reason": "PROBABILITY_OF_PROFIT_BELOW_MINIMUM"}
    ]


def test_probability_of_profit_at_75_percent_can_open(runtime):
    clock, setup, snapshot, run, report, root = runtime
    item = setup(pop=Decimal(".75"))
    snapshot([item])
    assert run(setups=[item]) == 0
    assert report()["open"][0]["probability_of_profit"] == "0.75"


def test_management_closes_at_profit_target_and_preserves_history(runtime):
    clock, setup, snapshot, run, report, root = runtime
    item = setup()
    snapshot([item])
    assert run(setups=[item]) == 0
    clock["now"] += timedelta(minutes=20)
    snapshot([item], long_bid="2.10", long_ask="2.20")
    assert run("manage-once") == 0
    assert report()["open"] == []
    assert len(report()["completed"]) == 1
    assert report()["completed"][0]["exit_reason"] == "PROFIT_TARGET"
    assert report()["completed"][0]["realized_pnl"] == "100.00"
    assert run("manage-once") == 0
    assert len(report()["completed"]) == 1


@pytest.mark.parametrize("hour,minute", [(9, 30), (12, 1), (13, 0)])
def test_entry_window_cannot_be_bypassed(runtime, hour, minute):
    clock, setup, snapshot, run, report, root = runtime
    clock["now"] = clock["now"].replace(hour=hour, minute=minute)
    item = setup()
    snapshot([item])
    assert run(setups=[item]) == 0
    assert report()["open"] == []
    summary = json.loads((root / "option_001_summary.json").read_text())
    assert "OUTSIDE_ENTRY_WINDOW" in summary["paper_execution_reasons"]


def test_stale_quotes_do_not_fill_and_time_exit_needs_fresh_quotes(runtime):
    clock, setup, snapshot, run, report, root = runtime
    item = setup()
    snapshot([item], stale=True)
    run(setups=[item])
    assert report()["open"] == []
    snapshot([item])
    assert run(setups=[item]) == 0
    clock["now"] = clock["now"].replace(hour=15, minute=30)
    snapshot([item], stale=True)
    assert run("close-all-paper") == 2
    assert len(report()["open"]) == 1
    assert report()["open"][0]["status"] == "DEGRADED"
    snapshot([item])
    assert run("close-all-paper") == 0
    assert report()["completed"][0]["exit_reason"] == "MANDATORY_TIME_EXIT"


def test_daily_risk_and_entry_count_survive_close_and_next_scan(runtime):
    clock, setup, snapshot, run, report, root = runtime
    first, second, third = setup("MSFT"), setup("META", exposure="OTHER"), setup("AAPL")
    snapshot([first, second, third])
    assert run(setups=[first, second]) == 0
    assert len(report()["open"]) == 2
    assert run("close-all-paper") == 0
    assert len(report()["completed"]) == 2
    assert run(setups=[third]) == 0
    assert report()["open"] == []
    summary = json.loads((root / "option_001_summary.json").read_text())
    assert summary["daily_entry_count"] == 2
    assert summary["daily_defined_loss"] == "100.00"


def test_empty_snapshot_does_not_erase_positions(runtime):
    clock, setup, snapshot, run, report, root = runtime
    first = setup()
    snapshot([first])
    assert run(setups=[first]) == 0
    snapshot([])
    assert run("manage-once") == 2
    assert len(report()["open"]) == 1
    assert report()["open"][0]["status"] == "DEGRADED"


def test_open_exposure_blocks_correlated_second_scan(runtime):
    clock, setup, snapshot, run, report, root = runtime
    first, second = setup("MSFT"), setup("META")
    snapshot([first, second])
    assert run(setups=[first]) == 0
    assert run(setups=[second]) == 0
    assert len(report()["open"]) == 1


@pytest.mark.parametrize("mutation,reason", [
    ("quote_id", "QUOTE_IDENTITY_MISMATCH"),
    ("expiry", "CONTRACT_IDENTITY_MISMATCH"),
    ("nan", "NONFINITE_PRICE"),
    ("missing_greeks", "RESEARCH_QUOTE_INCOMPLETE"),
    ("size", "INSUFFICIENT_QUOTED_SIZE"),
    ("wide", "NATURAL_PRICE_OUTSIDE_ENTRY_LIMIT"),
])
def test_invalid_or_unfillable_contract_cannot_open(runtime, mutation, reason):
    clock, setup, snapshot, run, report, root = runtime
    item = setup()
    snapshot([item])
    path = root / "research.json"
    document = json.loads(path.read_text())
    row = document["symbols"]["MSFT"]["contracts"][0]
    if mutation == "quote_id": row["quote"]["instrument_id"] = "wrong-uuid"
    if mutation == "expiry": row["expiration_date"] = "2026-10-13"
    if mutation == "nan": row["quote"]["bid_price"] = "NaN"
    if mutation == "missing_greeks": row["quote"].pop("delta")
    if mutation == "size": row["quote"]["ask_size"] = 0
    if mutation == "wide": row["quote"]["ask_price"] = "1.20"
    path.write_text(json.dumps(document))
    assert run(setups=[item]) == 0
    assert report()["open"] == []
    assert report()["execution_rejections"][0]["reason"] == reason


def test_half_max_loss_closes_at_natural_quote_without_any_order_transport(runtime, monkeypatch):
    clock, setup, snapshot, run, report, root = runtime
    monkeypatch.setattr(cli, "build_json_transport",
        lambda *_: (_ for _ in ()).throw(AssertionError("No broker transport allowed")))
    item = setup()
    snapshot([item])
    assert run(setups=[item]) == 0
    clock["now"] += timedelta(minutes=1)
    snapshot([item], long_bid=".70", long_ask=".80", short_bid=".40", short_ask=".50")
    assert run("manage-once") == 0
    assert report()["open"] == []  # $30 loss is more than half the $50 maximum loss.
    assert report()["completed"][0]["exit_reason"] == "HALF_MAX_LOSS"
    assert report()["completed"][0]["realized_pnl"] == "-30.00"


def test_last_entry_minute_is_inclusive(runtime):
    clock, setup, snapshot, run, report, root = runtime
    clock["now"] = clock["now"].replace(hour=10, minute=30, second=20)
    item = setup()
    snapshot([item])
    assert run(setups=[item]) == 0
    assert len(report()["open"]) == 1


def test_credit_spread_opens_and_closes_with_correct_cashflow_signs(runtime):
    from dataclasses import replace
    clock, setup, snapshot, run, report, root = runtime
    original = setup()
    legs = (
        replace(original.trade_candidate.legs[0], side=TradeSide.SELL),
        replace(original.trade_candidate.legs[1], strike=Decimal("101"), side=TradeSide.BUY),
    )
    trade = replace(original.trade_candidate, legs=legs, net_debit=None,
                    net_credit=Money(Decimal(".30")), structure_type=StructureType.CALL_CREDIT_SPREAD)
    selectable = replace(original.candidate, structure_type=StructureType.CALL_CREDIT_SPREAD,
        maximum_loss=Decimal("70"), maximum_profit=Decimal("30"), premium_type="CREDIT",
        entry_price=Decimal(".30"))
    item = replace(original, trade_candidate=trade, candidate=selectable)
    snapshot([item])
    assert run(setups=[item]) == 0
    assert report()["open"][0]["entry_price"] == "0.30"
    assert report()["open"][0]["maximum_loss"] == "70.00"
    assert [fill["side"] for fill in report()["open"][0]["entry_fills"]] == ["SELL", "BUY"]
    clock["now"] += timedelta(minutes=1)
    snapshot([item], long_bid=".50", long_ask=".60", short_bid=".50", short_ask=".60")
    assert run("manage-once") == 0
    assert report()["open"] == []
    trade = report()["completed"][0]
    assert trade["exit_reason"] == "PROFIT_TARGET"
    assert trade["exit_price"] == "0.10"
    assert trade["realized_pnl"] == "20.00"
    assert [fill["side"] for fill in trade["exit_fills"]] == ["BUY", "SELL"]

@pytest.mark.parametrize('multiplier,expected', [('100.0000',1),('100.5',0)])
def test_connector_decimal_multiplier_is_exact_not_truncated(runtime,multiplier,expected):
    clock,setup,snapshot,run,report,root=runtime
    item=setup();snapshot([item]);p=root/'research.json';d=json.loads(p.read_text())
    for c in d['symbols'][item.symbol]['contracts']:c['trade_value_multiplier']=multiplier
    p.write_text(json.dumps(d));assert run(setups=[item])==0
    assert len(report()['open'])==expected

def test_management_observations_record_stale_quotes_without_fake_pnl(runtime):
    clock,setup,snapshot,run,report,root=runtime
    item=setup();snapshot([item]);run(setups=[item])
    clock['now']+=timedelta(minutes=2)
    snapshot([item],stale=True);run(command='manage-once')
    rows=[json.loads(x) for x in (root/'position_observations'/f'{DAY}.jsonl').read_text().splitlines()]
    assert rows[-1]['position_id']==report()['open'][0]['position_id']
    assert rows[-1]['status']=='DEGRADED'
    assert rows[-1]['unrealized_pnl'] is None
