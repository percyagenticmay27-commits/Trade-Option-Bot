"""Public scan regressions for actual benchmark evidence and index units."""
import json
from datetime import datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest

from option_bot.domain import Decision
from option_bot.evidence import EvidenceEngine
from option_bot.live_scan import evaluate_live_scan
from option_bot.providers.robinhood_research import load_robinhood_research_surface, load_robinhood_research_bars

NOW = datetime.fromisoformat("2026-10-15T11:10:00-04:00")


def bar(stamp, price):
    return {"timestamp": stamp.isoformat(), "open": str(price), "high": str(price+D(".1")),
            "low": str(price-D(".1")), "close": str(price), "volume": 1000}


def document():
    current = [bar(NOW.replace(hour=9, minute=30)+timedelta(minutes=5*i), D("769")+D(i)/20) for i in range(20)]
    history = [bar(NOW.replace(day=day,hour=9,minute=30)+timedelta(minutes=5*i), D("768")+D(i)/100)
               for day in (8,9,12,13,14) for i in range(20)]
    contracts=[]
    for strike,delta,bid,ask in [("7675","-.20","2.10","2.20"),("7670","-.15","1.10","1.20")]:
        contracts.append({"symbol":"SPX-P"+strike,"instrument_id":"id-"+strike,
            "chain_symbol":"SPXW","settle_on_open":False,"trade_value_multiplier":"100",
            "expiration_date":"2026-10-15","type":"put","strike_price":strike,
            "state":"active","tradability":"tradable",
            "quote":{"bid_price":bid,"ask_price":ask,"bid_size":20,"ask_size":20,
                     "updated_at":NOW.isoformat(),"delta":delta,"gamma":".01","theta":"-.2",
                     "vega":".03","rho":".01","implied_volatility":".2","volume":100,"open_interest":100}})
    return {"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,"order_submission_enabled":False,
        "symbols":{"SPX":{"bar_source_symbol":"SPY","bars":history+current,"contracts":contracts}},
        "market_context":{"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,"order_submission_enabled":False,
            "benchmark_bars":{"SPY":current,"QQQ":current},
            "reference_quotes":{"SPY":{"symbol":"SPY","price":"770","timestamp":NOW.isoformat()},
                                "SPX":{"symbol":"SPX","price":"7723","timestamp":NOW.isoformat()}}}}


def run_scan(tmp_path, doc):
    path=tmp_path/"research.json";path.write_text(json.dumps(doc))
    forbidden=lambda *a: pytest.fail("Robinhood scan must never call broker/Alpaca transport")
    return evaluate_live_scan(symbols=("SPX",),trade_date="2026-10-15",as_of=NOW,
        paper_transport=forbidden,market_transport=forbidden,
        event_report={"scheduled_calendar_status":"AVAILABLE","event_gate":"CLEAR"},
        evidence_engine=EvidenceEngine.from_file(Path("configs/evidence-model-v1.json")),
        max_loss=D("500"),trade_threshold=75,watch_threshold=55,
        research_surface_provider=lambda s,e,t:load_robinhood_research_surface(path,s,e,NOW),
        research_bars_provider=lambda s,t:load_robinhood_research_bars(path,s))[0]


def test_real_scan_projects_proxy_levels_and_restores_alignment_votes(tmp_path):
    result=run_scan(tmp_path,document())
    assert result.decision is Decision.TRADE
    assert result.trade_candidate.legs[0].strike==D("7675")
    assert result.market_context["alignment"]["bullish_votes"]==2
    projection=result.market_context["technical_projection"]
    assert D(projection["ratio"])==D("7723")/D("770")
    assert D(projection["support"])>D("7675")
    assert projection["source_symbol"]=="SPY"
    assert projection["target_symbol"]=="SPX"


def test_missing_qqq_is_unavailable_not_a_zero_alignment_vote(tmp_path):
    doc=document();del doc["market_context"]["benchmark_bars"]["QQQ"]
    result=run_scan(tmp_path,doc)
    assert result.decision is Decision.DATA_UNAVAILABLE
    assert "MARKET_ALIGNMENT_UNAVAILABLE:QQQ" in result.reason_codes


