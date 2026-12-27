#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(cd "$script_dir/.." && pwd)"
install_dir="${COMFYUI_INSTALL_DIR:-$project_dir/backend/data/comfyui}"
app_dir="$install_dir/app"
python_bin="$install_dir/venv/bin/python"
listen_port="${COMFYUI_PORT:-8188}"
listen_host="${COMFYUI_HOST:-127.0.0.1}"

if [[ ! -x "$python_bin" || ! -f "$app_dir/main.py" ]]; then
  echo "ComfyUI belum terpasang. Jalankan scripts/install-comfyui.sh" >&2
  exit 1
fi

checkpoint="$app_dir/models/checkpoints/DreamShaper_8_pruned.safetensors"
if [[ ! -s "$checkpoint" ]]; then
  echo "Checkpoint DreamShaper 8 belum tersedia: $checkpoint" >&2
  exit 1
fi

export PYTHONUNBUFFERED=1
export COMFYUI_MODEL_DOWNLOAD_DISABLED="${COMFYUI_MODEL_DOWNLOAD_DISABLED:-false}"
args=(
  --listen "$listen_host"
  --port "$listen_port"
  --disable-auto-launch
  --disable-smart-memory
)
# Laptop ini memakai RTX 3050 4 GB; --lowvram memindahkan bobot yang tidak
# muat ke RAM supaya SD1.5 + IP-Adapter + ControlNet tetap bisa berjalan.
if [[ "${COMFYUI_LOWVRAM:-true}" == "true" ]]; then
  args+=(--lowvram)
fi
if [[ -n "${COMFYUI_EXTRA_ARGS:-}" ]]; then
  # shellcheck disable=SC2206
  args+=(${COMFYUI_EXTRA_ARGS})
fi

cd "$app_dir"
exec "$python_bin" main.py "${args[@]}"
