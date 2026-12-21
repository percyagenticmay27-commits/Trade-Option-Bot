"""Enrich static metadata, validate and atomically publish a fresh snapshot."""
import argparse,json,os,tempfile
from datetime import datetime,timezone
from pathlib import Path
from option_bot.contract_metadata import enrich_contract
from option_bot.research_gate import validate_research_snapshot

def prepare(source,destination):
 document=json.loads(Path(source).read_text())
 for symbol,payload in document['symbols'].items():
  retained=[]
  for row in payload.get('contracts',[]):
   try: retained.append(enrich_contract(symbol,row))
   except (ValueError,TypeError,ArithmeticError):
    reasons=payload.setdefault('reason_codes',[])
    if 'CONTRACT_METADATA_UNVERIFIED' not in reasons:reasons.append('CONTRACT_METADATA_UNVERIFIED')
  payload['contracts']=retained
 target=Path(destination)
 with tempfile.NamedTemporaryFile(mode='w',dir=target.parent,prefix='.verified-research-',suffix='.json',delete=False) as f:
  json.dump(document,f);f.flush();os.fsync(f.fileno());tmp=Path(f.name)
 try:
  valid,reason=validate_research_snapshot(tmp,now=datetime.now(timezone.utc),max_age_seconds=60)
  if not valid:raise ValueError(reason)
  os.replace(tmp,target)
 finally:
  tmp.unlink(missing_ok=True)
 print('PUBLISHED_VERIFIED_RESEARCH',target)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('destination');a=p.parse_args();prepare(a.source,a.destination)
