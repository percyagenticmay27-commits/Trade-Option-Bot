"""Experimental Bollinger condor boundaries, not a probability model."""
from datetime import time,timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo

def condor_bands(bars,as_of):
    observed=as_of.astimezone(ZoneInfo("America/New_York"))
    rows=sorted((b for b in bars if b.timestamp+timedelta(minutes=5)<=observed
        and time(9,30)<=b.timestamp.astimezone(ZoneInfo("America/New_York")).time().replace(tzinfo=None)<time(16)),
        key=lambda b:b.timestamp)[-20:]
    if len(rows)!=20 or rows[-1].timestamp.date()!=observed.date() or observed-(rows[-1].timestamp+timedelta(minutes=5))>timedelta(minutes=5):
        raise ValueError("BOLLINGER_COMPLETED_BARS_UNAVAILABLE")
    for previous,current in zip(rows,rows[1:]):
        if current.timestamp<=previous.timestamp or (current.timestamp.date()==previous.timestamp.date() and current.timestamp-previous.timestamp!=timedelta(minutes=5)):
            raise ValueError("BOLLINGER_FIVE_MINUTE_GRID_UNAVAILABLE")
    closes=[D(b.close) for b in rows]
    if any(not p.is_finite() or p<=0 for p in closes):
        raise ValueError("BOLLINGER_PRICE_UNAVAILABLE")
    middle=sum(closes)/D(20)
    deviation=(sum((p-middle)**2 for p in closes)/D(20)).sqrt()
    if deviation<=0:raise ValueError("BOLLINGER_ZERO_VARIANCE")
    return {"length":20,"timeframe":"5minute","base_sigma":D("2.0"),"buffer_sigma":D(".20"),
        "method":"POPULATION_STDDEV_COMPLETED_RTH_CLOSES","middle":middle,
        "standard_deviation":deviation,"lower":middle-D(2)*deviation,"upper":middle+D(2)*deviation,
        "condor_lower":middle-D("2.2")*deviation,"condor_upper":middle+D("2.2")*deviation,
        "last_completed_bar":rows[-1].timestamp.isoformat(),
        "notice":"Range boundaries only; not calibrated containment or touch probabilities."}
