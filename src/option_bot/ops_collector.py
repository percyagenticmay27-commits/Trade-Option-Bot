"""Market-data collection through an injected read-only MCP caller."""
from __future__ import annotations
import copy, hashlib, json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from option_bot.operations import utc, stamp, ET, held_positions, BOOKS, validate_document
from option_bot.local_paper import FLAGS, _atomic, _fresh
from option_bot.contract_metadata import enrich_contract

ALLOWED = frozenset({"get_equity_historicals","get_equity_quotes","get_indexes",
                     "get_index_quotes","get_option_chains","get_option_instruments","get_option_quotes"})

def data(result):
    if not isinstance(result,dict): raise ValueError("PROVIDER_OBJECT_REQUIRED")
    for _ in range(3):
        if "data" not in result: return result
        result=result["data"]
        if not isinstance(result,dict): raise ValueError("PROVIDER_DATA_REQUIRED")
    return result

def rows(result, name):
    d=data(result)
    value=d.get(name)
    if not isinstance(value,list) or any(not isinstance(x,dict) for x in value):
        raise ValueError("PROVIDER_ROWS_REQUIRED:"+name)
    return value

def native_bars(item, now):
    if item.get("interval")!="5minute" or item.get("bounds")!="regular":
        raise ValueError("NATIVE_5MIN_RTH_REQUIRED")
    converted=[]
    for b in item.get("bars") or []:
        if b.get("session")!="reg" or b.get("interpolated") is True: continue
        ts=stamp(b["begins_at"])
        if ts+timedelta(minutes=5)>now: continue
        converted.append({"timestamp":b["begins_at"],"open":b["open_price"],
             "high":b["high_price"],"low":b["low_price"],"close":b["close_price"],
             "volume":b["volume"],"interpolated":False})
    return sorted(converted,key=lambda b:stamp(b["timestamp"]))

def quote_map(result):
    return {r["quote"]["instrument_id"]:r["quote"] for r in rows(result,"results") if r.get("quote")}

def fresh_quote(q, now):
    try:
        if not _fresh(q["updated_at"],now): return False
        keys=("bid_price","ask_price","bid_size","ask_size","mark_price","delta","gamma",
              "theta","vega","rho","implied_volatility","volume","open_interest")
        if any(not Decimal(str(q[k])).is_finite() for k in keys):return False
        return Decimal(str(q["bid_price"]))>=0 and Decimal(str(q["ask_price"]))>=Decimal(str(q["bid_price"]))
    except (ValueError,TypeError,KeyError,ArithmeticError):return False

def executable_quote(q, now):
    """Held exits do not require entry Greeks, volume, bars or an eligible signal."""
    try:
        return (_fresh(q["updated_at"],now)
                and all(Decimal(str(q[k])).is_finite() for k in ("bid_price","ask_price","bid_size","ask_size"))
                and Decimal(str(q["bid_price"]))>0
                and Decimal(str(q["ask_price"]))>=Decimal(str(q["bid_price"])))
    except (ValueError,TypeError,KeyError,ArithmeticError):return False

