#!/usr/bin/env python3
"""Verifikasi ASR lokal untuk baris dialog film.

Mentranskripsi tiap audio/lines/<id>.wav dengan faster-whisper (offline, model
Lokal Systran/faster-whisper-small) lalu membandingkannya dengan teks naskah di
audio/timeline.json. Laporan ditulis ke audio/asr-report.json, urut dari
kemiripan terendah.

Nilai sim = 1 - jarak edit karakter / panjang teks referensi (huruf kecil,
tanda baca dan spasi berlebih dirapikan). Nilai bisa negatif bila hasil ASR
jauh lebih panjang dari teks asli.

Pemakaian:
    python3 tools/asr_verify.py [small|base]
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
LOCAL_PY = REPO / "backend" / "data" / "long_qc_python"
if LOCAL_PY.is_dir():
    sys.path.insert(0, str(LOCAL_PY))
os.environ.setdefault("HF_HOME", str(Path.home() / ".cache" / "huggingface"))


def norm(text: str) -> str:
    text = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def lev(a: str, b: str) -> int:
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nd = [i]
        for j, y in enumerate(b, 1):
            nd.append(min(d[j] + 1, nd[j - 1] + 1, d[j - 1] + (x != y)))
        d = nd
    return d[-1]


def sim(ref: str, asr: str) -> float:
    rr, hh = norm(ref), norm(asr)
    return round(1 - lev(rr, hh) / max(1, len(rr)), 3)


def main() -> None:
    size = sys.argv[1] if len(sys.argv) > 1 else "small"
    from faster_whisper import WhisperModel

    timeline = json.loads((ROOT / "audio" / "timeline.json").read_text(encoding="utf-8"))
    model = WhisperModel(
        f"Systran/faster-whisper-{size}",
        device="cpu",
        compute_type="int8",
        local_files_only=True,
    )
    report = []
    for line in timeline["lines"]:
        line_id = line["id"]
        wav = ROOT / "audio" / "lines" / f"{line_id}.wav"
        segments, _ = model.transcribe(str(wav), language="id", beam_size=5)
        heard = " ".join(s.text.strip() for s in segments).strip()
        report.append(
            {
                "sim": sim(line["text"], heard),
                "id": line_id,
                "speaker": line["speaker"],
                "ref": line["text"],
                "asr": heard,
            }
        )
        print(f"[asr] {line_id} sim={report[-1]['sim']:.3f}", flush=True)

    report.sort(key=lambda x: x["sim"])
    out = ROOT / "audio" / "asr-report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    mean = sum(x["sim"] for x in report) / len(report)
    print(f"[asr] {len(report)} baris, rata-rata sim={mean:.3f}, ditulis ke {out}", flush=True)


if __name__ == "__main__":
    main()
