"""Build an original 9:16 cartoon Reel from the Creator Assistant idea.

No source footage, no copied characters, no watermark. Narration is generated
locally with edge-tts and assembled with ffmpeg. Run from this folder:

    ../../backend/.venv/bin/python build_reel.py
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'
BUILD = ROOT / 'build'
ASSETS.mkdir(exist_ok=True)
BUILD.mkdir(exist_ok=True)

W, H = 1080, 1920
FPS = 30
VOICE = 'id-ID-ArdiNeural'
FONT_BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_REG = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'

NARRATION = [
    'Kirain dikejar pocong... eh, bangun malah ketemu Pak RT!',
    'Waktu itu saya jalan pulang lewat gang becek. Tiba-tiba ada pocong di belakang saya.',
    'Saya kaget, lari... terus bangun. Yang muncul bukan hantu. Pak RT bawa senter, bilang: ronda, bukan mimpi terus!',
    'Ternyata saya ketiduran di pos ronda. Suara kentongan, bukan pocong. Hanya rekaan kartun, hiburan ya.',
]
CAPTIONS = [
    'KIRAIN DIKEJAR POCONG?!',
    'JALAN PULANG... ADA APA DI BELAKANG?',
    'BANGUN... YANG MUNCUL PAK RT!',
    'KETIDURAN DI POS RONDA. REKAAN KARTUN.',
]


def font(size: int, bold: bool = True):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def gradient(top, bottom):
    image = Image.new('RGB', (W, H))
    draw = ImageDraw.Draw(image)
    for y in range(H):
        ratio = y / (H - 1)
        color = tuple(round(a + (b - a) * ratio) for a, b in zip(top, bottom))
        draw.line((0, y, W, y), fill=color)
    return image


def outlined(draw, shape, fill, outline=(24, 32, 56), width=7, kind='ellipse'):
    method = getattr(draw, kind)
    method(shape, fill=fill, outline=outline, width=width)


def moon(draw, x, y, radius):
    for glow in range(150, 60, -18):
        draw.ellipse((x - glow, y - glow, x + glow, y + glow),
                     fill=(38, 58, 105))
    draw.ellipse((x - radius, y - radius, x + radius, y + radius),
                 fill=(255, 247, 210), outline=(210, 205, 175), width=4)
    draw.ellipse((x - 40, y - 48, x + 10, y + 8), fill=(238, 230, 198))
    draw.ellipse((x + 38, y + 24, x + 66, y + 52), fill=(238, 230, 198))


def house(draw, x, y, width, height, wall, roof):
    draw.rectangle((x, y, x + width, y + height), fill=wall, outline=(18, 26, 48), width=5)
    draw.polygon((x - 30, y, x + width + 30, y, x + width // 2, y - 110),
                 fill=roof, outline=(18, 26, 48))
    for offset in (40, width - 100):
        draw.rectangle((x + offset, y + 70, x + offset + 60, y + 160),
                       fill=(255, 214, 120), outline=(18, 26, 48), width=4)
    draw.rectangle((x + width // 2 - 45, y + height - 150, x + width // 2 + 45, y + height),
                   fill=(40, 58, 92), outline=(18, 26, 48), width=4)


def road(draw, night=True):
    draw.polygon((0, 1180, W, 1180, W, H, 0, H), fill=(26, 44, 78) if night else (196, 172, 142))
    for offset in range(0, W, 90):
        draw.line((offset, 1220, offset - 60, H), fill=(44, 70, 116) if night else (214, 192, 160), width=6)
    for x, length in ((180, 620), (520, 480), (860, 560)):
        draw.ellipse((x - 16, 1220, x + 16, 1220 + length),
                     fill=(58, 86, 138) if night else (226, 204, 172))


def pocong(draw, x, y, scale=1.0, silly=False, angle=0):
    body_w, body_h = round(190 * scale), round(300 * scale)
    layer = Image.new('RGBA', (body_w + 120, body_h + 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = layer.width // 2, layer.height // 2
    d.rounded_rectangle((cx - body_w // 2, cy - body_h // 2, cx + body_w // 2, cy + body_h // 2),
                        radius=round(70 * scale), fill=(246, 246, 238, 255),
                        outline=(34, 42, 66, 255), width=6)
    d.ellipse((cx - body_w // 2 + 10, cy - body_h // 2 - 34,
               cx + body_w // 2 - 10, cy - body_h // 2 + 90),
              fill=(246, 246, 238, 255), outline=(34, 42, 66, 255), width=6)
    eye_y = cy - round(60 * scale)
    for eye_x in (cx - round(42 * scale), cx + round(42 * scale)):
        d.ellipse((eye_x - round(24 * scale), eye_y - round(30 * scale),
                   eye_x + round(24 * scale), eye_y + round(30 * scale)),
                  fill=(255, 255, 255, 255), outline=(34, 42, 66, 255), width=5)
        pupil = round(9 * scale) if silly else round(15 * scale)
        px = eye_x + (round(6 * scale) if silly else 0)
        d.ellipse((px - pupil, eye_y - pupil, px + pupil, eye_y + pupil), fill=(30, 38, 60, 255))
    if silly:
        d.arc((cx - 60, cy - 10, cx + 60, cy + 70), start=10, end=170,
              fill=(34, 42, 66, 255), width=7)
        d.ellipse((cx - 74, cy - 6, cx - 52, cy + 16), fill=(255, 150, 150, 255))
        d.ellipse((cx + 52, cy - 6, cx + 74, cy + 16), fill=(255, 150, 150, 255))
    else:
        d.arc((cx - 50, cy + 10, cx + 50, cy + 70), start=190, end=350,
              fill=(34, 42, 66, 255), width=7)
    for side in (-1, 1):
        d.rounded_rectangle((cx + side * round(90 * scale) - round(26 * scale), cy + round(60 * scale),
                             cx + side * round(90 * scale) + round(26 * scale), cy + round(160 * scale)),
                            radius=round(20 * scale), fill=(246, 246, 238, 255),
                            outline=(34, 42, 66, 255), width=5)
    layer = layer.rotate(angle, expand=True)
    border = ROOT / 'build' / '_pocong.png'
    layer.save(border)
    return Image.open(border).convert('RGBA')


def man(draw, x, y, scale=1.0, scared=False, sleepy=False):
    s = scale
    draw.ellipse((x - 78 * s, y - 300 * s, x + 78 * s, y - 144 * s),
                 fill=(226, 178, 140), outline=(30, 38, 60), width=6)
    draw.pieslice((x - 82 * s, y - 316 * s, x + 82 * s, y - 220 * s),
                  180, 360, fill=(46, 38, 40))
    for eye in (-30, 30):
        draw.ellipse((x + eye * s - 15 * s, y - 236 * s, x + eye * s + 15 * s, y - 206 * s),
                     fill=(255, 255, 255), outline=(30, 38, 60), width=4)
        r = 11 * s if scared else 7 * s
        draw.ellipse((x + eye * s - r, y - 227 * s - r, x + eye * s + r, y - 227 * s + r), fill=(30, 38, 60))
    if scared:
        draw.ellipse((x - 20 * s, y - 180 * s, x + 20 * s, y - 150 * s),
                     fill=(70, 40, 48), outline=(30, 38, 60), width=4)
    else:
        draw.arc((x - 32 * s, y - 190 * s, x + 32 * s, y - 150 * s), 15, 165, fill=(30, 38, 60), width=5)
    draw.rounded_rectangle((x - 88 * s, y - 140 * s, x + 88 * s, y + 70 * s),
                           radius=round(30 * s), fill=(72, 138, 188), outline=(30, 38, 60), width=6)
    for side in (-1, 1):
        draw.line((x + side * 60 * s, y - 90 * s, x + side * 130 * s, y - 10 * s),
                  fill=(226, 178, 140), width=round(24 * s))
    for side in (-1, 1):
        draw.line((x + side * 42 * s, y + 60 * s, x + side * (110 if scared else 60) * s, y + 220 * s),
                  fill=(48, 62, 96), width=round(28 * s))


def pak_rt(draw, x, y, scale=1.0):
    s = scale
    draw.ellipse((x - 64 * s, y - 250 * s, x + 64 * s, y - 122 * s),
                 fill=(214, 166, 130), outline=(30, 38, 60), width=6)
    draw.arc((x - 70 * s, y - 262 * s, x + 70 * s, y - 190 * s), 180, 360, fill=(90, 70, 60), width=12)
    for eye in (-24, 24):
        draw.ellipse((x + eye * s - 10 * s, y - 200 * s, x + eye * s + 10 * s, y - 184 * s), fill=(30, 38, 60))
    draw.arc((x - 34 * s, y - 178 * s, x + 34 * s, y - 140 * s), 15, 165, fill=(30, 38, 60), width=5)
    draw.rounded_rectangle((x - 80 * s, y - 110 * s, x + 80 * s, y + 90 * s),
                           radius=round(26 * s), fill=(255, 158, 46), outline=(30, 38, 60), width=6)
    draw.rectangle((x - 80 * s, y - 40 * s, x + 80 * s, y - 8 * s), fill=(255, 240, 120))
    draw.ellipse((x + 96 * s, y - 60 * s, x + 148 * s, y - 8 * s),
                 fill=(255, 245, 180), outline=(30, 38, 60), width=5)
    draw.polygon((x + 142 * s, y - 74 * s, x + 390 * s, y - 210 * s, x + 390 * s, y + 120 * s),
                 fill=(255, 244, 176))


def big_text(image, text, y, size=76, fill=(255, 224, 96), stroke=(22, 30, 52)):
    draw = ImageDraw.Draw(image)
    f = font(size)
    while size > 32 and draw.textlength(text, font=f) > W - 70:
        size -= 4
        f = font(size)
    width = draw.textlength(text, font=f)
    draw.text(((W - width) / 2 + 4, y + 5), text, font=f, fill=stroke)
    draw.text(((W - width) / 2, y), text, font=f, fill=fill)
    return image


def small_text(image, text, y, size=38, fill=(255, 255, 255)):
    draw = ImageDraw.Draw(image)
    f = font(size, bold=False)
    width = draw.textlength(text, font=f)
    draw.text(((W - width) / 2, y), text, font=f, fill=fill)
    return image


def scene_one():
    image = gradient((9, 18, 46), (34, 66, 118))
    d = ImageDraw.Draw(image)
    moon(d, 880, 560, 96)
    house(d, -40, 900, 330, 560, (28, 42, 76), (18, 28, 54))
    house(d, 760, 960, 360, 500, (24, 38, 70), (16, 26, 50))
    road(d)
    ghost = pocong(d, 760, 1080, 0.95, silly=False, angle=-8)
    image.paste(ghost, (660, 880), ghost)
    d = ImageDraw.Draw(image)
    man(d, 420, 1240, 1.05, scared=True)
    for offset in (0, 40, 90):
        d.line((120 + offset, 980, 330 + offset, 980), fill=(120, 160, 220), width=7)
    big_text(image, 'DIKEJAR POCONG?!', 160, 92)
    small_text(image, 'Kirain mimpi... eh, tunggu dulu.', 290, 40)
    return image


def scene_two():
    image = gradient((12, 22, 52), (28, 52, 96))
    d = ImageDraw.Draw(image)
    moon(d, 190, 260, 90)
    road(d)
    ghost = pocong(d, 540, 900, 1.9, silly=True, angle=5)
    image.paste(ghost, (250, 520), ghost)
    d = ImageDraw.Draw(image)
    man(d, 250, 1620, 0.72, scared=True)
    big_text(image, 'KOK SENYUM SIH?!', 150, 82, fill=(255, 214, 110))
    small_text(image, 'Ini bukan horor. Ini komedi.', 270, 38)
    return image


def scene_three():
    image = gradient((22, 24, 50), (58, 48, 62))
    d = ImageDraw.Draw(image)
    d.rectangle((0, 0, W, 1240), fill=(36, 34, 58))
    d.rounded_rectangle((120, 980, 760, 1520), radius=36, fill=(206, 186, 168), outline=(24, 30, 50), width=7)
    d.rounded_rectangle((150, 1080, 740, 1480), radius=30, fill=(120, 158, 190), outline=(24, 30, 50), width=6)
    d.rounded_rectangle((160, 1010, 420, 1120), radius=28, fill=(246, 244, 232), outline=(24, 30, 50), width=5)
    d.rectangle((820, 420, 1080, 1420), fill=(26, 28, 48), outline=(16, 20, 36), width=8)
    man(d, 430, 1130, 0.86, scared=True)
    pak_rt(d, 900, 1340, 0.82)
    d.ellipse((70, 430, 270, 630), fill=(255, 226, 150))
    big_text(image, 'BANGUN... KETEMU PAK RT!', 150, 70)
    small_text(image, 'Senter menyala, saya kaget.', 260, 38)
    return image


def scene_four():
    image = gradient((252, 166, 108), (250, 226, 186))
    d = ImageDraw.Draw(image)
    d.ellipse((780, 220, 980, 420), fill=(255, 244, 196))
    d.polygon((0, 1100, W, 980, W, 1920, 0, 1920), fill=(206, 184, 150))
    d.rounded_rectangle((110, 940, 610, 1380), radius=24, fill=(150, 104, 70), outline=(60, 44, 36), width=8)
    d.polygon((80, 940, 640, 940, 360, 790), fill=(92, 64, 48), outline=(60, 44, 36))
    man(d, 350, 1320, 0.86, sleepy=True)
    d.rounded_rectangle((640, 1180, 900, 1320), radius=42, fill=(176, 132, 78), outline=(60, 44, 36), width=7)
    d.rectangle((690, 1210, 710, 1290), fill=(70, 52, 38))
    d.rectangle((790, 1210, 810, 1290), fill=(70, 52, 38))
    d.arc((600, 1300, 940, 1500), start=200, end=340, fill=(90, 66, 44), width=9)
    big_text(image, 'KETIDURAN DI POS RONDA', 150, 66, fill=(92, 54, 40), stroke=(255, 234, 196))
    small_text(image, 'Suara kentongan, bukan pocong.', 260, 38, fill=(92, 54, 40))
    d.rounded_rectangle((70, 1820, 1010, 1902), radius=18, fill=(34, 42, 62), outline=(255, 255, 255), width=3)
    small_text(image, 'Hanya rekaan kartun / hiburan', 1834, 34, fill=(255, 255, 255))
    return image


def run(command, *, capture=False):
    result = subprocess.run(command, check=True, text=True, capture_output=capture)
    return result.stdout.strip() if capture else ''


def generate_audio():
    import asyncio
    import edge_tts

    async def speak(index, text):
        await edge_tts.Communicate(text, VOICE).save(str(ASSETS / f'voice-{index + 1}.mp3'))

    async def all_speak():
        await asyncio.gather(*(speak(i, text) for i, text in enumerate(NARRATION)))

    asyncio.run(all_speak())

    wavs = []
    for index in range(1, 5):
        wav = ASSETS / f'voice-{index}.wav'
        run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(ASSETS / f'voice-{index}.mp3'),
             '-ar', '44100', '-ac', '1', str(wav)])
        wavs.append(wav)
    silence = ASSETS / 'silence.wav'
    run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=mono',
         '-t', '0.45', str(silence)])
    concat = BUILD / 'audio.txt'
    concat.write_text(''.join(f"file '{path}'\n" for pair in zip(wavs, [silence] * 3 + [silence])
                              for path in pair))
    merged = BUILD / 'narration.wav'
    run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(concat),
         '-c', 'copy', str(merged)])
    durations = []
    for wav in wavs:
        out = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                   '-of', 'default=nw=1:nk=1', str(wav)], capture=True)
        durations.append(float(out))
    return durations


def build():
    for index, drawer in enumerate((scene_one, scene_two, scene_three, scene_four), 1):
        drawer().save(ASSETS / f'scene-{index}.png')

    durations = generate_audio()
    scene_lengths = [round(value + 0.45, 2) for value in durations]
    starts = []
    cursor = 0.0
    for length in scene_lengths:
        starts.append(cursor)
        cursor += length
    total = round(cursor, 2)

    clips = []
    for index, length in enumerate(scene_lengths, 1):
        caption = CAPTIONS[index - 1].replace(':', '\\:').replace("'", "\\'")
        filters = (
            "zoompan=z='min(zoom+0.0005,1.055)':d=1:x='iw/2-(iw/zoom/2)':"
            "y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,"
            f"drawbox=x=0:y=1550:w=1080:h=260:color=black@0.62:t=fill,"
            f"drawtext=fontfile={FONT_BOLD}:text='{caption}':fontcolor=white:fontsize=52:"
            "x=(w-text_w)/2:y=1638"
        )
        clip = BUILD / f'clip-{index}.mp4'
        run(['ffmpeg', '-y', '-loglevel', 'error', '-loop', '1', '-framerate', str(FPS),
             '-i', str(ASSETS / f'scene-{index}.png'), '-t', str(length), '-vf', filters,
             '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', str(clip)])
        clips.append(clip)

    list_file = BUILD / 'video.txt'
    list_file.write_text(''.join(f"file '{path}'\n" for path in clips))
    silent = BUILD / 'silent.mp4'
    run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(list_file),
         '-c', 'copy', str(silent)])
    final = ROOT / 'pocong-pak-rt-reel.mp4'
    run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(silent), '-i', str(BUILD / 'narration.wav'),
         '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', str(final)])

    report = dict(source='Facebook Creator Assistant idea, adapted with original cartoon art',
                  voice=VOICE, total_seconds=total, scene_lengths=scene_lengths, starts=starts,
                  narration=NARRATION, captions=CAPTIONS, output=str(final),
                  originality='No source footage, no copied characters, no watermark; fictional and labelled as cartoon.')
    (ROOT / 'production.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    build()
