"""Completed RTH intraday levels; prior-session extremes are context only."""
from datetime import time,timedelta
from zoneinfo import ZoneInfo
from option_bot.indicators import session_vwap

ET=ZoneInfo('America/New_York')
POLICY='CONFIRMED_INTRADAY_CLEARANCE_V1'

def clearance_levels(bars,as_of,bias='BULLISH'):
    now=as_of.astimezone(ET)
    current=sorted((b for b in bars if b.timestamp.astimezone(ET).date()==now.date()
        and time(9,30)<=b.timestamp.astimezone(ET).time().replace(tzinfo=None)<time(16)
        and b.timestamp+timedelta(minutes=5)<=as_of),key=lambda b:b.timestamp)
    if (len(current)<3 or [b.timestamp.astimezone(ET).time().replace(tzinfo=None) for b in current[:3]]
        !=[time(9,30),time(9,35),time(9,40)]):
        raise ValueError('OPENING_RANGE_INCOMPLETE')
    if any(y.timestamp-x.timestamp!=timedelta(minutes=5) for x,y in zip(current,current[1:])):
        raise ValueError('INTRADAY_BAR_GRID_INCOMPLETE')
    if now-(current[-1].timestamp+timedelta(minutes=5))>timedelta(minutes=5):
        raise ValueError('INTRADAY_BARS_STALE')
    price=current[-1].close
    opening_low=min(b.low for b in current[:3]); opening_high=max(b.high for b in current[:3])
    levels=[('support',opening_low,2,'OPENING_RANGE_LOW'),('resistance',opening_high,2,'OPENING_RANGE_HIGH')]
    for i in range(2,len(current)-2):
        neighbors=current[i-2:i]+current[i+1:i+3]
        if all(current[i].low<b.low for b in neighbors):
            levels.append(('support',current[i].low,i+2,'SWING_LOW'))
        if all(current[i].high>b.high for b in neighbors):
            levels.append(('resistance',current[i].high,i+2,'SWING_HIGH'))
    audit=[]; valid={'support':[],'resistance':[]}
    for side,level,confirmed,source in levels:
        active=True; broken=False; reclaimed=False
        for b in current[confirmed:]:
            breach=b.close<level if side=='support' else b.close>level
            reclaim=b.close>level if side=='support' else b.close<level
            if breach:active=False;broken=True
            elif not active and reclaim:active=True;reclaimed=True
        eligible=active and (level<price if side=='support' else level>price)
        audit.append({'side':side,'level':str(level),'source':source,
            'confirmed_at':(current[confirmed].timestamp+timedelta(minutes=5)).isoformat(),
            'active':active,'broken_observed':broken,'reclaimed_observed':reclaimed,'eligible':eligible})
        if eligible:valid[side].append(level)
    support=max(valid['support'],default=None);resistance=min(valid['resistance'],default=None)
    if bias in {'BULLISH','NEUTRAL'} and support is None:
        raise ValueError('INTRADAY_SUPPORT_UNAVAILABLE')
    if bias in {'BEARISH','NEUTRAL'} and resistance is None:
        raise ValueError('INTRADAY_RESISTANCE_UNAVAILABLE')
    vwaps=session_vwap(current)
    return {'policy':POLICY,'support':support,'resistance':resistance,'price':price,
        'opening_range_low':opening_low,'opening_range_high':opening_high,'vwap':vwaps[-1],
        'vwap_slope':(vwaps[-1]-vwaps[-3])/2,'vwap_slope_units':'price_per_5minute_bar_over_2_intervals',
        'last_completed_bar':current[-1].timestamp.isoformat(),'levels':audit}
