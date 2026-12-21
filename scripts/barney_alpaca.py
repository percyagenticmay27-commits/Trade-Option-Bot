"""Barney: read-only Alpaca quotes for held local paper spreads."""
import argparse, fcntl, json, os, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from option_bot.local_paper import _atomic, _fresh
from option_bot.providers.http import build_json_transport

ROOT=Path(__file__).resolve().parents[1]
def observe(ledger_path, fetch, destination):
    now=datetime.now(timezone.utc)
    ledger=json.loads(Path(ledger_path).read_text())
    positions=ledger.get("open",[])
    if not positions: return {"status":"IDLE","held":0}
    legs={str(l["instrument_id"]):l for p in positions for l in p["legs"]}
    try:
        data=fetch(list(legs))
        if not isinstance(data,dict): raise ValueError("INVALID_PROVIDER_PAYLOAD")
        normalized={}
        for instrument_id in legs:
            item=data.get(instrument_id,{})
            q=item.get("latestQuote",{})
            timestamp=q.get("t")
            if not _fresh(timestamp,now): raise ValueError("STALE_OR_MISSING_QUOTE:"+instrument_id)
            bid,ask=float(q.get("bp",0)),float(q.get("ap",0))
            if bid<=0 or ask<bid or int(q.get("bs",0))<1 or int(q.get("as",0))<1:
                raise ValueError("UNUSABLE_BID_ASK:"+instrument_id)
            normalized[instrument_id]={"instrument_id":instrument_id,"updated_at":timestamp,
                "bid_price":str(bid),"ask_price":str(ask),"bid_size":int(q["bs"]),"ask_size":int(q["as"])}
        _atomic(Path(destination),{"quotes":list(normalized.values()),"generated_at_utc":now.isoformat(),"source":"ALPACA_MARKET_DATA","paper_only":True})
        return {"status":"READY","held":len(positions),"legs":len(legs)}
    except (ValueError,KeyError,TypeError,OverflowError) as exc:
        Path(destination).unlink(missing_ok=True)
        return {"status":"DEGRADED","held":len(positions),"reason":str(exc)}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--once",action="store_true")
    args=ap.parse_args()
    ledger=Path(os.environ["OPTION_BOT_DB_PATH"]).parent/"option_001_paper_ledger.json"
    quote_path=ROOT/"results/barney_alpaca_quotes.json"
    snapshot_path=ROOT/"results/barney_management_snapshot.json"
    observation_dir=ROOT/"results/position_observations"
    observation_dir.mkdir(parents=True,exist_ok=True)
    transport=build_json_transport("https://data.alpaca.markets",os.environ["APCA_API_KEY_ID"],os.environ["APCA_API_SECRET_KEY"])
    def fetch(ids):
        positions=json.loads(ledger.read_text()).get("open",[])
        mapping={}
        for position in positions:
            for leg in position["legs"]:
                expiration=str(leg["expiration"]).replace("-","")[2:]
                strike=int(round(float(leg["strike"])*1000))
                root="SPXW" if position["symbol"]=="SPX" else position["symbol"]
                occ=f"{root}{expiration}{str(leg['right']).upper()[0]}{strike:08d}"
                mapping[str(leg["instrument_id"])]=occ
        if set(ids)!=set(mapping): raise ValueError("LEDGER_CHANGED_DURING_COLLECTION")
        result={}
        for instrument_id,occ in mapping.items():
            status,payload=transport("GET","/v1beta1/options/snapshots/"+quote(occ,safe=""),{},None)
            if status!=200: raise ValueError("ALPACA_HTTP_"+str(status))
            snapshot=payload.get("snapshots",{}).get(occ)
            if not snapshot: raise ValueError("ALPACA_CONTRACT_NOT_FOUND:"+occ)
            result[instrument_id]=snapshot
        return result
    while True:
        try:
            if not ledger.exists(): result={"status":"IDLE","held":0}
            else: result=observe(ledger,fetch,quote_path)
            if result["status"]=="READY":
                # Reuse held-leg identity checks; no entry or order API.
                subprocess.run([sys.executable,str(ROOT/"scripts/publish_paper_management_quotes.py"),
                    str(quote_path),str(ledger),str(snapshot_path)],cwd=ROOT,check=True,timeout=15,
                    env={**os.environ,"PYTHONPATH":str(ROOT/"src")})
                # Manager's existing flock ensures mutual exclusion with scheduled scans.
                proc=subprocess.run([str(ROOT/"scripts/run_option_bot.sh"),"manage-once"],cwd=ROOT,
                    env={**os.environ,"ROBINHOOD_RESEARCH_SNAPSHOT_PATH":str(snapshot_path)},timeout=45)
                result["management_exit_code"]=proc.returncode
                if proc.returncode:result["status"]="DEGRADED"
            with (observation_dir/(datetime.now(timezone.utc).date().isoformat()+".jsonl")).open("a") as out:
                out.write(json.dumps({"observed_at_utc":datetime.now(timezone.utc).isoformat(),**result})+"\n")
            print(json.dumps(result),flush=True)
        except Exception as exc:
            print(json.dumps({"status":"DEGRADED","error":str(exc)}),flush=True)
        if args.once:break
        time.sleep(30)
if __name__=="__main__":main()
