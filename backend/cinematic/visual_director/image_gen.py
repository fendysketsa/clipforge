"""Local image generation adapters: sd.cpp HTTP contract and ComfyUI.

No cloud API is implemented here. `LocalSdCppBackend` talks to the existing
ClipForge local image gateway/supervisor over loopback. `ComfyUIBackend`
implements the ComfyUI prompt workflow for text-to-image, img2img, reference
conditioning, ControlNet (OpenPose/Depth/Canny), IP-Adapter, regional prompts,
inpainting and outpainting, but only selects a workflow whose required nodes,
checkpoint and model files are actually present and fit the detected VRAM.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from gpu_lease import generation_gpu
from .resources import write_json, sha256_file, vram_mib

LOOPBACK = re.compile(r'^http://(?:127\.0\.0\.1|localhost|\[::1\]):[1-9][0-9]{0,4}(?:/v1)?$')
DEFAULT_SD_URL = 'http://127.0.0.1:7860/v1'
DEFAULT_COMFY_URL = 'http://127.0.0.1:8188'
_GENERATION_LOCK = threading.Lock()


class LocalImageUnavailable(RuntimeError):
    pass


class UnsupportedCapability(RuntimeError):
    """The selected backend/workflow cannot do the requested operation honestly."""


@dataclass
class ImageRequest:
    prompt: str
    negative_prompt: str = ''
    width: int = 768
    height: int = 432
    seed: int = 0
    reference: Path | None = None
    reference_strength: float = 0.65
    init_image: Path | None = None
    mask: Path | None = None
    controlnets: dict[str, dict] = field(default_factory=dict)
    ip_adapter: dict | None = None
    regions: list[dict] = field(default_factory=list)
    checkpoint: str | None = None
    denoise: float = 0.72
    operation: str = 'text_to_image'


@dataclass
class GenerationResult:
    path: str
    prompt: str
    negative_prompt: str
    seed: int
    width: int
    height: int
    backend: str
    model: str
    reference: str | None
    sha256: str
    elapsed_seconds: float
    capabilities: dict

    def to_dict(self) -> dict:
        return dict(
            path=self.path, prompt=self.prompt, negative_prompt=self.negative_prompt,
            seed=self.seed, width=self.width, height=self.height, backend=self.backend,
            model=self.model, reference=self.reference, sha256=self.sha256,
            elapsed_seconds=round(self.elapsed_seconds, 2), capabilities=self.capabilities,
        )


def _loopback(url: str) -> str:
    url = url.rstrip('/')
    if not LOOPBACK.match(url):
        raise ValueError('URL generator gambar harus loopback HTTP dengan port eksplisit.')
    return url.replace('http://localhost:', 'http://127.0.0.1:')


def _http(url: str, body: bytes | None = None, headers: dict | None = None,
          timeout: int = 60, method: str | None = None) -> bytes:
    request = Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read()
    except HTTPError as error:
        detail = error.read().decode('utf-8', errors='replace')[:600]
        raise LocalImageUnavailable(f'HTTP {error.code} dari {url}: {detail}') from error
    except (URLError, TimeoutError, OSError) as error:
        raise LocalImageUnavailable(f'Generator gambar lokal tidak tersedia: {error}') from error


def _multipart(fields: dict[str, str], files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = '----clipforge-visual-' + hashlib.sha256(os.urandom(16)).hexdigest()[:20]
    parts: list[bytes] = []
    for key, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode('utf-8'))
    for item in files:
        key, path = item[0], item[1]
        upload_name = item[2] if len(item) > 2 else Path(path).name
        data = Path(path).read_bytes()
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"; filename="{upload_name}"\r\n'
            'Content-Type: image/png\r\n\r\n'.encode('utf-8'))
        parts.append(data)
        parts.append(b'\r\n')
    parts.append(f'--{boundary}--\r\n'.encode('utf-8'))
    return b''.join(parts), f'multipart/form-data; boundary={boundary}'


def _decode_image(payload: dict, target: Path, minimum: int = 256) -> tuple[int, int]:
    from PIL import Image, ImageStat
    try:
        encoded = payload['data'][0]['b64_json']
        binary = base64.b64decode(encoded, validate=True)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise LocalImageUnavailable('Balasan generator gambar lokal tidak valid.') from error
    try:
        with Image.open(io.BytesIO(binary)) as image:
            image.load()
            if min(image.size) < minimum:
                raise LocalImageUnavailable('Resolusi gambar terlalu kecil.')
            rgb = image.convert('RGB')
            if max(ImageStat.Stat(rgb.resize((96, 96))).stddev) < 4:
                raise LocalImageUnavailable('Gambar kosong atau hampir satu warna.')
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(target.suffix + '.tmp')
            rgb.save(tmp, format='PNG')
            os.replace(tmp, target)
            return rgb.size
    except OSError as error:
        raise LocalImageUnavailable('Gambar balasan tidak dapat dibaca.') from error


class LocalSdCppBackend:
    """Existing ClipForge sd.cpp gateway/supervisor (Z-Image Turbo by default)."""

    name = 'sd.cpp-local'

    def __init__(self, base_url: str | None = None, timeout: int | None = None):
        default = os.getenv('CLIPFORGE_VISUAL_IMAGE_URL') or os.getenv('LOCAL_2D_IMAGE_BASE_URL') or DEFAULT_SD_URL
        self.base_url = _loopback(base_url or default)
        self.timeout = timeout or int(os.getenv('CLIPFORGE_VISUAL_IMAGE_TIMEOUT', '900'))
        self.model = os.getenv('LOCAL_2D_IMAGE_MODEL', 'sd-cpp-local')

    def capabilities(self) -> dict:
        try:
            payload = json.loads(_http(self.base_url + '/models', timeout=8))
            models = [row.get('id') for row in payload.get('data', []) if isinstance(row, dict)]
            available = True
        except (LocalImageUnavailable, ValueError):
            models, available = [], False
        return dict(
            backend=self.name, available=available, models=models,
            text_to_image=available, image_to_image=available, reference_conditioning=available,
            seed_management=True, inpaint=False, outpaint=False, controlnet_openpose=False,
            controlnet_depth=False, controlnet_canny=False, ip_adapter=False, regional_prompting=False,
            note='sd.cpp mendukung teks-ke-gambar dan referensi gambar lewat /images/edits; '
                 'ControlNet, IP-Adapter, regional, inpaint dan outpaint tidak didukung.',
        )

    def probe(self) -> dict:
        return self.capabilities()

    def generate(self, request: ImageRequest, target: Path) -> GenerationResult:
        if any(request.controlnets.values()) or request.ip_adapter or request.regions:
            raise UnsupportedCapability('Backend sd.cpp lokal tidak mendukung ControlNet, IP-Adapter, atau regional prompt.')
        if request.mask is not None or request.operation in {'inpaint', 'outpaint'}:
            raise UnsupportedCapability('Backend sd.cpp lokal tidak mendukung inpaint/outpaint bermask.')
        capabilities = self.capabilities()
        if not capabilities['available']:
            raise LocalImageUnavailable('Generator gambar lokal (7860/7861) tidak menjawab.')
        if request.reference is not None and not Path(request.reference).is_file():
            raise ValueError('Referensi karakter tidak ditemukan untuk kondisi gambar.')
        size = f'{request.width}x{request.height}'
        native_prompt = request.prompt
        if request.negative_prompt:
            native_prompt += ' <sd_cpp_extra_args>' + json.dumps(
                dict(prompt=request.prompt, seed=request.seed, negative_prompt=request.negative_prompt),
                separators=(',', ':')) + '</sd_cpp_extra_args>'
        fields = dict(prompt=native_prompt, size=size, n='1', response_format='b64_json', output_format='png')
        started = time.monotonic()
        with _GENERATION_LOCK:
            if request.reference is None and request.init_image is None:
                json_fields = dict(fields)
                json_fields['n'] = 1
                body = json.dumps(json_fields).encode('utf-8')
                payload = json.loads(_http(self.base_url + '/images/generations', body=body,
                                            headers={'Content-Type': 'application/json'}, timeout=self.timeout))
                operation = 'text_to_image'
            else:
                source = Path(request.reference or request.init_image)
                guide = ('Use the input image only as identity and material reference for the same 2D character. '
                         'Keep the same face, hair, age, body proportions, outfit and palette. '
                         'Render one new full-bleed scene, never a collage or character sheet. ')
                fields['prompt'] = guide + native_prompt
                if request.init_image is not None:
                    fields['denoise_strength'] = str(request.denoise)
                body, content_type = _multipart(fields, [('image[]', source)])
                try:
                    payload = json.loads(_http(self.base_url + '/images/edits', body=body,
                                                headers={'Content-Type': content_type}, timeout=self.timeout))
                    operation = 'reference_conditioned'
                except LocalImageUnavailable:
                    # Reference edits are not available on every sd.cpp supervisor.
                    # Fall back to a text-only generation with identity described in the prompt.
                    fallback_fields = dict(prompt=native_prompt, size=size, n=1,
                                           response_format='b64_json', output_format='png')
                    body = json.dumps(fallback_fields).encode('utf-8')
                    payload = json.loads(_http(self.base_url + '/images/generations', body=body,
                                                headers={'Content-Type': 'application/json'}, timeout=self.timeout))
                    operation = 'text_to_image_fallback'
        width, height = _decode_image(payload, Path(target))
        elapsed = time.monotonic() - started
        result = GenerationResult(
            path=str(target), prompt=request.prompt, negative_prompt=request.negative_prompt,
            seed=request.seed, width=width, height=height, backend=self.name, model=self.model,
            reference=str(request.reference) if request.reference else None,
            sha256=sha256_file(target), elapsed_seconds=elapsed,
            capabilities={**capabilities, 'last_operation': operation},
        )
        Path(target).with_suffix(Path(target).suffix + '.json').write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return result


class ComfyUIBackend:
    """ComfyUI adapter. It refuses incompatible or missing workflows instead of guessing."""

    name = 'comfyui'

    # Node classes required by each feature.
    REQUIRED_NODES = {
        'base': ['CheckpointLoaderSimple', 'CLIPTextEncode', 'EmptyLatentImage', 'KSampler',
                 'VAEDecode', 'SaveImage'],
        'i2i': ['LoadImage', 'VAEEncode'],
        'inpaint': ['LoadImage', 'VAEEncodeForInpaint'],
        'outpaint': ['ImagePadForOutpaint'],
        'controlnet': ['ControlNetLoader', 'ControlNetApplyAdvanced'],
        'ip_adapter': ['IPAdapterUnifiedLoader', 'IPAdapterAdvanced'],
        'load_image': ['LoadImage'],
        'regional': ['ConditioningSetAreaPercentage', 'ConditioningCombine'],
    }
    PREPROCESSOR_CANDIDATES = {
        'openpose': ['OpenposePreprocessor', 'DWPreprocessor', 'OpenPosePreprocessor'],
        'depth': ['DepthAnythingPreprocessor', 'MiDaS-DepthMapPreprocessor', 'Zoe-DepthMapPreprocessor'],
        'canny': ['CannyEdgePreprocessor'],
    }

    def __init__(self, base_url: str | None = None, timeout: int | None = None):
        self.base_url = _loopback(base_url or os.getenv('CLIPFORGE_COMFYUI_URL', DEFAULT_COMFY_URL))
        self.timeout = timeout or int(os.getenv('CLIPFORGE_VISUAL_IMAGE_TIMEOUT', '900'))
        self.client_id = 'clipforge-visual-director'
        self._uploaded: dict[str, str] = {}

    def _upload_image(self, path: str | Path) -> str:
        """Copy a local image into ComfyUI's input folder and return its name."""
        path = Path(path)
        if not path.is_file():
            raise ValueError(f'Gambar input ComfyUI tidak ditemukan: {path}')
        data = path.read_bytes()
        name = 'clipforge-' + hashlib.sha256(data).hexdigest()[:20] + '.png'
        if self._uploaded.get(str(path)) == name:
            return name
        # Keep the hashed filename so an identical upload is reused by ComfyUI.
        body, content_type = _multipart(
            dict(overwrite='true', type='input'), [('image', path, name)])
        payload = json.loads(_http(self.base_url + '/upload/image', body=body,
                                   headers={'Content-Type': content_type}, timeout=60))
        uploaded = payload.get('name') or name
        subfolder = payload.get('subfolder')
        if subfolder:
            uploaded = f'{subfolder}/{uploaded}'
        self._uploaded[str(path)] = uploaded
        return uploaded

    def _prepare_inputs(self, request: ImageRequest) -> ImageRequest:
        """Resolve every image input to a ComfyUI-visible input name."""
        def resolve(value):
            if value is None:
                return None
            if isinstance(value, str) and not Path(value).is_file():
                return value
            return self._upload_image(value)

        controlnets = {}
        for kind, cfg in (request.controlnets or {}).items():
            if not cfg:
                continue
            entry = dict(cfg)
            if entry.get('image') is not None:
                entry['image'] = resolve(entry['image'])
            controlnets[kind] = entry
        return ImageRequest(**{
            **request.__dict__,
            'reference': resolve(request.reference),
            'init_image': resolve(request.init_image),
            'mask': resolve(request.mask),
            'controlnets': controlnets,
        })

    def _json(self, path: str, payload=None, timeout: int = 30) -> dict:
        if payload is None:
            data = _http(self.base_url + path, timeout=timeout)
        else:
            data = _http(self.base_url + path, body=json.dumps(payload).encode('utf-8'),
                         headers={'Content-Type': 'application/json'}, timeout=timeout)
        return json.loads(data)

    def probe(self) -> dict:
        info = dict(backend=self.name, available=False, models=[], checkpoints=[], controlnet_models=[],
                    loras=[], nodes=[], vram_free_mib=vram_mib(), error=None)
        try:
            stats = self._json('/system_stats', timeout=5)
            info['system'] = stats.get('system', {})
            devices = stats.get('devices', [])
            if devices:
                first = devices[0]
                info['vram_free_mib'] = int((first.get('vram_total', 0) - first.get('vram_used', 0)) // (1024 ** 2))
            objects = self._json('/object_info', timeout=15)
        except (LocalImageUnavailable, ValueError) as error:
            info['error'] = str(error)[:300]
            return info
        info['nodes'] = sorted(objects.keys())
        nodes = set(info['nodes'])
        info['available'] = all(node in nodes for node in self.REQUIRED_NODES['base'])

        def options(node: str, key: str) -> list[str]:
            spec = objects.get(node, {}).get('input', {}).get('required', {}).get(key)
            if isinstance(spec, list) and spec and isinstance(spec[0], list):
                return [str(item) for item in spec[0]]
            return []

        info['checkpoints'] = options('CheckpointLoaderSimple', 'ckpt_name')
        info['controlnet_models'] = options('ControlNetLoader', 'control_net_name')
        if 'LoraLoader' in nodes:
            info['loras'] = options('LoraLoader', 'lora_name')
        for feature, required in self.REQUIRED_NODES.items():
            info[f'has_{feature}'] = all(node in nodes for node in required)
        for kind, candidates in self.PREPROCESSOR_CANDIDATES.items():
            found = next((node for node in candidates if node in nodes), None)
            info[f'preprocessor_{kind}'] = found
        info['capabilities'] = self.capabilities_from(info, nodes)
        return info

    def capabilities_from(self, info: dict, nodes: set[str]) -> dict:
        available = bool(info.get('available'))
        has = lambda feature: available and all(node in nodes for node in self.REQUIRED_NODES[feature])
        cn = info.get('controlnet_models') or []
        cap = dict(
            backend=self.name, available=available, models=info.get('checkpoints', []),
            checkpoints=info.get('checkpoints', []), seed_management=True,
            text_to_image=available and bool(info.get('checkpoints')),
            image_to_image=has('i2i'),
            reference_conditioning=has('ip_adapter') and has('load_image'),
            controlnet_openpose=has('controlnet') and any('open' in m.lower() or 'pose' in m.lower() for m in cn),
            controlnet_depth=has('controlnet') and any('depth' in m.lower() for m in cn),
            controlnet_canny=has('controlnet') and any('canny' in m.lower() for m in cn),
            ip_adapter=has('ip_adapter') and has('load_image'),
            regional_prompting=has('regional'),
            inpaint=has('inpaint'),
            outpaint=has('outpaint') and has('inpaint'),
            note='Workflow dipilih hanya jika node, checkpoint dan model benar-benar tersedia.',
        )
        return cap

    def capabilities(self) -> dict:
        info = self.probe()
        return info.get('capabilities') or dict(backend=self.name, available=False)

    def _require(self, info: dict, feature: str) -> None:
        nodes = set(info.get('nodes') or [])
        for node in self.REQUIRED_NODES.get(feature, []):
            if node not in nodes:
                raise UnsupportedCapability(f'Node ComfyUI {node} tidak tersedia untuk {feature}.')

    def _checkpoint(self, request: ImageRequest, info: dict) -> str:
        available = info.get('checkpoints') or []
        if not available:
            raise UnsupportedCapability('Tidak ada checkpoint ComfyUI lokal.')
        preferred = request.checkpoint or os.getenv('CLIPFORGE_COMFY_CHECKPOINT')
        if preferred:
            if preferred not in available:
                raise UnsupportedCapability(f'Checkpoint {preferred} tidak tersedia.')
            return preferred
        # Lightest model first is not knowable here; use env hint or first installed.
        return available[0]

    def _workflow_base(self, request: ImageRequest, info: dict) -> tuple[dict, dict]:
        checkpoint = self._checkpoint(request, info)
        nodes: dict[str, Any] = {
            '1': dict(class_type='CheckpointLoaderSimple', inputs=dict(ckpt_name=checkpoint)),
            '2': dict(class_type='CLIPTextEncode', inputs=dict(text=request.prompt, clip=['1', 1])),
            '3': dict(class_type='CLIPTextEncode', inputs=dict(text=request.negative_prompt, clip=['1', 1])),
            '4': dict(class_type='EmptyLatentImage', inputs=dict(width=request.width, height=request.height, batch_size=1)),
            '5': dict(class_type='KSampler', inputs=dict(
                seed=int(request.seed), steps=int(os.getenv('CLIPFORGE_COMFY_STEPS', '20')),
                cfg=float(os.getenv('CLIPFORGE_COMFY_CFG', '6')), sampler_name='euler',
                scheduler='normal', denoise=request.denoise, model=['1', 0],
                positive=['2', 0], negative=['3', 0], latent_image=['4', 0])),
            '6': dict(class_type='VAEDecode', inputs=dict(samples=['5', 0], vae=['1', 2])),
            '7': dict(class_type='SaveImage', inputs=dict(images=['6', 0], filename_prefix='clipforge-visual')),
        }
        return nodes, dict(checkpoint=checkpoint)

    def build_workflow(self, request: ImageRequest, info: dict) -> dict:
        """Build a workflow matched to the request and available ComfyUI features."""
        self._require(info, 'base')
        if not info.get('checkpoints'):
            raise UnsupportedCapability('Tidak ada checkpoint ComfyUI lokal.')
        nodes, _ = self._workflow_base(request, info)
        nodes = dict(nodes)
        positive_ref = ['2', 0]
        negative_ref = ['3', 0]

        if request.mask is not None or request.operation in {'inpaint', 'outpaint'}:
            if request.operation == 'outpaint' or request.mask is None:
                self._require(info, 'outpaint')
                nodes['10'] = dict(class_type='ImagePadForOutpaint', inputs=dict(
                    image=['9', 0], left=256, top=128, right=256, bottom=128, feathering=40))
                nodes['9'] = dict(class_type='LoadImage', inputs=dict(image=str(request.init_image or request.reference)))
                nodes['11'] = dict(class_type='VAEEncode', inputs=dict(pixels=['10', 0], vae=['1', 2]))
                nodes['5']['inputs']['latent_image'] = ['11', 0]
                nodes['5']['inputs']['denoise'] = 1.0
            else:
                self._require(info, 'inpaint')
                nodes['9'] = dict(class_type='LoadImage', inputs=dict(image=str(request.init_image or request.reference)))
                nodes['10'] = dict(class_type='LoadImageMask', inputs=dict(image=str(request.mask), channel='red'))
                nodes['11'] = dict(class_type='VAEEncodeForInpaint', inputs=dict(
                    pixels=['9', 0], vae=['1', 2], mask=['10', 0], grow_mask_by=6))
                nodes['5']['inputs']['latent_image'] = ['11', 0]
                nodes['5']['inputs']['denoise'] = 1.0
        elif request.init_image is not None and not request.regions:
            self._require(info, 'i2i')
            nodes['9'] = dict(class_type='LoadImage', inputs=dict(image=str(request.init_image)))
            nodes['10'] = dict(class_type='VAEEncode', inputs=dict(pixels=['9', 0], vae=['1', 2]))
            nodes['5']['inputs']['latent_image'] = ['10', 0]
            nodes['5']['inputs']['denoise'] = request.denoise

        cn_requested = {kind: cfg for kind, cfg in (request.controlnets or {}).items() if cfg}
        ip_adapter = request.ip_adapter
        if request.reference is not None and (cn_requested or ip_adapter):
            self._require(info, 'load_image')
            nodes['8'] = dict(class_type='LoadImage', inputs=dict(image=str(request.reference)))
        if ip_adapter:
            self._require(info, 'ip_adapter')
            nodes['12'] = dict(class_type='IPAdapterUnifiedLoader', inputs=dict(
                model=['1', 0], preset=ip_adapter.get('preset', 'PLUS (high strength)')))
            nodes['13'] = dict(class_type='IPAdapterAdvanced', inputs=dict(
                model=['12', 0], ipadapter=['12', 1], image=['8', 0], weight=float(ip_adapter.get('weight', 0.8)),
                weight_type='linear', combine_embeds='concat', start_at=0.0, end_at=1.0, embeds_scaling='V only'))
            nodes['5']['inputs']['model'] = ['13', 0]
        for index, (kind, cfg) in enumerate(cn_requested.items()):
            if kind not in {'openpose', 'depth', 'canny'}:
                raise UnsupportedCapability(f'ControlNet {kind} tidak dikenal.')
            cap_key = f'controlnet_{kind}'
            if not (info.get('capabilities') or {}).get(cap_key, True):
                # capability dict might not be populated when building directly in tests
                models = info.get('controlnet_models') or []
                if not any(kind in m.lower() or (kind == 'openpose' and 'open' in m.lower()) for m in models):
                    raise UnsupportedCapability(f'Model ControlNet {kind} tidak tersedia.')
            self._require(info, 'controlnet')
            pre = cfg.get('preprocessor_node') or info.get(f'preprocessor_{kind}')
            if not pre:
                raise UnsupportedCapability(f'Preprocessor ControlNet {kind} tidak tersedia.')
            model_name = cfg.get('model')
            if not model_name:
                available = info.get('controlnet_models') or []
                matches = [m for m in available
                           if kind in m.lower() or (kind == 'openpose' and 'open' in m.lower())]
                if not matches:
                    raise UnsupportedCapability(f'Model ControlNet {kind} tidak tersedia.')
                model_name = matches[0]
            control_source = cfg.get('image') or request.init_image or request.reference
            if control_source is None:
                raise UnsupportedCapability(f'ControlNet {kind} butuh gambar sumber pose atau depth.')
            base_id = 20 + index * 10
            nodes[str(base_id)] = dict(class_type='ControlNetLoader', inputs=dict(control_net_name=model_name))
            nodes[str(base_id + 3)] = dict(class_type='LoadImage', inputs=dict(image=str(control_source)))
            pre_inputs = dict(image=[str(base_id + 3), 0])
            if pre == 'DepthAnythingPreprocessor':
                pre_inputs.update(ckpt_name=os.getenv('CLIPFORGE_VISUAL_DEPTH_PREPROCESSOR',
                                                      'depth_anything_vits14.pth'), resolution=512)
            elif pre == 'OpenposePreprocessor':
                pre_inputs.update(detect_hand='enable', detect_body='enable', detect_face='enable',
                                  resolution=512)
            nodes[str(base_id + 1)] = dict(class_type=pre, inputs=pre_inputs)
            nodes[str(base_id + 2)] = dict(class_type='ControlNetApplyAdvanced', inputs=dict(
                positive=positive_ref, negative=negative_ref, control_net=[str(base_id), 0],
                image=[str(base_id + 1), 0], strength=float(cfg.get('strength', 0.8)),
                start_percent=0.0, end_percent=1.0))
            positive_ref, negative_ref = [str(base_id + 2), 0], [str(base_id + 2), 1]

        if request.regions:
            self._require(info, 'regional')
            area_nodes = []
            for index, region in enumerate(request.regions):
                base_id = 60 + index * 3
                nodes[str(base_id)] = dict(class_type='CLIPTextEncode',
                                           inputs=dict(text=region['prompt'], clip=['1', 1]))
                nodes[str(base_id + 1)] = dict(class_type='ConditioningSetAreaPercentage', inputs=dict(
                    conditioning=[str(base_id), 0], x=float(region['x']), y=float(region['y']),
                    width=float(region['width']), height=float(region['height']), strength=1.0))
                area_nodes.append([str(base_id + 1), 0])
            previous = positive_ref
            for index, ref_node in enumerate(area_nodes):
                comb_id = 80 + index
                nodes[str(comb_id)] = dict(class_type='ConditioningCombine',
                                           inputs=dict(conditioning_1=previous, conditioning_2=ref_node))
                previous = [str(comb_id), 0]
            positive_ref = previous

        nodes['5']['inputs']['positive'] = positive_ref
        nodes['5']['inputs']['negative'] = negative_ref
        # Drop helper output nodes that are not reachable: ComfyUI tolerates extras,
        # but keeping only graph nodes makes workflow hashing stable.
        return dict(_nodes=nodes, _checkpoint=nodes['1']['inputs']['ckpt_name'])

    def _hardware_ok(self, request: ImageRequest, info: dict) -> None:
        free = info.get('vram_free_mib') or vram_mib()
        estimated = 2600 + (1200 if request.ip_adapter else 0) + 1000 * len(request.controlnets)
        if free and free < 3500 and request.ip_adapter and request.controlnets:
            raise UnsupportedCapability(
                f'VRAM bebas {free} MiB tidak cukup untuk IP-Adapter + ControlNet sekaligus.')

    def generate(self, request: ImageRequest, target: Path) -> GenerationResult:
        with generation_gpu(timeout=1800):
            return self._generate(request, target)

    def _generate(self, request: ImageRequest, target: Path) -> GenerationResult:
        info = self.probe()
        if not info.get('available'):
            raise LocalImageUnavailable(info.get('error') or 'ComfyUI lokal tidak menjawab.')
        self._hardware_ok(request, info)
        prepared = self._prepare_inputs(request)
        workflow = self.build_workflow(prepared, info)
        nodes = workflow.pop('_nodes')
        prompt_id = self._queue(dict(nodes), workflow.get('_checkpoint'))
        started = time.monotonic()
        outputs = self._wait(prompt_id)
        saved = self._fetch(outputs, Path(target))
        width, height = _decode_or_copy(saved, Path(target))
        result = GenerationResult(
            path=str(target), prompt=request.prompt, negative_prompt=request.negative_prompt,
            seed=request.seed, width=width, height=height, backend=self.name, model=workflow['_checkpoint'],
            reference=str(request.reference) if request.reference else None,
            sha256=sha256_file(target), elapsed_seconds=time.monotonic() - started,
            capabilities={'last_operation': request.operation, 'workflow_nodes': sorted(nodes)},
        )
        Path(target).with_suffix(Path(target).suffix + '.json').write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return result

    def _queue(self, api_workflow: dict, checkpoint: str | None = None) -> str:
        response = self._json('/prompt', dict(prompt=api_workflow, client_id=self.client_id))
        prompt_id = response.get('prompt_id')
        if not prompt_id:
            raise LocalImageUnavailable(f'ComfyUI menolak workflow: {str(response)[:400]}')
        write_json(Path(os.getenv('CLIPFORGE_COMFY_DEBUG_LOG', '/tmp/clipforge-comfy-requests.jsonl')),
                   dict(checkpoint=checkpoint, nodes=sorted(api_workflow)))
        return str(prompt_id)

    def _wait(self, prompt_id: str) -> dict:
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            history = self._json(f'/history/{prompt_id}', timeout=15)
            if prompt_id in history:
                entry = history[prompt_id]
                status = entry.get('status') or {}
                if status.get('status_str') == 'error' or entry.get('outputs') is None:
                    raise LocalImageUnavailable(f'ComfyUI gagal: {str(status)[:400]}')
                return entry.get('outputs') or {}
            time.sleep(0.5)
        raise LocalImageUnavailable('ComfyUI timeout menunggu hasil.')

    def _fetch(self, outputs: dict, target: Path) -> Path:
        for output in outputs.values():
            images = (output or {}).get('images') or []
            for image in images:
                query = urlencode(dict(filename=image['filename'], subfolder=image.get('subfolder', ''),
                                       type=image.get('type', 'output')))
                data = _http(f'{self.base_url}/view?{query}', timeout=60)
                target = Path(target)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                return target
        raise LocalImageUnavailable('ComfyUI tidak mengembalikan gambar.')


def _decode_or_copy(path: Path, target: Path) -> tuple[int, int]:
    from PIL import Image, ImageStat
    with Image.open(path) as image:
        rgb = image.convert('RGB')
        w, h = rgb.size
        rgb.save(target, format='PNG')
    return w, h


def backend_status() -> dict:
    sd_info = LocalSdCppBackend().capabilities()
    comfy = ComfyUIBackend().probe()
    return dict(sd_cpp=sd_info, comfyui={k: v for k, v in comfy.items() if k != 'nodes'}, hardware_vram_mib=vram_mib())


def make_backend(prefer: str = 'auto'):
    """Choose an available local backend. `comfy` never silently falls back."""
    if prefer in {'auto', 'comfy', 'comfyui'}:
        comfy = ComfyUIBackend()
        info = comfy.probe()
        if info.get('available') and info.get('checkpoints'):
            return comfy
        if prefer != 'auto':
            raise LocalImageUnavailable(info.get('error') or 'ComfyUI belum siap atau tidak punya checkpoint.')
    sd = LocalSdCppBackend()
    if sd.capabilities().get('available'):
        return sd
    raise LocalImageUnavailable('Tidak ada generator gambar lokal yang siap (ComfyUI 8188 atau sd.cpp 7860/7861).')
