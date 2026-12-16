#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(cd "$script_dir/.." && pwd)"
install_dir="${LOCAL_IMAGE_INSTALL_DIR:-$project_dir/backend/data/local-image}"
runtime_dir="$install_dir/runtime"
model_dir="$install_dir/models"
upscaler_dir="$install_dir/upscaler-ncnn"
server_path="$(find "$runtime_dir" -type f -name sd-server -print -quit 2>/dev/null || true)"

if [[ -z "$server_path" ]]; then
  echo "sd-server belum terpasang. Jalankan scripts/install-local-image-model.sh" >&2
  exit 1
fi

preferred_diffusion_model="$model_dir/z_image_turbo-Q4_K.gguf"
fallback_diffusion_model="$model_dir/z_image_turbo-Q3_K.gguf"
if [[ -s "$preferred_diffusion_model" ]]; then
  diffusion_model="$preferred_diffusion_model"
elif [[ -s "$fallback_diffusion_model" ]]; then
  diffusion_model="$fallback_diffusion_model"
  echo "Peringatan: memakai Z-Image Q3; instal ulang model lokal untuk kualitas Q4_K." >&2
else
  echo "Model Z-Image belum tersedia. Jalankan scripts/install-local-image-model.sh" >&2
  exit 1
fi

required_models=(
  "$diffusion_model"
  "$model_dir/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
  "$model_dir/ae.safetensors"
  "$upscaler_dir/realesrgan-ncnn-vulkan"
  "$upscaler_dir/models/realesrgan-x4plus.bin"
  "$upscaler_dir/models/realesrgan-x4plus.param"
)
for model_path in "${required_models[@]}"; do
  if [[ ! -s "$model_path" ]]; then
    echo "Model belum tersedia: $model_path" >&2
    exit 1
  fi
done

runtime_lib_dir="$(dirname "$server_path")"
export LD_LIBRARY_PATH="$runtime_lib_dir:${LD_LIBRARY_PATH:-}"
if [[ -f /usr/share/vulkan/icd.d/nvidia_icd.json ]]; then
  export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json
fi

listen_port="${LOCAL_IMAGE_PORT:-7860}"
upstream_port="${LOCAL_IMAGE_UPSTREAM_PORT:-7861}"
server_port="${LOCAL_IMAGE_SERVER_PORT:-7862}"

# sd-server starts only when a request reaches the supervisor, then stops
# itself after an idle period so the laptop keeps the RAM free. The supervisor
# keeps the 7861 contract that both the HTTP gateway and direct SD-API clients
# already use.
python3 "$script_dir/local-image-supervisor.py" \
  --listen-port "$upstream_port" \
  --server-port "$server_port" \
  --idle-timeout "${LOCAL_IMAGE_IDLE_TIMEOUT_SECONDS:-900}" \
  --start-timeout "${LOCAL_IMAGE_START_TIMEOUT_SECONDS:-600}" \
  -- "$server_path" \
    --listen-port "$server_port" \
    --diffusion-model "$diffusion_model" \
    --llm "$model_dir/Qwen3-4B-Instruct-2507-Q4_K_M.gguf" \
    --vae "$model_dir/ae.safetensors" \
    --cfg-scale 1.0 \
    --steps 8 \
    --diffusion-fa \
    --offload-to-cpu \
    --max-vram "${LOCAL_IMAGE_MAX_VRAM_GIB:--1}" \
    --threads "${LOCAL_IMAGE_THREADS:-4}" \
    --stream-layers \
    --mmap \
    --vae-tiling \
    --verbose &
supervisor_pid=$!
gateway_pid=""

cleanup() {
  if [[ -n "$gateway_pid" ]]; then
    kill "$gateway_pid" 2>/dev/null || true
    wait "$gateway_pid" 2>/dev/null || true
  fi
  kill "$supervisor_pid" 2>/dev/null || true
  wait "$supervisor_pid" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

gateway_args=(
  --listen-port "$listen_port"
  --upstream-port "$upstream_port"
)
if [[ "${LOCAL_IMAGE_UPSCALER_ENABLED:-true}" == "true" ]]; then
  gateway_args+=(
    --upscaler-binary "$upscaler_dir/realesrgan-ncnn-vulkan"
    --upscaler-model-dir "$upscaler_dir/models"
    --upscaler-scale "${LOCAL_IMAGE_UPSCALER_SCALE:-4}"
    --upscaler-tile-size "${LOCAL_IMAGE_UPSCALER_TILE_SIZE:-128}"
    --upscaler-gpu-id "${LOCAL_IMAGE_UPSCALER_GPU_ID:-0}"
    --upscaler-model "${LOCAL_IMAGE_UPSCALER_MODEL:-realesrgan-x4plus}"
  )
fi

python3 "$script_dir/local-image-gateway.py" "${gateway_args[@]}" &
gateway_pid=$!

# The gateway used to stay alive after sd-server crashed, returning HTTP 502
# forever while systemd still considered the unit healthy. Exit as soon as
# either the gateway or the on-demand supervisor stops, so Restart=on-failure
# can reload the whole stack cleanly.
set +e
wait -n "$supervisor_pid" "$gateway_pid"
child_status=$?
set -e
if ! kill -0 "$supervisor_pid" 2>/dev/null; then
  echo "Supervisor model Z-Image berhenti (status $child_status); meminta restart." >&2
else
  echo "Gateway gambar lokal berhenti (status $child_status); meminta restart." >&2
fi
if [[ "$child_status" -eq 0 ]]; then
  child_status=1
fi
exit "$child_status"
