import json
from pathlib import Path
from scripts.barney_alpaca import observe
def test_idle_does_not_fetch(tmp_path):
 ledger=tmp_path/"positions.json";ledger.write_text(json.dumps({"open":[]}))
 called=[]
 result=observe(ledger,lambda ids:called.append(ids),tmp_path/"quotes.json")
 assert result["status"]=="IDLE" and called==[]
def test_rejects_stale_held_leg(tmp_path):
 ledger=tmp_path/"positions.json";ledger.write_text(json.dumps({"open":[{"symbol":"SPX","legs":[{"instrument_id":"SPXW261028P07720000","strike":"7720","right":"PUT"}]}]}))
 result=observe(ledger,lambda ids:{"SPXW261028P07720000":{"latestQuote":{"bp":1,"ap":2,"bs":1,"as":1,"t":"2020-01-01T00:00:00Z"}}},tmp_path/"quotes.json")
 assert result["status"]=="DEGRADED" and not (tmp_path/"quotes.json").exists()
