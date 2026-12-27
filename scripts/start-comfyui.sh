#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(cd "$script_dir/.." && pwd)"
state_dir="${COMFYUI_INSTALL_DIR:-$project_dir/backend/data/comfyui}"
pid_file="$state_dir/comfyui.pid"
log_file="$state_dir/comfyui.log"
port="${COMFYUI_PORT:-8188}"

if [[ ! -x "$state_dir/venv/bin/python" ]]; then
  echo "ComfyUI belum terpasang; layanan dilewati." >&2
  exit 0
fi

ready() {
  curl --fail --silent --max-time 3 "http://127.0.0.1:$port/system_stats" >/dev/null 2>&1
}

if systemctl --user cat fendy-clipper-comfyui.service >/dev/null 2>&1; then
  systemctl --user start fendy-clipper-comfyui.service
  for _attempt in $(seq 1 90); do
    if ready; then
      service_pid="$(systemctl --user show -p MainPID --value fendy-clipper-comfyui.service)"
      echo "ComfyUI lokal aktif di http://127.0.0.1:$port (PID $service_pid)."
      exit 0
    fi
    if ! systemctl --user is-active --quiet fendy-clipper-comfyui.service; then
      echo "User service ComfyUI gagal dimulai." >&2
      journalctl --user -u fendy-clipper-comfyui.service -n 60 --no-pager >&2 || true
      exit 1
    fi
    sleep 2
  done
  echo "ComfyUI belum siap setelah 180 detik. Cek journal user service." >&2
  exit 1
fi

mkdir -p "$state_dir"
if [[ -s "$pid_file" ]]; then
  existing_pid="$(cat "$pid_file")"
  if [[ "$existing_pid" =~ ^[0-9]+$ ]] && kill -0 "$existing_pid" 2>/dev/null; then
    if ready; then
      echo "ComfyUI lokal sudah aktif (PID $existing_pid)."
      exit 0
    fi
  fi
fi

nohup "$script_dir/run-comfyui.sh" >"$log_file" 2>&1 &
server_pid=$!
printf '%s\n' "$server_pid" >"$pid_file"

for _attempt in $(seq 1 90); do
  if ready; then
    echo "ComfyUI lokal aktif di http://127.0.0.1:$port (PID $server_pid)."
    exit 0
  fi
  if ! kill -0 "$server_pid" 2>/dev/null; then
    echo "ComfyUI gagal dimulai. Log terakhir:" >&2
    tail -80 "$log_file" >&2 || true
    exit 1
  fi
  sleep 2
done

echo "ComfyUI masih memuat. Cek log: $log_file" >&2
exit 1
