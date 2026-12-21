#!/usr/bin/env python3
import base64,hashlib,http.server,json,os,secrets,urllib.parse,requests
from pathlib import Path
CLIENT_ID="LtLiNmbs9owbYfWgBlC68Z2VujIPuvGoAiSYr8xW"
REDIRECT="http://127.0.0.1:8765/callback"
ROOT=Path("/home/tradebot/Trade-Option-Bot/state")
ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
verifier=secrets.token_urlsafe(64)
challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
state=secrets.token_urlsafe(24)
params={"response_type":"code","client_id":CLIENT_ID,"redirect_uri":REDIRECT,"scope":"internal","state":state,"code_challenge":challenge,"code_challenge_method":"S256","resource":"https://agent.robinhood.com/mcp/trading"}
url="https://robinhood.com/oauth?"+urllib.parse.urlencode(params)
class Handler(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  p=urllib.parse.urlparse(self.path)
  q=urllib.parse.parse_qs(p.query)
  ok=p.path=="/callback" and q.get("state",[""])[0]==state and bool(q.get("code"))
  if ok:
   try:
    r=requests.post("https://api.robinhood.com/oauth2/token/",data={"grant_type":"authorization_code","client_id":CLIENT_ID,"code":q["code"][0],"redirect_uri":REDIRECT,"code_verifier":verifier,"resource":"https://agent.robinhood.com/mcp/trading"},timeout=20)
    r.raise_for_status()
    payload=r.json()
    if not payload.get("access_token"): raise ValueError("No access token")
    path=ROOT/"barney_robinhood_oauth.json"
    fd=os.open(path,os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f: json.dump({"client_id":CLIENT_ID,"token":payload},f)
    print("OAUTH_TOKEN_SAVED",flush=True)
    message="Barney Robinhood authorization succeeded. You may close this tab."
   except Exception as e:
    print("OAUTH_EXCHANGE_FAILED",type(e).__name__,str(e)[:120],flush=True)
    message="Authorization exchange failed. Return to ChatGPT."
  else:
   print("OAUTH_CALLBACK_REJECTED",flush=True)
   message="Authorization cancelled or state invalid."
  self.send_response(200);self.send_header("Content-Type","text/plain");self.end_headers();self.wfile.write(message.encode())
 def log_message(self,*args):pass
print("AUTHORIZATION_URL="+url,flush=True)
http.server.HTTPServer(("127.0.0.1",8765),Handler).handle_request()
