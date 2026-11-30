"""Isolated neural worker. Downloads public weights; never calls inference APIs."""
from __future__ import annotations

import argparse
import gc
import inspect
import json
import math
import os
from pathlib import Path

from free_animation import MODELS, FPS


def check() -> dict:
    try:
        import torch
        from diffusers import StableDiffusionXLControlNetImg2ImgPipeline, WanVACEPipeline
        if 'reference_images' not in inspect.signature(WanVACEPipeline.__call__).parameters:
            raise RuntimeError('Wan VACE lacks reference-image conditioning')
        cuda = torch.cuda.is_available()
        memory = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
        available = int(memory['MemAvailable'].strip().split()[0]) / 1024**2
        free_gpu, total_gpu = torch.cuda.mem_get_info() if cuda else (0, 0)
        return {'dependencies_ready': True, 'cuda_available': cuda,
                'torch_version': torch.__version__, 'available_ram_gib': round(available, 2),
                'gpu_total_gib': round(total_gpu / 1024**3, 2),
                'gpu_free_gib': round(free_gpu / 1024**3, 2),
                'resource_ready': cuda and available >= 12 and free_gpu >= 2 * 1024**3,
                'resource_policy': 'At least 12 GiB available system RAM and 2 GiB free GPU memory before loading; not a render guarantee'}
    except (ImportError, RuntimeError) as exc:
        return {'dependencies_ready': False, 'cuda_available': False, 'dependency_error': str(exc)}


def _snapshot(model: str, cache: str) -> Path:
    from huggingface_hub import snapshot_download
    # Download service only, with no implicit user credentials or remote code.
    return Path(snapshot_download(model, cache_dir=cache, token=False,
                allow_patterns=['*.json', '*.txt', '*.md', '*.model', '*.safetensors', '*/*.json',
                                '*/*.txt', '*/*.model', '*/*.safetensors']))


def _fit(image, size):
    from PIL import ImageOps
    # Keep all source context; padding is explicit instead of face-centric cropping.
    return ImageOps.pad(image.convert('RGB'), size, color=(32, 32, 32), method=3)


def execute(request: dict) -> None:
    readiness = check()
    if not readiness.get('resource_ready'):
        raise RuntimeError('Local neural resources not ready (CUDA, 12 GiB available RAM, 2 GiB free VRAM required); no paid fallback')
    import cv2
    import numpy as np
    import torch
    from PIL import Image
    from diffusers import (AutoencoderKLWan, ControlNetModel, StableDiffusionXLControlNetImg2ImgPipeline,
                           WanVACEPipeline, UniPCMultistepScheduler)
    from diffusers.utils import export_to_video

    if not torch.cuda.is_available():
        raise RuntimeError('CUDA GPU required for neural animation; no paid fallback')
    source, output = Path(request['source']), Path(request['output_dir'])
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN'] = '1'
    os.environ['HF_ENDPOINT'] = 'https://huggingface.co'
    cap = None
    try:
        with Image.open(source) as image:
            first = image.convert('RGB')
    except (OSError, ValueError):
        cap = cv2.VideoCapture(str(source))
        ok, frame = cap.read()
        if not ok:
            cap.release()
            raise ValueError('Source image/video cannot be decoded')
        first = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    size = (832, 480) if first.width > first.height * 1.1 else (480, 832) if first.height > first.width * 1.1 else (640, 640)
    first = _fit(first, size)
    control = Image.fromarray(np.repeat(cv2.Canny(np.array(first), 100, 200)[:, :, None], 3, axis=2))
    cache = request['cache_dir']
    sdxl_path, control_path = (_snapshot(MODELS[key], cache) for key in ('sdxl', 'controlnet'))
    controlnet = ControlNetModel.from_pretrained(control_path, torch_dtype=torch.float16, use_safetensors=True)
    pipe = StableDiffusionXLControlNetImg2ImgPipeline.from_pretrained(
        sdxl_path, controlnet=controlnet, torch_dtype=torch.float16, use_safetensors=True,
        add_watermarker=False)
    low_vram = readiness['gpu_total_gib'] < 8
    if low_vram:
        pipe.enable_sequential_cpu_offload()
    else:
        pipe.enable_model_cpu_offload()
    prompt = request['prompt']
    reference = pipe(prompt=prompt, image=first, control_image=control, width=size[0], height=size[1],
                     strength=.55, controlnet_conditioning_scale=.8, num_inference_steps=30,
                     generator=torch.Generator(device='cpu').manual_seed(request['seed'])).images[0]
    reference.save(output / 'reference.png')
    stages = [{'engine': 'sdxl_controlnet', 'model': MODELS['sdxl'], 'model_revision': sdxl_path.name,
               'controlnet': MODELS['controlnet'], 'controlnet_revision': control_path.name,
               'reference': 'reference.png', 'network_inference': False}]
    # Release the complete image model before loading the video model.
    del pipe, controlnet
    gc.collect(); torch.cuda.empty_cache()
    wan_path = _snapshot(MODELS['wan'], cache)
    vae = AutoencoderKLWan.from_pretrained(wan_path, subfolder='vae', torch_dtype=torch.float32, use_safetensors=True)
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    pipe = WanVACEPipeline.from_pretrained(wan_path, vae=vae, torch_dtype=dtype, use_safetensors=True)
    pipe.scheduler = UniPCMultistepScheduler.from_config(pipe.scheduler.config, flow_shift=3.)
    if low_vram:
        pipe.enable_sequential_cpu_offload()
    else:
        pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    frames = min(81, 4 * math.ceil((request['seconds'] * FPS - 1) / 4) + 1)
    conditions = {}
    if cap is not None:
        # Apply the requested style using the source's edge motion as control.
        # A finite clip is explicit in the request; never duplicate a missing source frame.
        controls = []
        try:
            for index in range(frames):
                cap.set(cv2.CAP_PROP_POS_MSEC, index * request['seconds'] * 1000 / frames)
                ok, frame = cap.read()
                if not ok:
                    raise ValueError('Source video is shorter than the requested neural timeline')
                image = _fit(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), size)
                edge = cv2.Canny(np.array(image), 100, 200)
                controls.append(Image.fromarray(np.repeat(edge[:, :, None], 3, axis=2)))
        finally:
            cap.release()
        conditions = {'video': controls, 'mask': [Image.new('RGB', size, (0, 0, 0)) for _ in controls]}
    result = pipe(prompt=prompt, reference_images=[reference], num_frames=frames,
                  height=size[1], width=size[0], num_inference_steps=30, guidance_scale=5.,
                  generator=torch.Generator(device='cpu').manual_seed(request['seed']), **conditions).frames[0]
    if len(result) != frames:
        raise RuntimeError('Wan output frame count differs from the requested timeline')
    export_to_video(result, str(output / 'wan.mp4'), fps=FPS)
    stages.append({'engine': 'wan_vace', 'model': MODELS['wan'], 'model_revision': wan_path.name,
                   'frames': frames, 'fps': FPS, 'input_control': 'source_video_edges' if conditions else 'reference_image',
                   'network_inference': False})
    (output / 'neural-stages.json').write_text(json.dumps(stages, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--request', type=Path)
    args = parser.parse_args()
    if args.check:
        print(json.dumps(check()))
    elif args.request:
        execute(json.loads(args.request.read_text()))
    else:
        parser.error('--check or --request required')
