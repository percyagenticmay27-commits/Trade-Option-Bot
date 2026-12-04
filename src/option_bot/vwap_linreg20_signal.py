"""Five-minute close-price linear-regression endpoint crossing session VWAP."""
from datetime import timedelta,time
from decimal import Decimal as D
from zoneinfo import ZoneInfo
from option_bot.indicators import session_vwap
from option_bot.vwap_two_candle_signal import entry_guard
ET=ZoneInfo("America/New_York")
STRATEGY="VWAP_LINREG20_CROSS_SHADOW_V1_20261204"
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
          direction=None,evidence={},paper_only=True,broker_submissions=0)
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
 if not 0<=(now-end).total_seconds()<=60:
  out["reason"]="NEXT_BAR_ENTRY_WINDOW_MISSED";return out
 closes=[b.close for b in rows]
 previous=linreg_endpoint(closes[:-1]);current=linreg_endpoint(closes);vw=session_vwap(today)
 out["evidence"]=dict(next_bar_start=end.isoformat(),
   previous_bar_start=today[-2].timestamp.isoformat(),confirmation_bar_start=today[-1].timestamp.isoformat(),
   confirmation_bar_close_at=end.isoformat(),price_close=str(today[-1].close),
   linreg20=str(current),linreg20_previous=str(previous),vwap=str(vw[-1]),vwap_previous=str(vw[-2]),
   linreg_source="REAL_CLOSE",linreg_length=20,linreg_offset=0,timeframe="5minute",
   regression_history_session="NY_RTH_INCLUDING_PRIOR_SESSIONS",vwap_session="CURRENT_NY_RTH",
   ema250_450_filter=False,ema50_entry_filter=False,vwap_slope_required=False,
   candle_body_wick_filters=False,opening_range_filter=False,heikin_ashi=False)
 bullish=previous<=vw[-2] and current>vw[-1]
 bearish=previous>=vw[-2] and current<vw[-1]
 if bullish or bearish:
  out.update(status="SIGNAL_OBSERVED",reason="LINREG20_CROSSED_ABOVE_VWAP" if bullish else "LINREG20_CROSSED_BELOW_VWAP",
    direction="BULLISH" if bullish else "BEARISH",candidate_option_types=["put"] if bullish else ["call"])
 return out
