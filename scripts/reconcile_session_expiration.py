"""Run local management only when a held paper position has reached RTH expiration."""
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from option_bot.session_expiration import expired_session_close

ROOT = Path("/home/tradebot/Trade-Option-Bot")
ledger = ROOT / "results/option_001_paper_ledger.json"
if ledger.exists():
    state = json.loads(ledger.read_text())
    now = datetime.now(ZoneInfo("America/New_York"))
    if any(expired_session_close(p, now) for p in state.get("open", [])):
        env = dict(os.environ, OPTION_BOT_TIMEZONE="America/New_York")
        raise SystemExit(subprocess.run(
            [str(ROOT / "scripts/run_option_bot.sh"), "manage-once"],
            cwd=ROOT, env=env, check=False).returncode)
print("NO_EXPIRED_OPEN_PAPER_POSITIONS")
