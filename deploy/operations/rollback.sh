#!/usr/bin/env bash
set -euo pipefail
[[ "$(id -u)" == 0 ]] || { echo "Administrator authentication required"; exit 1; }
[[ $# -eq 1 ]] || { echo "Provide the UNIT_ROLLBACK_CHECKPOINT path from install.sh"; exit 1; }
TASK_BACKUP="$1"
[[ "$TASK_BACKUP" == /var/backups/option001-operations/* && -d "$TASK_BACKUP" ]] || exit 1
systemctl disable --now trade-option-bot-operations.service trade-option-bot-watchdog.timer
systemctl stop trade-option-bot-watchdog.service || true
for unit in trade-option-bot-scan.timer trade-option-bot-scan.service trade-option-bot-manage.timer trade-option-bot-close.timer; do
  if [[ -f "$TASK_BACKUP/$unit" ]]; then cp -p "$TASK_BACKUP/$unit" "/etc/systemd/system/$unit"; fi
done
systemctl daemon-reload
for unit in trade-option-bot-scan.timer trade-option-bot-manage.timer trade-option-bot-close.timer; do
  if [[ -f "$TASK_BACKUP/$unit.enabled" ]] && grep -qx enabled "$TASK_BACKUP/$unit.enabled"; then
    systemctl enable --now "$unit"
  fi
done
echo "Legacy unit enablement restored. Preserve all ledgers, captures, OAuth files and source checkpoint."