def test_stale_index_reference_is_unavailable_not_false_technical_rejection(tmp_path):
    doc=document();doc["market_context"]["reference_quotes"]["SPX"]["timestamp"]=(NOW-timedelta(seconds=61)).isoformat()
    result=run_scan(tmp_path,doc)
    assert result.decision is Decision.DATA_UNAVAILABLE
    assert "INDEX_REFERENCE_UNAVAILABLE:SPX" in result.reason_codes


def test_missing_context_in_old_snapshot_cannot_silently_score_as_zero(tmp_path):
    doc=document();del doc["market_context"]
    result=run_scan(tmp_path,doc)
    assert result.decision is Decision.DATA_UNAVAILABLE
    assert "MARKET_ALIGNMENT_UNAVAILABLE:SPY" in result.reason_codes


def test_only_completed_current_rth_benchmark_bars_can_vote(tmp_path):
    doc=document()
    doc["market_context"]["benchmark_bars"]["QQQ"]=[bar(NOW,D("999"))]
    result=run_scan(tmp_path,doc)
    assert result.decision is Decision.DATA_UNAVAILABLE
    assert "MARKET_ALIGNMENT_UNAVAILABLE:QQQ" in result.reason_codes


def test_reference_symbol_mismatch_cannot_project_index_levels(tmp_path):
    doc=document();doc["market_context"]["reference_quotes"]["SPX"]["symbol"]="SPY"
    result=run_scan(tmp_path,doc)
    assert result.decision is Decision.DATA_UNAVAILABLE
    assert "INDEX_REFERENCE_UNAVAILABLE:SPX" in result.reason_codes


def test_raw_connector_benchmark_and_reference_data_reaches_real_scan(tmp_path):
    doc=document();ctx=doc["market_context"]
    historicals=[]
    for symbol,bars in ctx["benchmark_bars"].items():
        historicals.append({"symbol":symbol,"interval":"5minute","bounds":"regular","bars":[
            {"begins_at":b["timestamp"],"open_price":b["open"],"high_price":b["high"],
             "low_price":b["low"],"close_price":b["close"],"volume":b["volume"],"session":"reg"}
            for b in bars]})
    doc["market_context"]={k:v for k,v in ctx.items() if k in ("source","research_only","order_submission_enabled")}
    doc["market_context"].update({"historicals":historicals,
        "equity_quotes":[{"quote":{"symbol":"SPY","has_traded":True,"state":"active",
                                    "last_trade_price":"770","venue_last_trade_time":NOW.isoformat()}}],
        "index_quotes":[{"symbol":"SPX","value":"7723","venue_timestamp":NOW.isoformat(),
                          "updated_at":NOW.isoformat(),"state":""}]})
    result=run_scan(tmp_path,doc)
    assert result.decision is Decision.TRADE
    assert result.market_context["alignment"]["bullish_votes"]==2
    assert D(result.market_context["technical_projection"]["ratio"])==D("7723")/D("770")


def test_real_connector_underlying_symbols_do_not_collapse_paper_legs(tmp_path):
    from option_bot.local_paper import _quote_legs
    doc=document()
    # Actual Robinhood snapshots label every row with its underlying symbol.
    for row in doc["symbols"]["SPX"]["contracts"]:
        row["symbol"]="SPX"
        row["quote"]["instrument_id"]=row["instrument_id"]
    doc["generated_at_utc"]=NOW.isoformat()
    result=run_scan(tmp_path,doc)
    assert result.decision is Decision.TRADE
    legs=result.trade_candidate.legs
    assert len({leg.contract_symbol for leg in legs})==2
    credit,fills,matched=_quote_legs(result.trade_candidate,doc,NOW)
    assert credit==D("-.90")
    assert len(matched)==2


@pytest.mark.parametrize("damage",["gap","duplicate"])
def test_incomplete_or_duplicate_benchmark_grid_is_unavailable(tmp_path,damage):
    doc=document()
    rows=doc["market_context"]["benchmark_bars"]["QQQ"]
    doc["market_context"]["benchmark_bars"]["QQQ"] = ([rows[0],rows[-1]] if damage=="gap" else rows+[rows[5]])
    result=run_scan(tmp_path,doc)
    assert result.decision is Decision.DATA_UNAVAILABLE
    assert "MARKET_ALIGNMENT_UNAVAILABLE:QQQ" in result.reason_codes
