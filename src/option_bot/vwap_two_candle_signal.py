"""Independent real-candle VWAP continuation signal. No EMA or OR gate."""
from datetime import timedelta,time
from decimal import Decimal as D
from zoneinfo import ZoneInfo
from option_bot.indicators import session_vwap
ET=ZoneInfo("America/New_York")
STRATEGY="VWAP_TWO_CANDLE_CONTINUATION_SHADOW_V1"
PREFIX="vwap_two_candle_shadow"

def evaluate(symbol,indicators,bars,now):
 out=dict(strategy=STRATEGY,symbol=symbol,status="WAIT",reason="TWO_CANDLE_CONFIRMATION_NOT_MET",
          direction=None,evidence={},paper_only=True,broker_submissions=0)
 if now.tzinfo is None:
  out.update(status="DATA_UNAVAILABLE",reason="TIMEZONE_REQUIRED");return out
 rows=sorted((b for b in bars if b.timestamp.tzinfo is not None and
   b.timestamp.astimezone(ET).date()==now.astimezone(ET).date() and
   time(9,30)<=b.timestamp.astimezone(ET).time().replace(tzinfo=None)<time(16) and
   b.timestamp+timedelta(minutes=5)<=now),key=lambda b:b.timestamp)
 if len(rows)<3:return out
 if rows[0].timestamp.astimezone(ET).time().replace(tzinfo=None)!=time(9,30) or any(
  y.timestamp-x.timestamp!=timedelta(minutes=5) for x,y in zip(rows,rows[1:])):
  out.update(status="DATA_UNAVAILABLE",reason="SESSION_GRID_INCOMPLETE");return out
 if any(not all(v.is_finite() for v in (b.open,b.high,b.low,b.close)) or b.volume<=0 or
        b.low<=0 or b.low>min(b.open,b.close) or b.high<max(b.open,b.close) or b.high<b.low for b in rows):
  out.update(status="DATA_UNAVAILABLE",reason="INVALID_OHLC_OR_VOLUME");return out
 vw=session_vwap(rows);first,second=rows[-2:]
 end=second.timestamp+timedelta(minutes=5)
 out["evidence"]=dict(first_bar_start=first.timestamp.isoformat(),second_bar_start=second.timestamp.isoformat(),
   next_bar_start=end.isoformat(),first_high=str(first.high),first_low=str(first.low),
   first_close=str(first.close),second_open=str(second.open),second_close=str(second.close),
   vwap=str(vw[-1]),vwap_previous=str(vw[-2]),vwap_two_back=str(vw[-3]),
   ema_filter=False,opening_range_filter=False,heikin_ashi=False)
 if not 0<=(now-end).total_seconds()<=60:
  out["reason"]="NEXT_BAR_ENTRY_WINDOW_MISSED";return out
 span=second.high-second.low
 if span<=0:out["reason"]="ZERO_RANGE_CONFIRMATION_CANDLE";return out
 body=abs(second.close-second.open)/span
 lower=(min(second.open,second.close)-second.low)/span
 upper=(second.high-max(second.open,second.close))/span
 out["evidence"].update(body_fraction=str(body),lower_wick_fraction=str(lower),upper_wick_fraction=str(upper))
 bull=(vw[-3]<vw[-2]<vw[-1] and first.close>vw[-2] and second.close>second.open and
       min(second.open,second.close)>vw[-1] and body>=D(".60") and lower<=D(".20") and
       (second.high-second.close)/span<=D(".20") and second.close>first.high)
 bear=(vw[-3]>vw[-2]>vw[-1] and first.close<vw[-2] and second.close<second.open and
       max(second.open,second.close)<vw[-1] and body>=D(".60") and upper<=D(".20") and
       (second.close-second.low)/span<=D(".20") and second.close<first.low)
 if bull or bear:
  out.update(status="SIGNAL_OBSERVED",reason="VWAP_SLOPE_AND_SECOND_REAL_CANDLE_CONFIRMED",
   direction="BULLISH" if bull else "BEARISH",candidate_option_types=["put"] if bull else ["call"])
 return out

def entry_guard(item,research,now):
 """Require authentic next-bar OPEN plus current reference quote; never substitute a quote for an open."""
 try:
  from datetime import datetime
  stamp=lambda v:datetime.fromisoformat(str(v).replace("Z","+00:00"))
  start=stamp(item["evidence"]["next_bar_start"]);vw=D(item["evidence"]["vwap"])
  row=research["entry_open_evidence"]["SPY"]
  if row["symbol"]!="SPY" or row["source"]!="ROBINHOOD_MCP_RESEARCH" or row.get("synthetic") is not False:
   raise ValueError("source")
  observed=stamp(row["observed_at"]);bar_start=stamp(row["bar_start"])
  if any(x.tzinfo is None for x in (start,observed,bar_start)) or bar_start!=start or not start<=observed<=now:
   raise ValueError("bar time")
  if not 0<=(now-start).total_seconds()<=60:raise ValueError("entry window")
  op=D(str(row["open"]))
  from option_bot.market_context import normalize_market_context
  refs=normalize_market_context(research["market_context"])["reference_quotes"]["SPY"]
  qt=stamp(refs["timestamp"]);price=D(str(refs["price"]))
  if qt.tzinfo is None or refs["symbol"]!="SPY" or not start<=qt<=now or (now-qt).total_seconds()>60:
   raise ValueError("quote time")
  if not op.is_finite() or not price.is_finite() or min(op,price)<=0:raise ValueError("price")
  side=(op>vw and price>vw) if item["direction"]=="BULLISH" else (op<vw and price<vw)
  if not side:return False,"NEXT_REAL_OPEN_OR_CURRENT_PRICE_WRONG_VWAP_SIDE"
  item["evidence"].update(next_real_open=str(op),next_real_open_observed_at=observed.isoformat(),
    current_spy_price=str(price),current_spy_quote_at=qt.isoformat(),
    option_fill_policy="FRESH_EXECUTABLE_QUOTES_IN_FIRST_60_SECONDS_NOT_HISTORICAL_OPEN")
  return True,None
 except (KeyError,ValueError,TypeError,ArithmeticError):
  return False,"VERIFIED_NEXT_REAL_BAR_OPEN_AND_CURRENT_QUOTE_REQUIRED"
