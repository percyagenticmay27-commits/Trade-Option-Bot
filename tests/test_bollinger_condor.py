from datetime import datetime,timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo
from dataclasses import replace
import pytest
from option_bot.indicators import Bar
from option_bot.bollinger import condor_bands
from option_bot.structures import StructureConfig,StructureGenerator
from option_bot.providers.base import OptionSurface,Availability
from test_structures import contract,evidence

ET=ZoneInfo("America/New_York")
def bars():
    start=datetime(2026,10,23,9,30,tzinfo=ET)
    return tuple(Bar(start+timedelta(minutes=5*i),D(99 if i%2==0 else 101),D(102),D(98),D(99 if i%2==0 else 101),100) for i in range(20))

def test_bands_use_twenty_completed_five_minute_closes():
    rows=bars();now=rows[-1].timestamp+timedelta(minutes=5)
    partial=Bar(now,D(200),D(200),D(200),D(200),100)
    result=condor_bands(rows+(partial,),now)
    assert result["middle"]==D("100")
    assert result["standard_deviation"]==D("1")
    assert result["lower"]==D("98")
    assert result["upper"]==D("102")
    assert result["condor_lower"]==D("97.8")
    assert result["condor_upper"]==D("102.2")
    assert result["last_completed_bar"]==rows[-1].timestamp.isoformat()

def test_missing_bars_do_not_become_a_condor_signal():
    with pytest.raises(ValueError,match="BOLLINGER"):
        condor_bands(bars()[:19],bars()[-1].timestamp+timedelta(minutes=5))

@pytest.mark.parametrize("put_strike,call_strike,accepted",[(97,103,True),(98,103,False),(97,102,False)])
def test_both_condor_shorts_must_be_outside_buffered_bands(put_strike,call_strike,accepted):
    chain=(contract("PUT",put_strike,"-.10","1","1.05"),contract("PUT",put_strike-5,"-.03",".1",".15"),
           contract("CALL",call_strike,".10","1","1.05"),contract("CALL",call_strike+5,".03",".1",".15"))
    config=StructureConfig("NEUTRAL",D(90),D(110),D(90),D(110),D(500),
        condor_lower=D("97.8"),condor_upper=D("102.2"))
    result=StructureGenerator.generate(OptionSurface("AAPL","2026-09-14",chain,"indicative",Availability.AVAILABLE),evidence(),config)
    a=next(x for x in result.attempts if x.target_delta==D(".10"))
    assert a.accepted is accepted
    if not accepted:assert "BOLLINGER_CONDOR_CLEARANCE_REJECTED" in a.reason_codes
