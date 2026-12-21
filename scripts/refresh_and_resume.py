"""Publish actual Robinhood data and resume the waiting paper cycle."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from prepare_robinhood_snapshot import prepare
from option_bot.research_gate import validate_research_snapshot
from option_bot.refresh_recovery import recover_cycle

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate")
    parser.add_argument("--command", choices=("scan-once","manage-once","close-all-paper"), default="scan-once")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/option-001.json").read_text())
    def run(command):
        environment = dict(os.environ, OPTION_BOT_TIMEZONE="America/New_York",
            ROBINHOOD_RESEARCH_SNAPSHOT_PATH=str(root / "results/robinhood_option_research.json"))
        return subprocess.run(["bash", str(root / "scripts/run_option_bot.sh"), command],
                              cwd=root, env=environment, check=False).returncode
    result = recover_cycle(args.candidate, root / "results", args.command,
        publish=prepare, validate=validate_research_snapshot, run=run, config=config)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "RESUMED" else 66 if result["status"] == "REFRESH_RETRY_REQUIRED" else 75

if __name__ == "__main__":
    raise SystemExit(main())
