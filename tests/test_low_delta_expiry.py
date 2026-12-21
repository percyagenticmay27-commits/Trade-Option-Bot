"""Real local paper lifecycle: <=.10 entry shorts bypass profit/time, never risk."""
import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
import pytest
from test_local_paper_runtime import runtime, ET
from option_bot import cli
from option_bot.domain import TradeSide, Money, StructureType

def credit(runtime, delta):
    clock, setup, snapshot, run, report, root = runtime
    original=setup()
    legs=(replace(original.trade_candidate.legs[0],side=TradeSide.SELL),
          replace(original.trade_candidate.legs[1],strike=Decimal("101"),side=TradeSide.BUY))
    trade=replace(original.trade_candidate,legs=legs,net_debit=None,net_credit=Money(Decimal(".30")),structure_type=StructureType.CALL_CREDIT_SPREAD)
    choice=replace(original.candidate,structure_type=StructureType.CALL_CREDIT_SPREAD,maximum_loss=Decimal("70"),maximum_profit=Decimal("30"),premium_type="CREDIT",entry_price=Decimal(".30"))
    item=replace(original,trade_candidate=trade,candidate=choice)
    snapshot([item]);path=root/"research.json";d=json.loads(path.read_text())
    d["symbols"]["MSFT"]["contracts"][0]["quote"]["delta"]=delta
    path.write_text(json.dumps(d));assert run(setups=[item]) == 0
    return item

@pytest.mark.parametrize("delta",["0.08","0.10"])
def test_low_delta_holds_past_profit_target_and_routine_close(runtime,delta):
    clock,setup,snapshot,run,report,root=runtime
    item=credit(runtime,delta)
    opened=report()["open"][0]
    assert opened.get("entry_short_deltas", [{}])[0].get("delta") == delta
    clock["now"]+=timedelta(minutes=1)
    snapshot([item],long_bid=".50",long_ask=".60",short_bid=".50",short_ask=".60")
    assert run("manage-once") == 0
    assert len(report()["open"]) == 1
    assert report()["open"][0]["last_reason"] == "LOW_DELTA_HOLD_TO_EXPIRY"
    clock["now"]=clock["now"].replace(hour=15,minute=31)
    snapshot([item],long_bid=".50",long_ask=".60",short_bid=".50",short_ask=".60")
    assert run("close-all-paper") == 0
    assert len(report()["open"]) == 1
    clock["now"]=clock["now"].replace(hour=16,minute=0)
    assert run("manage-once") == 0
    assert report()["open"] == []
    assert report()["completed"][0]["status"] == "EXPIRED"

def test_above_threshold_keeps_profit_exit(runtime):
    clock,setup,snapshot,run,report,root=runtime
    item=credit(runtime,"0.100001");clock["now"]+=timedelta(minutes=1)
    snapshot([item],long_bid=".50",long_ask=".60",short_bid=".50",short_ask=".60")
    assert run("manage-once") == 0
    assert report()["completed"][0]["exit_reason"] == "PROFIT_TARGET"

def test_low_delta_still_stops_at_adverse_risk(runtime):
    clock,setup,snapshot,run,report,root=runtime
    item=credit(runtime,"0.08");clock["now"]+=timedelta(minutes=1)
    snapshot([item],long_bid=".80",long_ask=".90",short_bid=".20",short_ask=".30")
    assert run("manage-once") == 0
    assert report()["open"] == []
    assert report()["completed"][0]["exit_reason"] == "HALF_MAX_LOSS"

def test_low_delta_can_be_explicitly_force_closed(runtime):
    clock,setup,snapshot,run,report,root=runtime
    item=credit(runtime,"0.08")
    assert cli.main(["close-all-paper","--force-expiry-holds","--output-dir",str(root),"--config","configs/option-001.json"]) == 0
    assert report()["open"] == []

@pytest.mark.parametrize("call_delta,held", [("0.08",True),("0.11",False)])
def test_condor_requires_both_short_entry_deltas_under_threshold(runtime,call_delta,held):
    from option_bot.domain import OptionLeg,OptionRight
    clock,setup,snapshot,run,report,root=runtime
    original=setup()
    legs=(
        OptionLeg("P-L",OptionRight.PUT,TradeSide.BUY,Decimal("99"),"2026-10-12",1),
        OptionLeg("P-S",OptionRight.PUT,TradeSide.SELL,Decimal("100"),"2026-10-12",1),
        OptionLeg("C-S",OptionRight.CALL,TradeSide.SELL,Decimal("102"),"2026-10-12",1),
        OptionLeg("C-L",OptionRight.CALL,TradeSide.BUY,Decimal("103"),"2026-10-12",1))
    trade=replace(original.trade_candidate,legs=legs,net_debit=None,net_credit=Money(Decimal(".60")),structure_type=StructureType.IRON_CONDOR)
    choice=replace(original.candidate,structure_type=StructureType.IRON_CONDOR,maximum_loss=Decimal("40"),maximum_profit=Decimal("60"),premium_type="CREDIT",entry_price=Decimal(".60"))
    item=replace(original,trade_candidate=trade,candidate=choice)
    snapshot([item]);path=root/"research.json";d=json.loads(path.read_text())
    for leg,row in zip(legs,d["symbols"]["MSFT"]["contracts"]):
        row["type"]=leg.right.value.lower()
        row["quote"].update(bid_price=".60" if leg.side is TradeSide.SELL else ".20",ask_price=".70" if leg.side is TradeSide.SELL else ".30")
        row["quote"]["delta"]= "-0.08" if leg.contract_symbol=="P-S" else call_delta if leg.contract_symbol=="C-S" else ".05"
    path.write_text(json.dumps(d));assert run(setups=[item]) == 0
    assert len(report()["open"]) == 1
    clock["now"]+=timedelta(minutes=1);d["generated_at_utc"]=clock["now"].isoformat()
    for row in d["symbols"]["MSFT"]["contracts"]:
        row["quote"].update(updated_at=clock["now"].isoformat(),bid_price=".05",ask_price=".10")
    path.write_text(json.dumps(d));assert run("manage-once") == 0
    assert bool(report()["open"]) is held

def test_missing_entry_delta_keeps_standard_exit(runtime):
    clock,setup,snapshot,run,report,root=runtime
    item=credit(runtime,"0.08");path=root/"option_001_paper_ledger.json";d=json.loads(path.read_text())
    d["open"][0].pop("entry_short_deltas");path.write_text(json.dumps(d))
    clock["now"]+=timedelta(minutes=1)
    snapshot([item],long_bid=".50",long_ask=".60",short_bid=".50",short_ask=".60")
    assert run("manage-once") == 0
    assert report()["completed"][0]["exit_reason"] == "PROFIT_TARGET"
