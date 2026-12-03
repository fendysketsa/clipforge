"""Lossless GGUF metadata adaptation for sd.cpp's four-dimensional loader.

Uses the same convolution flattening as upstream safetensors_io.cpp. Only the
two F32 Wan patch-embedding shapes may change; tensor payloads stay identical.
Original downloaded weights are immutable and remain checksum-verifiable.
"""
import hashlib
import io
import json
from pathlib import Path
import shutil
import struct


def adapt_wan(source: Path, target: Path, source_sha256: str) -> Path:
    source, target = Path(source), Path(target)
    if source.resolve() == target.resolve():
        raise ValueError('Original model must remain immutable.')
    with source.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != source_sha256:
            raise ValueError('Original model checksum mismatch.')
    receipt = target.with_suffix('.json')
    try:
        saved = json.loads(receipt.read_text())
        if saved['source_sha256'] == source_sha256 and saved['version'] == 1:
            with target.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() == saved['sha256']:
                    return target
    except (OSError, ValueError, KeyError, TypeError):
        pass
    with source.open('rb') as stream:
        def read(count):
            result = stream.read(count)
            if len(result) != count:
                raise ValueError('Truncated GGUF header.')
            return result

        def number(fmt):
            return struct.unpack('<' + fmt, read(struct.calcsize(fmt)))[0]

        def string():
            length = number('Q')
            if length > 1024 * 1024:
                raise ValueError('Oversized GGUF string.')
            return read(length)

        def value(kind, depth=0):
            if depth > 2:
                raise ValueError('Nested GGUF metadata.')
            if kind == 8:
                return string()
            if kind == 9:
                subtype, count = number('I'), number('Q')
                if count > 1000000:
                    raise ValueError('Oversized GGUF array.')
                for _ in range(count):
                    value(subtype, depth + 1)
                return None
            formats = {0:'B', 1:'b', 2:'H', 3:'h', 4:'I', 5:'i', 6:'f', 7:'?', 10:'Q', 11:'q', 12:'d'}
            if kind not in formats:
                raise ValueError('Unknown GGUF metadata type.')
            return number(formats[kind])

        if read(4) != b'GGUF' or number('I') != 3:
            raise ValueError('Expected GGUF v3.')
        tensors, metadata = number('Q'), number('Q')
        if not 1 <= tensors <= 10000 or metadata > 10000:
            raise ValueError('Oversized GGUF header.')
        alignment = 32
        for _ in range(metadata):
            name = string()
            item = value(number('I'))
            if name == b'general.alignment':
                alignment = item
        if type(alignment) is not int or alignment not in (16, 32, 64, 128, 256):
            raise ValueError('Unsupported GGUF alignment.')
        end = stream.tell()
        stream.seek(0)
        header = io.BytesIO(read(end))
        header.seek(0, 2)
        changes = []
        for _ in range(tensors):
            start = stream.tell()
            name, dimensions = string(), number('I')
            if not 1 <= dimensions <= 5:
                raise ValueError('Invalid GGUF tensor dimensions.')
            shape = [number('Q') for _ in range(dimensions)]
            dtype, offset = number('I'), number('Q')
            end = stream.tell()
            if dimensions == 5:
                if name not in (b'patch_embedding.weight', b'vace_patch_embedding.weight') or dtype != 0 or shape[:3] != [2, 2, 1]:
                    raise ValueError('Unsupported five-dimensional tensor.')
                flat = shape[:3] + [shape[3] * shape[4]]
                header.write(struct.pack('<Q', len(name)) + name + struct.pack('<I4QIQ', 4, *flat, dtype, offset))
                changes.append(dict(name=name.decode(), original_shape=shape, runtime_shape=flat))
            else:
                stream.seek(start)
                header.write(read(end - start))
        if len(changes) != 2:
            raise ValueError('Complete VACE model requires both patch embeddings.')
        old_start = (stream.tell() + alignment - 1) // alignment * alignment
        data = header.getvalue()
        new_start = (len(data) + alignment - 1) // alignment * alignment
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix('.part')
        with partial.open('wb') as output:
            output.write(data)
            output.write(b'\0' * (new_start - len(data)))
            stream.seek(old_start)
            shutil.copyfileobj(stream, output, 1024 * 1024)
        partial.replace(target)
    with target.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    saved = dict(version=1, source_sha256=source_sha256, sha256=checksum,
                 tensor_payload_unchanged=True, changes=changes)
    partial_receipt = receipt.with_suffix('.json.part')
    partial_receipt.write_text(json.dumps(saved, indent=2) + '\n')
    partial_receipt.replace(receipt)
    return target
