from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal as D
import pytest
from option_bot.indicators import Bar

def bars():
    start=datetime(2026,10,27,9,30,tzinfo=ZoneInfo('America/New_York'))
    lows=[98,97,96,98,99,100,101,102]
    return [Bar(start+timedelta(minutes=5*i),D(x+1),D(x+3),D(x),D(x+2),100) for i,x in enumerate(lows)]

def test_nearest_confirmed_intraday_level_replaces_distant_previous_low():
    from option_bot.intraday_clearance import clearance_levels
    b=bars(); r=clearance_levels(b,b[-1].timestamp+timedelta(minutes=5))
    assert r['support']==D('96')
    assert r['opening_range_low']==D('96')
    assert r['vwap_slope']>0

def test_break_invalidates_and_completed_reclaim_restores_support():
    from option_bot.intraday_clearance import clearance_levels
    b=bars(); t=b[-1].timestamp
    b.append(Bar(t+timedelta(minutes=5),D('97'),D('98'),D('94'),D('95'),100))
    with pytest.raises(ValueError,match='INTRADAY_SUPPORT_UNAVAILABLE'):
        clearance_levels(b,b[-1].timestamp+timedelta(minutes=5),bias='BULLISH')
    b.append(Bar(t+timedelta(minutes=10),D('95'),D('100'),D('95'),D('99'),100))
    r=clearance_levels(b,b[-1].timestamp+timedelta(minutes=5),bias='BULLISH')
    assert r['support']==D('96')

def test_incomplete_opening_range_and_unfinished_bar_are_not_used():
    from option_bot.intraday_clearance import clearance_levels
    b=bars()
    with pytest.raises(ValueError,match='OPENING_RANGE_INCOMPLETE'):
        clearance_levels(b,b[2].timestamp)