class Collector:
    def __init__(self, root, call, *, clock=utc):
        self.root=Path(root); self.call=call; self.clock=clock
        self.chains={}; self.instruments={}; self.indexes=None; self.bar_cache={}; self.raw=[]
    async def get(self,name,**arguments):
        if name not in ALLOWED:raise ValueError("MARKET_DATA_ALLOWLIST")
        response=await self.call(name,arguments)
        self.raw.append({"tool":name,"arguments":arguments,
                         "received_at":self.clock().isoformat(),"response":response})
        return response
    def archive(self,lane):
        p=self.root.parent/".ops-private/raw"
        p.mkdir(parents=True,exist_ok=True,mode=0o700)
        import os
        os.chmod(p.parent,0o700);os.chmod(p,0o700)
        name=lane+"_"+self.clock().strftime("%Y%m%dT%H%M%S%fZ")+".json"
        payload={"source":"ROBINHOOD_MCP_RESEARCH","lane":lane,"calls":self.raw}
        _atomic(p/name,payload);os.chmod(p/name,0o600)
        digest=hashlib.sha256((p/name).read_bytes()).hexdigest()
        self.raw=[]
        return str((p/name).relative_to(self.root.parent)),digest
    async def history(self):
        now=self.clock(); day=now.astimezone(ET).date().isoformat()
        # Warm up EMA450 using native provider bars. Subsequent fetches are incremental.
        start=(now-timedelta(days=21)).replace(hour=0,minute=0,second=0,microsecond=0)
        if all(s in self.bar_cache for s in ("SPY","QQQ")):
            start=min(stamp(v[-1]["timestamp"]) for v in self.bar_cache.values())-timedelta(minutes=5)
        result=await self.get("get_equity_historicals",symbols=["SPY","QQQ"],interval="5minute",
                 bounds="regular",adjustment_type="split",start_time=start.isoformat(),end_time=now.isoformat())
        items={r["symbol"]:r for r in rows(result,"results")}
        for s in ("SPY","QQQ"):
            incoming=native_bars(items[s],self.clock())
            merged={b["timestamp"]:b for b in self.bar_cache.get(s,[]) + incoming}
            # Cache is never restamped and cannot conceal a missing new completed bar.
            self.bar_cache[s]=sorted(merged.values(),key=lambda b:stamp(b["timestamp"]))[-2500:]
        return copy.deepcopy(self.bar_cache)
    async def discover(self,symbol,day):
        key=(symbol,day)
        if key in self.instruments:return self.instruments[key]
        chain_rows=rows(await self.get("get_option_chains",underlying_symbol=symbol),"chains")
        expected="SPXW" if symbol=="SPX" else "XSP"
        chains=[c for c in chain_rows if c.get("symbol")==expected and c.get("settle_on_open") is False
                and c.get("can_open_position") is True and day in (c.get("expiration_dates") or [])
                and Decimal(str(c.get("trade_value_multiplier")))==100]
        if not chains:raise ValueError("VERIFIED_PM_CHAIN_UNAVAILABLE:"+symbol)
        found={};seen=set()
        for chain in chains:
            for right in ("call","put"):
                retained=0
                # Verified upstream defect: omit tradability; enforce it locally.
                for identity in ({"chain_id":chain["id"]},{"chain_symbol":expected}):
                    cursor=None
                    for _ in range(50):
                        args={**identity,"expiration_dates":day,"type":right,"state":"active"}
                        if cursor:args["cursor"]=cursor
                        response=await self.get("get_option_instruments",**args)
                        for r in rows(response,"instruments"):
                            if (r.get("chain_id")!=chain["id"] or r.get("chain_symbol")!=expected
                                or r.get("expiration_date")!=day or r.get("type")!=right
                                or r.get("state")!="active" or r.get("tradability")!="tradable"):
                                continue
                            row=enrich_contract(symbol,{**r,"symbol":r["id"],"instrument_id":r["id"],
                                "trade_value_multiplier":chain["trade_value_multiplier"],
                                "settle_on_open":chain["settle_on_open"]})
                            found[r["id"]]=row;retained+=1
                        nxt=data(response).get("next")
                        if not nxt:break
                        cursor=(parse_qs(urlsplit(nxt).query).get("cursor") or [None])[0] if "?" in nxt or nxt.startswith("http") else nxt
                        identity_key=(json.dumps(identity,sort_keys=True),right,cursor)
                        if not cursor or identity_key in seen:raise ValueError("INVALID_CONTRACT_PAGINATION")
                        seen.add(identity_key)
                    else:raise ValueError("CONTRACT_PAGINATION_LIMIT")
                    if retained:break
                if not retained:raise ValueError("CONTRACT_LOOKUP_INCOMPLETE:"+symbol+":"+right)
        if not found:raise ValueError("NO_NATIVE_CONTRACTS:"+symbol)
        self.instruments={k:v for k,v in self.instruments.items() if k[1]==day}
        self.instruments[key]=list(found.values())
        return self.instruments[key]
    async def quotes(self,ids):
        ids=sorted(set(ids));result={}
        for start in range(0,len(ids),20):
            block=ids[start:start+20]
            received=quote_map(await self.get("get_option_quotes",instrument_ids=block))
            if any(i not in block for i in received):raise ValueError("QUOTE_ID_MISMATCH")
            result.update(received)
        return result
    async def entry(self):
        self.raw=[];now=self.clock();day=now.astimezone(ET).date().isoformat()
        bars=await self.history()
        contracts={s:await self.discover(s,day) for s in ("SPX","XSP")}
        # Preserve held IDs even if the provider now marks them untradable for new entry.
        held=held_positions(self.root)
        for positions in held.values():
            for p in positions:
                if p["symbol"] not in contracts:continue
                for leg in p["legs"]:
                    if any(c["instrument_id"]==leg["instrument_id"] for c in contracts[p["symbol"]]):continue
                    contracts[p["symbol"]].append(enrich_contract(p["symbol"],{
                        "symbol":leg["contract_symbol"],"instrument_id":leg["instrument_id"],
                        "chain_symbol":"SPXW" if p["symbol"]=="SPX" else p["symbol"],
                        "expiration_date":leg["expiration"],"type":leg["right"].lower(),
                        "strike_price":leg["strike"],"trade_value_multiplier":p["product"]["multiplier"],
                        "settle_on_open":False,"exercise_style":p["product"]["exercise_style"].lower()}))
        if self.indexes is None:
            self.indexes=rows(await self.get("get_indexes",symbols="SPX,XSP"),"indexes")
        if {r["symbol"] for r in self.indexes}!={"SPX","XSP"}:raise ValueError("EXACT_INDEX_IDENTITIES_REQUIRED")
        # Quotes are acquired last. Expired observations are excluded, never restamped.
        eq=rows(await self.get("get_equity_quotes",symbols=["SPY","QQQ"]),"results")
        iq=rows(await self.get("get_index_quotes",instrument_ids=[r["id"] for r in self.indexes]),"quotes")
        spots={q["symbol"]:Decimal(str(q["value"])) for q in iq}
        coverage={}
        held_ids={leg["instrument_id"] for ps in held.values() for p in ps for leg in p["legs"]}
        for s,available in list(contracts.items()):
            if s not in spots:raise ValueError("CURRENT_INDEX_REFERENCE_REQUIRED:"+s)
            selected={}
            for right in ("call","put"):
                candidates=sorted((r for r in available if r["type"]==right),
                                  key=lambda r:abs(Decimal(str(r["strike_price"]))-spots[s]))
                selected.update({r["instrument_id"]:r for r in candidates[:80]})
            selected.update({r["instrument_id"]:r for r in available if r["instrument_id"] in held_ids})
            coverage[s]={"verified_metadata_count":len(available),"quoted_instrument_count":len(selected),
                "quote_scope":"NEAREST_80_LISTED_STRIKES_PER_RIGHT_PLUS_ALL_HELD",
                "full_universe_quotes":len(selected)==len(available)}
            contracts[s]=list(selected.values())
        qs=await self.quotes([r["instrument_id"] for v in contracts.values() for r in v])
        now=self.clock()
        references={}
        for r in eq:
            q=r.get("quote")
            if q and q.get("state")=="active" and q.get("has_traded") is True:
                references[q["symbol"]]={"symbol":q["symbol"],"price":q["last_trade_price"],"timestamp":q["venue_last_trade_time"]}
        for q in iq:
            identity=next((r for r in self.indexes if r["id"]==q["instrument_id"]),None)
            if identity is None or identity["symbol"]!=q["symbol"] or q["state"] not in ("","active"):
                raise ValueError("INDEX_QUOTE_IDENTITY_MISMATCH")
            references[q["symbol"]]={"symbol":q["symbol"],"price":q["value"],"timestamp":q["venue_timestamp"]}
        # If a long chain fetch consumed the reference freshness budget, recollect references.
        if any(not _fresh(r["timestamp"],now) for r in references.values()):
            eq=rows(await self.get("get_equity_quotes",symbols=["SPY","QQQ"]),"results")
            iq=rows(await self.get("get_index_quotes",instrument_ids=[r["id"] for r in self.indexes]),"quotes")
            references={}
            for r in eq:
                q=r.get("quote")
                if q and q["state"]=="active" and q["has_traded"] is True:
                    references[q["symbol"]]={"symbol":q["symbol"],"price":q["last_trade_price"],"timestamp":q["venue_last_trade_time"]}
            for q in iq:
                identity=next((r for r in self.indexes if r["id"]==q["instrument_id"]),None)
                if not identity or identity["symbol"]!=q["symbol"] or q["state"] not in ("","active"):raise ValueError("INDEX_QUOTE_IDENTITY_MISMATCH")
                references[q["symbol"]]={"symbol":q["symbol"],"price":q["value"],"timestamp":q["venue_timestamp"]}
        now=self.clock()
        doc={**FLAGS,"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,
             "generated_at_utc":now.isoformat(),"symbols":{},
             "market_context":{"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,
                 "order_submission_enabled":False,"benchmark_bars":bars,"reference_quotes":references}}
        excluded={}
        for s in contracts:
            keep=[{**r,"quote":qs[r["instrument_id"]]} for r in contracts[s]
                  if r["instrument_id"] in qs and fresh_quote(qs[r["instrument_id"]],now)]
            excluded[s]=len(contracts[s])-len(keep)
            doc["symbols"][s]={"bar_source_symbol":"SPY","bars":bars["SPY"],"contracts":keep}
        archive,digest=self.archive("entry")
        doc["acquisition"]={"raw_archive":archive,"sha256":digest,"excluded_stale_or_incomplete_quotes":excluded,"coverage":coverage}
        ok,reason=validate_document(doc,self.clock())
        if not ok:raise ValueError(reason)
        from option_bot.live_scan import indicators_for_bars, _bars
        from option_bot.collection_policy import collection_plan
        plans={}
        for s in ("SPX","XSP"):
            plan=collection_plan(indicators_for_bars(_bars(doc["symbols"][s])))
            plans[s]={**plan,"bar_source_symbol":"SPY","last_completed_bar":bars["SPY"][-1]["timestamp"]}
        plan={"source":"ROBINHOOD_MCP_RESEARCH","research_only":True,"order_submission_enabled":False,
              "generated_at_et":self.clock().astimezone(ET).isoformat(),"symbols":plans}
        # Dataclass indicator values contain Decimal; retain precision as strings.
        return doc,json.loads(json.dumps(plan,default=str))
    async def management(self):
        self.raw=[];held=held_positions(self.root)
        ids=[leg["instrument_id"] for ps in held.values() for p in ps for leg in p["legs"]]
        # Refresh known opposite-side contracts too, preserving existing Barney defense opportunities.
        documents={}
        for book,(_,source,_) in BOOKS.items():
            from option_bot.operations import read
            documents[book]=read(self.root/source,{}) or {}
            if held[book]:
                ids.extend(r["instrument_id"] for item in documents[book].get("symbols",{}).values()
                           for r in item.get("contracts",[]) if r.get("instrument_id"))
        qs=await self.quotes(ids) if ids else {}
        now=self.clock();out={}
        for book,ps in held.items():
            doc=copy.deepcopy(documents[book])
            doc.update(FLAGS,source="ROBINHOOD_MCP_RESEARCH",research_only=True,
                       generated_at_utc=now.isoformat(),collection_scope="HELD_LEG_MANAGEMENT_ONLY")
            doc.setdefault("symbols",{})
            # These dedicated documents can never be used for entry.
            for symbol,item in doc["symbols"].items():
                item["contracts"]=[{**r,"quote":qs[r["instrument_id"]]} for r in item.get("contracts",[])
                                   if r.get("instrument_id") in qs and executable_quote(qs[r["instrument_id"]],now)]
            issues=[]
            for p in ps:
                symbol=p["symbol"];item=doc["symbols"].setdefault(symbol,{"bars":[],"contracts":[]})
                existing={r["instrument_id"] for r in item["contracts"]}
                for leg in p["legs"]:
                    i=leg["instrument_id"]
                    if i not in qs or not executable_quote(qs[i],now):
                        issues.append("HELD_LEG_QUOTES_UNAVAILABLE");continue
                    if i not in existing:
                        item["contracts"].append(enrich_contract(symbol,{
                          "symbol":leg["contract_symbol"],"instrument_id":i,"chain_symbol":"SPXW" if symbol=="SPX" else symbol,
                          "expiration_date":leg["expiration"],"type":leg["right"].lower(),"strike_price":leg["strike"],
                          "trade_value_multiplier":p["product"]["multiplier"],"settle_on_open":False,
                          "exercise_style":p["product"]["exercise_style"].lower(),"quote":qs[i]}))
            out[book]={"document":doc,"issues":sorted(set(issues)),"open_count":len(ps)}
        archive,digest=self.archive("management")
        return out,{"raw_archive":archive,"sha256":digest,"held_leg_count":len(set(ids))}
