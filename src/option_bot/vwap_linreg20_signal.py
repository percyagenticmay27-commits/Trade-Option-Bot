"""Five-minute close-price linear-regression endpoint crossing session VWAP."""
from datetime import timedelta,time
from decimal import Decimal as D
from zoneinfo import ZoneInfo
from option_bot.indicators import session_vwap
ET=ZoneInfo("America/New_York")
STRATEGY="VWAP_PRICE_OR_LINREG20_SESSION_CROSS_SHADOW_V3_20261207"
PREFIX="vwap_linreg20_shadow"

def linreg_endpoint(values,length=20):
 """OLS y=a+b*x, x=0..length-1; return fitted newest point, offset zero."""
 if length<2 or len(values)<length:raise ValueError("LINREG_HISTORY_INSUFFICIENT")
 ys=[D(str(v)) for v in values[-length:]]
 if any(not y.is_finite() for y in ys):raise ValueError("NONFINITE_CLOSE")
 n=D(length);sx=D(length*(length-1)//2)
 sxx=D(length*(length-1)*(2*length-1)//6)
 sy=sum(ys,D(0));sxy=sum((D(i)*y for i,y in enumerate(ys)),D(0))
 slope=(n*sxy-sx*sy)/(n*sxx-sx*sx)
 intercept=(sy-slope*sx)/n
 return intercept+slope*D(length-1)

def evaluate(symbol,indicators,bars,now):
 out=dict(strategy=STRATEGY,symbol=symbol,status="WAIT",reason="LINREG20_VWAP_CROSS_NOT_CONFIRMED",
          direction=None,evidence=dict(original_cross_at=None,held_cross_sources=[],decision_bar_close_at=None),
          paper_only=True,broker_submissions=0)
 if now.tzinfo is None:
  out.update(status="DATA_UNAVAILABLE",reason="TIMEZONE_REQUIRED");return out
 rows=sorted((b for b in bars if b.timestamp.tzinfo is not None and
   time(9,30)<=b.timestamp.astimezone(ET).time().replace(tzinfo=None)<time(16) and
   b.timestamp+timedelta(minutes=5)<=now),key=lambda b:b.timestamp)
 if len(rows)<21:
  out.update(status="DATA_UNAVAILABLE",reason="LINREG20_TWO_WINDOWS_REQUIRE_21_BARS");return out
 if any(b.timestamp.second or b.timestamp.microsecond or b.timestamp.minute%5 for b in rows) or len({b.timestamp for b in rows})!=len(rows):
  out.update(status="DATA_UNAVAILABLE",reason="INVALID_OR_DUPLICATE_5MIN_GRID");return out
 if any(not all(v.is_finite() for v in (b.open,b.high,b.low,b.close)) or b.volume<=0 or
        b.low<=0 or b.low>min(b.open,b.close) or b.high<max(b.open,b.close) or b.high<b.low for b in rows):
  out.update(status="DATA_UNAVAILABLE",reason="INVALID_OHLC_OR_VOLUME");return out
 today=[b for b in rows if b.timestamp.astimezone(ET).date()==now.astimezone(ET).date()]
 if len(today)<2:
  out["reason"]="TWO_CURRENT_SESSION_CLOSES_REQUIRED";return out
 if today[0].timestamp.astimezone(ET).time().replace(tzinfo=None)!=time(9,30) or any(
   b.timestamp-a.timestamp!=timedelta(minutes=5) for a,b in zip(today,today[1:])):
  out.update(status="DATA_UNAVAILABLE",reason="CURRENT_SESSION_GRID_INCOMPLETE");return out
 end=today[-1].timestamp+timedelta(minutes=5)
 out["evidence"]["decision_bar_close_at"]=end.isoformat()
 if not 0<=(now-end).total_seconds()<=60:
  out["reason"]="NEXT_BAR_ENTRY_WINDOW_MISSED";return out
 closes=[b.close for b in rows]
 vw=session_vwap(today)
 first_index=len(rows)-len(today)
 lr=[linreg_endpoint(closes[:i+1]) if i>=19 else None for i in range(first_index,len(rows))]
 out["evidence"].update(next_bar_start=end.isoformat(),
   previous_bar_start=today[-2].timestamp.isoformat(),confirmation_bar_start=today[-1].timestamp.isoformat(),
   confirmation_bar_close_at=end.isoformat(),price_close=str(today[-1].close),
   linreg20=str(lr[-1]) if lr[-1] is not None else None,
   linreg20_previous=str(lr[-2]) if lr[-2] is not None else None,
   vwap=str(vw[-1]),vwap_previous=str(vw[-2]),
   linreg_source="REAL_CLOSE",linreg_length=20,linreg_offset=0,timeframe="5minute",
   regression_history_session="NY_RTH_INCLUDING_PRIOR_SESSIONS",vwap_session="CURRENT_NY_RTH",
   eligibility_window_start=today[0].timestamp.isoformat(),
   cross_policy="MOST_RECENT_CURRENT_SESSION_PRICE_OR_LINREG_CROSS_STILL_HELD",
   ema250_450_filter=False,ema50_entry_filter=False,vwap_slope_required=False,
   candle_body_wick_filters=False,opening_range_filter=False,heikin_ashi=False)
 events=[]
 for i in range(1,len(today)):
  at=today[i].timestamp+timedelta(minutes=5)
  for source,previous,current in [
    ("PRICE",today[i-1].close,today[i].close),("LINREG20",lr[i-1],lr[i])]:
   if previous is None or current is None:continue
   direction=("BULLISH" if previous<=vw[i-1] and current>vw[i] else
              "BEARISH" if previous>=vw[i-1] and current<vw[i] else None)
   if direction:events.append(dict(source=source,direction=direction,
     crossed_at=at.isoformat(),cross_bar_start=today[i].timestamp.isoformat(),
     value=str(current),vwap=str(vw[i])))
 out["evidence"]["session_cross_count"]=len(events)
 if not events:
  out["reason"]="NO_PRICE_OR_LINREG_VWAP_CROSS_SINCE_SESSION_OPEN";return out
 last_at=events[-1]["crossed_at"];last=[e for e in events if e["crossed_at"]==last_at]
 out["evidence"].update(latest_crosses=last,original_cross_at=last_at)
 if len({e["direction"] for e in last})!=1:
  out["reason"]="OPPOSING_PRICE_AND_LINREG_CROSSES_ON_SAME_BAR";return out
 direction=last[0]["direction"];values={"PRICE":today[-1].close,"LINREG20":lr[-1]}
 held=[e["source"] for e in last if values[e["source"]] is not None and (
     values[e["source"]]>vw[-1] if direction=="BULLISH" else values[e["source"]]<vw[-1])]
 if not held:
  out["reason"]="MOST_RECENT_SESSION_CROSS_NOT_STILL_HELD";return out
 out["evidence"].update(held_cross_sources=held,cross_reused_at_later_cycle=last_at!=end.isoformat())
 out.update(status="SIGNAL_OBSERVED",reason="CURRENT_SESSION_VWAP_CROSS_STILL_VALID",
   direction=direction,candidate_option_types=["put"] if direction=="BULLISH" else ["call"])
 return out


def entry_guard(item,research,now):
 """A completed, held session cross is the entry confirmation for this shadow.

 Native forming-bar opens and current-price/VWAP rechecks are not conditions.
 Current reference quotes remain necessary downstream for index projection;
 option fills still use fresh executable option quotes, never a synthetic open.
 """
 valid=(item.get("status")=="SIGNAL_OBSERVED" and
        item.get("direction") in ("BULLISH","BEARISH") and
        bool(item.get("evidence",{}).get("held_cross_sources")))
 return valid,("CONFIRMED_SESSION_CROSS_NO_NATIVE_OPEN_REQUIRED" if valid else
               "CONFIRMED_HELD_SESSION_CROSS_REQUIRED")
