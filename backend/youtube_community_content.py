"""Original Islamic reminders grounded in a checked, bounded reference library.

All Indonesian copy is our paraphrase/reflection, never a purported verbatim
translation or an invented quotation attributed to a companion.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
from pathlib import Path

VERSION = 1
RENDER_POLICY_VERSION = 2
ASSETS = Path(__file__).parent / "assets/youtube-community"
FULL_POSTERS = {
    "adil-dan-baik": "first-kindness.png",
    "umar-manfaat": "umar-benefit-v2.png",
    "kebaikan-sedekah": "kindness-beyond-money-v2.png",
}
BACKGROUND = "cream-lantern-background-v2.png"
CHECKED_ON = '2026-11-29'
CATEGORIES = ('quran', 'sahabat', 'kebaikan', 'renungan')
LABELS = dict(quran='Pesan Al-Qur’an', sahabat='Teladan Sahabat',
              kebaikan='Pengingat Kebaikan', renungan='Renungan Kebaikan')


def item(key, category, title, line, body, reference, url, motif):
    return dict(key=key, category=category, title=title, line=line, body=body,
                reference=reference, source_url=url, motif=motif, checked_on=CHECKED_ON)


TOPICS = (
    item('adil-dan-baik', 'quran', 'Jangan menunda kebaikan.',
         'Mulai dari satu tindakan baik hari ini.',
         'QS. An-Nahl 16:90 mengingatkan tentang keadilan, berbuat baik, dan membantu kerabat. '
         'Hari ini, kita bisa memulainya dengan menepati janji atau membantu keluarga.',
         'QS. An-Nahl 16:90', 'https://quran.com/16/90', 'lantern'),
    item('saling-mengenal', 'quran', 'Berbeda untuk saling mengenal.',
         'Hormati sesama. Jaga cara kita memperlakukan orang lain.',
         'QS. Al-Hujurat 49:13 mengajak manusia saling mengenal dan mengingatkan bahwa '
         'kemuliaan di sisi Allah berkaitan dengan ketakwaan. Perbedaan suku atau asal '
         'bukan alasan merendahkan orang lain.',
         'QS. Al-Hujurat 49:13', 'https://quran.com/49/13', 'arch'),
    item('bersama-kesulitan', 'quran', 'Tetap berusaha. Tetap berharap.',
         'Saat terasa berat, jangan hadapi semuanya sendirian.',
         'QS. Asy-Syarh 94:5–6 mengingatkan adanya kemudahan bersama kesulitan. '
         'Renungan untuk hari ini: lanjutkan ikhtiar, berdoa, dan mintalah bantuan saat perlu. '
         'Kita tidak perlu berpura-pura kuat setiap waktu.',
         'QS. Asy-Syarh 94:5–6', 'https://quran.com/94/5-6', 'sunrise'),
    item('umar-manfaat', 'sahabat', 'Kebaikan yang terus memberi manfaat.',
         'Belajar dari Umar bin Khattab tentang berbagi manfaat.',
         'Dalam riwayat tentang tanah di Khaibar, Umar bin Khattab meminta petunjuk '
         'kepada Nabi, lalu menjadikan tanah itu sebagai wakaf dan menyalurkan hasilnya '
         'untuk berbagai keperluan kebaikan. Teladannya mengajak kita memikirkan manfaat '
         'harta, bukan hanya kepemilikannya.',
         'Sahih al-Bukhari 2737', 'https://sunnah.com/bukhari:2737', 'plant'),
    item('abu-bakr-membela', 'sahabat', 'Berani melindungi yang disakiti.',
         'Teladan Abu Bakr dalam membela Nabi.',
         'Riwayat Sahih al-Bukhari 3678 menceritakan Abu Bakr menolong Nabi ketika '
         'beliau diserang saat salat. Pelajaran yang kita renungkan: kepedulian '
         'perlu hadir dalam tindakan. Dalam keseharian, bantu orang yang direndahkan '
         'dengan cara yang aman dan bijaksana.',
         'Sahih al-Bukhari 3678', 'https://sunnah.com/bukhari:3678', 'arch'),
    item('anas-kelembutan', 'sahabat', 'Lembut bukan berarti lemah.',
         'Belajar menjaga ucapan dari kesaksian Anas bin Malik.',
         'Anas bin Malik menuturkan pengalamannya melayani Nabi selama sepuluh tahun '
         'dan kelembutan beliau dalam memperlakukannya. Renungan kita: menegur '
         'tidak harus melukai, dan memberi arahan tidak perlu merendahkan.',
         'Sahih al-Bukhari 6038', 'https://sunnah.com/bukhari:6038', 'lantern'),
    item('kebaikan-sedekah', 'kebaikan', 'Kebaikan tidak selalu berupa uang.',
         'Bantuan sederhana pun bisa berarti bagi seseorang.',
         'Hadis dalam Sahih al-Bukhari 6021 mengajarkan nilai sedekah pada perbuatan baik. '
         'Membantu membawa barang, menunjukkan jalan, atau mendampingi orang yang '
         'kesulitan adalah contoh tindakan baik yang bisa kita pilih hari ini.',
         'Sahih al-Bukhari 6021', 'https://sunnah.com/bukhari:6021', 'plant'),
    item('peduli-yatim', 'kebaikan', 'Hadir untuk yang membutuhkan.',
         'Kepedulian tumbuh lewat perhatian yang berkelanjutan.',
         'Sahih al-Bukhari 6005 menerangkan keutamaan merawat anak yatim. '
         'Mari bantu melalui cara yang bertanggung jawab: menjaga martabat, '
         'menghormati privasi, dan mendukung kebutuhan mereka secara berkelanjutan.',
         'Sahih al-Bukhari 6005', 'https://sunnah.com/bukhari:6005', 'arch'),
    item('jangan-merendahkan', 'kebaikan', 'Jaga martabat sesama.',
         'Koreksi kesalahan tanpa merendahkan asal-usul seseorang.',
         'Dalam riwayat Abu Dzar, Nabi mengoreksi penghinaan terhadap seseorang '
         'melalui ibunya dan mengingatkan tentang memperlakukan orang yang berada '
         'dalam tanggungan secara manusiawi. Renungan kita: pilih kata yang adil '
         'dan bantu orang ketika tugasnya terlalu berat.',
         'Sahih al-Bukhari 30', 'https://sunnah.com/bukhari:30', 'lantern'),
    item('baik-tanpa-penonton', 'renungan', 'Tetap baik, meski tak dilihat.',
         'Tidak semua kebaikan perlu diumumkan.',
         'Ada kebaikan yang cukup dilakukan dengan tenang: membantu keluarga, '
         'menjaga kepercayaan, atau menahan ucapan yang menyakiti. '
         'Mari memilih satu tindakan baik tanpa menunggu pujian.',
         'Terinspirasi QS. An-Nahl 16:90', 'https://quran.com/16/90', 'lantern'),
    item('ruang-untuk-tumbuh', 'renungan', 'Beri ruang untuk bertumbuh.',
         'Kita semua sedang belajar menjadi lebih baik.',
         'Kesalahan bisa menjadi awal perbaikan ketika dihadapi dengan jujur. '
         'Saat menasihati, sisakan ruang bagi orang lain untuk belajar. '
         'Kelembutan membuat percakapan lebih mungkin didengar.',
         'Terinspirasi Sahih al-Bukhari 6038', 'https://sunnah.com/bukhari:6038', 'plant'),
    item('langkah-baik', 'renungan', 'Satu langkah baik hari ini.',
         'Mulai dari yang dekat dan mampu kita lakukan.',
         'Kita tidak harus menyelesaikan semua masalah untuk membawa manfaat. '
         'Hubungi keluarga, bantu tetangga, atau selesaikan amanah kecil. '
         'Kebaikan dimulai dari tindakan yang sungguh dikerjakan.',
         'Terinspirasi Sahih al-Bukhari 6021', 'https://sunnah.com/bukhari:6021', 'sunrise'),
)


def caption_for(topic: dict) -> str:
    note = ('Renungan redaksi, bukan kutipan ayat, hadis, atau ucapan sahabat.'
            if topic['category'] == 'renungan' else 'Ringkasan makna dan renungan, bukan kutipan harfiah.')
    return (f"{topic['title']}\n\n{topic['body']}\n\n{note}\n"
               f"Rujukan: {topic['reference']}\n{topic['source_url']}\n\n"
               'Kebaikan sederhana apa yang ingin kita lakukan hari ini?\n\n'
               '#PengingatKebaikan #RenunganIslami #RYUUNDY')


def plan(published=(), *, excluded=()) -> dict:
    history = list(published)
    category = CATEGORIES[len(history) % len(CATEGORIES)]
    seen = [row.get('topic_key') for row in history]
    available = [row for row in TOPICS if row['key'] not in excluded]
    if not available:
        raise ValueError('Topik Community menunggu pencocokan posting sebelumnya.')
    candidates = [row for row in available if row['category'] == category] or available
    topic = min(candidates, key=lambda row: seen.count(row['key']))
    result = deepcopy(topic)
    caption = caption_for(topic)
    result.update(label=LABELS[topic['category']], caption=caption,
                  content_hash=hashlib.sha256(caption.encode()).hexdigest())
    return result


def validate(content: dict) -> None:
    original = next((row for row in TOPICS if row['key'] == content.get('key')), None)
    if not original or any(content.get(key) != value for key, value in original.items()):
        raise ValueError('Materi berbeda dari rujukan yang diperiksa; publikasi ditahan.')
    if content.get('caption') != caption_for(original) or hashlib.sha256(content['caption'].encode()).hexdigest() != content.get('content_hash'):
        raise ValueError('Integritas caption Community tidak valid.')


def verify_artwork() -> None:
    from PIL import Image, ImageFont
    for name in {*FULL_POSTERS.values(), BACKGROUND}:
        path = ASSETS / name
        if not path.is_file():
            raise ValueError(f'Ilustrasi Community wajib belum tersedia: {name}')
        with Image.open(path) as asset:
            if asset.width != asset.height or min(asset.size) < 1000:
                raise ValueError(f'Ilustrasi Community tidak memenuhi komposisi dan resolusi: {name}')
            asset.verify()
    for style in ('Regular', 'Bold', 'Italic'):
        ImageFont.truetype(f'/usr/share/fonts/truetype/noto/NotoSerif-{style}.ttf', 24)


def render(content: dict, destination: Path) -> dict:
    """Use approved illustrated artwork for every topic; never fall back to line icons."""
    import os
    import tempfile
    from PIL import Image, ImageDraw, ImageFont

    validate(content)
    size = 1200
    asset = ASSETS / FULL_POSTERS.get(content['key'], BACKGROUND)
    if not asset.is_file():
        raise ValueError('Ilustrasi Community berkualitas belum tersedia; publikasi ditahan.')
    with Image.open(asset) as original:
        if original.width != original.height or min(original.size) < 1000:
            raise ValueError('Ilustrasi Community tidak memenuhi ukuran dan komposisi persegi.')
        image = original.convert('RGB').resize((size, size), Image.Resampling.LANCZOS)

    if content['key'] not in FULL_POSTERS:
        draw = ImageDraw.Draw(image)
        fonts = Path('/usr/share/fonts/truetype/noto')
        def font(pixels, style='Regular'):
            return ImageFont.truetype(str(fonts / f'NotoSerif-{style}.ttf'), pixels)

        def wrap(text, face, width):
            lines = ['']
            for word in text.split():
                candidate = (lines[-1] + ' ' + word).strip()
                if draw.textlength(candidate, font=face) > width and lines[-1]:
                    lines.append(word)
                else:
                    lines[-1] = candidate
            return lines

        def centered(text, y, face, fill='#103d2d', tracking=0):
            if tracking:
                width = sum(draw.textlength(char, font=face) for char in text) + tracking * (len(text)-1)
                x = (size-width)/2
                for char in text:
                    draw.text((x, y), char, font=face, fill=fill)
                    x += draw.textlength(char, font=face) + tracking
            else:
                draw.text((size/2, y), text, font=face, fill=fill, anchor='mt')

        # All text has dedicated light-paper space above the illustrated still life.
        centered(LABELS[content['category']].upper(), 108, font(22, 'Bold'), '#fff5db', tracking=1.4)
        for pixels in range(100, 59, -2):
            face = font(pixels, 'Bold')
            lines = wrap(content['title'], face, 1010)
            step = round(pixels*1.19)
            if len(lines) <= 3 and len(lines)*step <= 320:
                break
        if len(lines) > 3:
            raise ValueError('Judul Community terlalu panjang untuk desain yang terbaca.')
        y = 205 + (320-len(lines)*step)/2
        for line in lines:
            centered(line, y, face)
            y += step
        for pixels in range(35, 25, -1):
            subtitle_font = font(pixels, 'Italic')
            subtitle = wrap(content['line'], subtitle_font, 980)
            if len(subtitle) <= 2:
                break
        if len(subtitle) > 2:
            raise ValueError('Subjudul Community terlalu panjang untuk area aman.')
        for index, line in enumerate(subtitle):
            centered(line, 556+index*46, subtitle_font)
        reference = content['reference']
        if not reference.startswith('Terinspirasi'):
            reference = 'Renungan dari ' + reference
        for index, line in enumerate(wrap(reference, font(23), 1000)):
            centered(line, 670+index*29, font(23))
        centered('RYUUNDY', 1090, font(30, 'Bold'), tracking=5)

    destination.parent.mkdir(parents=True, exist_ok=True)
    thumbnail = destination.with_name(destination.stem + '-thumbnail.png')
    for target, picture in ((destination, image),
                            (thumbnail, image.resize((480, 480), Image.Resampling.LANCZOS))):
        descriptor, temporary = tempfile.mkstemp(prefix='.community-image-', suffix='.png', dir=target.parent)
        os.close(descriptor)
        try:
            picture.save(temporary, format='PNG', optimize=True)
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return dict(image_path=str(destination), thumbnail_path=str(thumbnail),
                image_sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),
                width=size, height=size, original_graphic=True,
                render_policy_version=RENDER_POLICY_VERSION,
                visual_source='approved_ai_illustration', visual_asset=asset.name,
                visual_asset_sha256=hashlib.sha256(asset.read_bytes()).hexdigest())
