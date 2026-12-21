#!/usr/bin/env bash
# Reviewed operator step. Execute with administrator authentication.
set -euo pipefail
APP_ROOT=/home/tradebot/Trade-Option-Bot
[[ "$(id -u)" == 0 ]] || { echo "Run this reviewed installer as administrator."; exit 1; }
cd "$APP_ROOT"
sha256sum --check deploy/operations/RELEASE_SHA256.txt
.venv/bin/python - <<'PY_CHECK'
import json
from datetime import datetime,timezone
from option_bot.operations import phase
from pathlib import Path
if phase(datetime.now(timezone.utc),json.loads(Path("configs/option-001.json").read_text()))!="MARKET_CLOSED":
    raise SystemExit("Install after the cash session and two-minute bookkeeping window.")
PY_CHECK
[[ -x .venv-ops/bin/python ]] || { echo "Collector environment missing"; exit 1; }
TASK_BACKUP="/var/backups/option001-operations/$(date -u +%Y%m%dT%H%M%SZ)"
install -d -m 0700 "$TASK_BACKUP"
for unit in trade-option-bot-scan.timer trade-option-bot-scan.service trade-option-bot-manage.timer trade-option-bot-close.timer; do
  systemctl is-enabled "$unit" > "$TASK_BACKUP/$unit.enabled" 2>/dev/null || true
  if [[ -f "/etc/systemd/system/$unit" ]]; then
    cp -p "/etc/systemd/system/$unit" "$TASK_BACKUP/$unit"
  fi
done
for unit in trade-option-bot-operations.service trade-option-bot-watchdog.service trade-option-bot-watchdog.timer; do
  install -m 0644 "deploy/operations/$unit" "/etc/systemd/system/$unit"
done
systemctl daemon-reload
# Disable only OPTION-001 legacy wakes; no MES or other bot units.
for unit in trade-option-bot-scan.timer trade-option-bot-manage.timer trade-option-bot-close.timer; do
  if systemctl cat "$unit" >/dev/null 2>&1; then systemctl disable --now "$unit"; fi
done
systemctl enable --now trade-option-bot-operations.service trade-option-bot-watchdog.timer
systemctl is-active trade-option-bot-operations.service trade-option-bot-watchdog.timer
echo "UNIT_ROLLBACK_CHECKPOINT $TASK_BACKUP"
echo "Installed. Verify provider authorization and receipts; active is not proof of fresh data."
