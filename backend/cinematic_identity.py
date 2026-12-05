"""Persist immutable cast profiles and supply actual pixels to image generation."""
from copy import deepcopy
import json
from pathlib import Path

from PIL import Image, ImageOps

from cinematic_media_qc import digest
from deployment_runtime import write_json

VERSION = 1


class CharacterLock:
    def __init__(self, directory, characters, art_bible, location_bible):
        self.directory = Path(directory)
        self.path = self.directory / 'character-lock.json'
        profile = dict(version=VERSION, characters=deepcopy(characters),
                       art_bible=art_bible, location_bible=location_bible)
        if self.path.exists():
            self.state = json.loads(self.path.read_text())
            if self.state.get('profile') != profile:
                raise ValueError('Character/scene lock berubah; gunakan proyek baru untuk perubahan cerita.')
            for record in self.state['masters'].values():
                self._verified_path(record)
        else:
            self.state = dict(profile=profile, masters={}, identity_lock=True,
                              method='reference_image_conditioning_with_independent_visual_review',
                              identity_verified=False, publication_allowed=False)
            self.directory.mkdir(parents=True, exist_ok=True)
            write_json(self.path, self.state)

    def _verified_path(self, record):
        name = record['image']
        if not isinstance(name, str) or Path(name).name != name:
            raise ValueError('Path master karakter tidak valid.')
        path = self.directory / name
        if not path.is_file() or digest(path) != record['sha256']:
            raise ValueError('Master karakter berubah; render dihentikan.')
        return path

    def references(self, characters, *, before_shot=None):
        result = []
        for actor in characters:
            record = self.state['masters'].get(actor)
            if record:
                path = self._verified_path(record)
                if before_shot is not None and path.stem >= before_shot:
                    continue
                if path not in result:
                    result.append(path)
        return result

    def conditioning(self, characters, shot_id):
        references = self.references(characters, before_shot=shot_id)
        if not references:
            return None
        if len(references) == 1:
            return references[0]
        # The local edit endpoint accepts one image. Supply all visible actors'
        # approved masters as a conditioning sheet, never as final film pixels.
        target = self.directory / f'{shot_id}.identity-reference.png'
        canvas = Image.new('RGB', (1024, 1024), '#b8afa0')
        for index, path in enumerate(references):
            with Image.open(path) as image:
                tile = ImageOps.contain(image.convert('RGB'), (512, 512), Image.Resampling.LANCZOS)
                x, y = (index % 2)*512, (index // 2)*512
                canvas.paste(tile, (x+(512-tile.width)//2, y+(512-tile.height)//2))
        canvas.save(target)
        return target

    def establish(self, characters, image):
        """Call only after the generated shot has passed independent visual QC."""
        image = Path(image)
        known = {c['id'] for c in self.state['profile']['characters']}
        if image.parent.resolve() != self.directory.resolve() or not set(characters) <= known:
            raise ValueError('Identitas atau gambar master tidak sesuai proyek.')
        record = dict(image=image.name, sha256=digest(image))
        for actor in characters:
            if actor not in self.state['masters']:
                self.state['masters'][actor] = record
        write_json(self.path, self.state)


def edit_request(prompt, reference, seed, aspect, negative):
    """OpenAI-compatible local sd.cpp multipart edit. No text-only fallback."""
    import hashlib
    import os
    boundary = 'clipforge-identity-' + hashlib.sha256(os.urandom(16)).hexdigest()[:24]
    prompt = ('Use the input only as character and material identity references. Render ONE full-bleed '
              'film shot of the requested action and location, never a reference sheet or collage. '
              'Retain the same face, hair, proportions, skin tone, clothing and accessories. ' + prompt)
    native = dict(prompt=prompt, seed=seed, negative_prompt=negative)
    prompt += ' <sd_cpp_extra_args>' + json.dumps(native, separators=(',', ':')) + '</sd_cpp_extra_args>'
    fields = dict(prompt=prompt, size='576x1024' if aspect == '9:16' else '1024x576',
                  n=1, response_format='b64_json', output_format='png')
    parts = []
    for key, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    with Image.open(reference) as image:
        import io
        binary = io.BytesIO()
        image = image.convert('RGB'); image.thumbnail((1024, 1024)); image.save(binary, format='PNG')
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; filename="identity.png"\r\nContent-Type: image/png\r\n\r\n'.encode())
    parts.extend([binary.getvalue(), f'\r\n--{boundary}--\r\n'.encode()])
    return b''.join(parts), 'multipart/form-data; boundary=' + boundary
