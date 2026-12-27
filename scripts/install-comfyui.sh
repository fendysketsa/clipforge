#!/usr/bin/env bash
set -euo pipefail

# Instalasi lokal ComfyUI untuk Visual Intelligence Engine:
# DreamShaper 8 (checkpoint), IP-Adapter Plus, dan ControlNet OpenPose + Depth.
# Aman dijalankan ulang: repo, venv, dan model yang sudah ada dilewati.

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(cd "$script_dir/.." && pwd)"
install_dir="${COMFYUI_INSTALL_DIR:-$project_dir/backend/data/comfyui}"
app_dir="$install_dir/app"
venv_dir="$install_dir/venv"
models_dir="$app_dir/models"

for command_name in git python3 curl; do
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "Perintah wajib belum tersedia: $command_name" >&2
    exit 1
  fi
done

available_kb="$(df -Pk "$project_dir" | awk 'NR==2 {print $4}')"
if [[ "${available_kb:-0}" -lt 12582912 ]]; then
  echo "Butuh sedikitnya 12 GB ruang kosong untuk ComfyUI dan model-modelnya." >&2
  exit 1
fi

mkdir -p "$install_dir"

if [[ ! -d "$app_dir/.git" ]]; then
  git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git "$app_dir"
fi
mkdir -p "$app_dir/custom_nodes"
if [[ ! -d "$app_dir/custom_nodes/ComfyUI_IPAdapter_plus/.git" ]]; then
  git clone --depth 1 https://github.com/cubiq/ComfyUI_IPAdapter_plus.git \
    "$app_dir/custom_nodes/ComfyUI_IPAdapter_plus"
fi
if [[ ! -d "$app_dir/custom_nodes/comfyui_controlnet_aux/.git" ]]; then
  git clone --depth 1 https://github.com/Fannovel16/comfyui_controlnet_aux.git \
    "$app_dir/custom_nodes/comfyui_controlnet_aux"
fi

if [[ ! -x "$venv_dir/bin/python" ]]; then
  python3 -m venv --system-site-packages "$venv_dir"
fi
"$venv_dir/bin/pip" install -q --upgrade pip
# Pertahankan torch/torchvision yang cocok dengan CUDA host; wheel PyPI biasa
# akan mengunduh ulang torch besar atau mengganti versi CUDA.
if ! "$venv_dir/bin/python" -c "import torchvision" >/dev/null 2>&1; then
  "$venv_dir/bin/pip" install -q --index-url https://download.pytorch.org/whl/cu130 \
    "torchvision==0.26.0+cu130"
fi
constraints="$(mktemp)"
trap 'rm -f "$constraints"' EXIT
"$venv_dir/bin/pip" list --format=freeze 2>/dev/null \
  | grep -iE '^(torch|torchvision)==' > "$constraints" || true
"$venv_dir/bin/pip" install -q -c "$constraints" -r "$app_dir/requirements.txt"
for requirements in "$app_dir/custom_nodes/ComfyUI_IPAdapter_plus/requirements.txt" \
  "$app_dir/custom_nodes/comfyui_controlnet_aux/requirements.txt"; do
  if [[ -f "$requirements" ]]; then
    "$venv_dir/bin/pip" install -q -c "$constraints" -r "$requirements"
  fi
done

if ! "$venv_dir/bin/python" -c "import hf_transfer" >/dev/null 2>&1; then
  "$venv_dir/bin/pip" install -q hf_transfer || true
fi

hf_bin="$(command -v hf || true)"
if [[ -z "$hf_bin" ]]; then
  "$venv_dir/bin/pip" install -q "huggingface_hub[cli]"
  hf_bin="$venv_dir/bin/hf"
fi

export HF_HUB_DISABLE_TELEMETRY=1
export HF_HUB_DISABLE_XET=1

mkdir -p "$models_dir/checkpoints" "$models_dir/ipadapter" "$models_dir/clip_vision" "$models_dir/controlnet"

fetch_model() {
  local repo="$1" file="$2" target="$3" label="$4"
  if [[ -s "$target" ]]; then
    echo "$label sudah ada."
    return
  fi
  echo "Mengunduh $label ..."
  local_dir="$(dirname "$target")"
  "$hf_bin" download "$repo" "$file" --local-dir "$local_dir" --max-workers 4
  if [[ "$local_dir/$file" != "$target" ]]; then
    mv "$local_dir/$file" "$target"
    find "$local_dir" -mindepth 1 -type d -empty -delete 2>/dev/null || true
  fi
}

fetch_model Lykon/DreamShaper DreamShaper_8_pruned.safetensors \
  "$models_dir/checkpoints/DreamShaper_8_pruned.safetensors" "DreamShaper 8"
fetch_model h94/IP-Adapter models/ip-adapter-plus_sd15.safetensors \
  "$models_dir/ipadapter/ip-adapter-plus_sd15.safetensors" "IP-Adapter Plus SD1.5"
if [[ ! -s "$models_dir/clip_vision/CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors" ]]; then
  echo "Mengunduh CLIP Vision ViT-H ..."
  "$hf_bin" download h94/IP-Adapter models/image_encoder/model.safetensors \
    --local-dir /tmp/clipforge-clipvision --max-workers 4
  mv /tmp/clipforge-clipvision/models/image_encoder/model.safetensors \
    "$models_dir/clip_vision/CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"
fi
fetch_model comfyanonymous/ControlNet-v1-1_fp16_safetensors control_v11p_sd15_openpose_fp16.safetensors \
  "$models_dir/controlnet/control_v11p_sd15_openpose_fp16.safetensors" "ControlNet OpenPose SD1.5"
fetch_model comfyanonymous/ControlNet-v1-1_fp16_safetensors control_v11f1p_sd15_depth_fp16.safetensors \
  "$models_dir/controlnet/control_v11f1p_sd15_depth_fp16.safetensors" "ControlNet Depth SD1.5"

# Sisa cache unduhan Hugging Face tidak dipakai saat runtime.
rm -rf "$models_dir"/checkpoints/.cache "$models_dir"/ipadapter/.cache \
  "$models_dir"/clip_vision/.cache "$models_dir"/controlnet/.cache /tmp/clipforge-clipvision

cat <<EOF
Instalasi ComfyUI lokal selesai.
App     : $app_dir
Python  : $venv_dir/bin/python
Checkpoint: $models_dir/checkpoints/DreamShaper_8_pruned.safetensors
IP-Adapter: $models_dir/ipadapter/ip-adapter-plus_sd15.safetensors
CLIP Vision: $models_dir/clip_vision/CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors
ControlNet: $models_dir/controlnet/
Ukuran  : $(du -sh "$install_dir" | awk '{print $1}')
Jalankan: $script_dir/start-comfyui.sh
EOF
