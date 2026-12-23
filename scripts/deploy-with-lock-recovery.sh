#!/usr/bin/env bash
# Deploy ClipForge dengan pemulihan otomatis dari lock containerd.
#
# Perintah deployment tetap sama persis dengan standar repo:
#   docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot
# Bila export image gagal karena lock writer containerd yang basi, skrip ini
# membersihkan lock lalu mengulang sekali secara otomatis.
#
# Jalankan dari terminal interaktif (butuh sudo):
#   bash scripts/deploy-with-lock-recovery.sh
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

LOG="${DEPLOY_LOG:-/tmp/opencode/clipforge-deploy.log}"
mkdir -p "$(dirname "$LOG")"
: > "$LOG"

COMPOSE=(docker-compose --env-file .env up -d --build --force-recreate backend frontend telegram-bot)

run_compose() {
  echo "==> ${COMPOSE[*]}" | tee -a "$LOG"
  sudo "${COMPOSE[@]}" 2>&1 | tee -a "$LOG"
  return "${PIPESTATUS[0]}"
}

clear_containerd_lock() {
  echo "==> Lock containerd terdeteksi, membersihkan..." | tee -a "$LOG"
  sudo systemctl restart containerd
  sudo systemctl restart docker
  sleep 5
  sudo find /var/lib/containerd/tmpmounts -mindepth 1 -maxdepth 1 -exec rm -rf {} + 2>/dev/null
}

if run_compose; then
  exit 0
fi

if grep -q 'failed to open writer: ref moby/' "$LOG"; then
  clear_containerd_lock
  if run_compose; then
    exit 0
  fi
fi

echo "Deploy gagal. Lihat log: $LOG" | tee -a "$LOG"
exit 1
