"""One creator reaction and one topical pinned comment per new Community post."""
from __future__ import annotations

import hashlib

import youtube_community_content as content

VERSION = 1
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (60, 300, 1800)

QUESTIONS = {
    'adil-dan-baik': 'Kebaikan sederhana apa yang ingin kita mulai hari ini?',
    'saling-mengenal': 'Apa yang membantu kita saling memahami meski berbeda latar belakang?',
    'bersama-kesulitan': 'Langkah kecil apa yang membantu kita tetap berusaha saat menghadapi kesulitan?',
    'umar-manfaat': 'Manfaat apa yang ingin kita bagikan agar terus berguna bagi orang lain?',
    'abu-bakr-membela': 'Bagaimana kita bisa membantu orang yang direndahkan dengan cara yang aman?',
    'anas-kelembutan': 'Bagaimana cara menegur yang tegas sekaligus tetap menjaga perasaan?',
    'kebaikan-sedekah': 'Selain uang, bantuan sederhana apa yang bisa kita berikan hari ini?',
    'peduli-yatim': 'Dukungan sederhana apa yang bisa kita berikan sambil tetap menjaga privasi anak?',
    'jangan-merendahkan': 'Apa yang perlu kita jaga agar koreksi tidak berubah menjadi penghinaan?',
    'baik-tanpa-penonton': 'Kebaikan kecil apa yang bisa kita lakukan tanpa menunggu pujian?',
    'ruang-untuk-tumbuh': 'Bagaimana kita bisa memberi orang lain kesempatan untuk memperbaiki diri?',
    'langkah-baik': 'Amanah kecil apa yang ingin kita selesaikan hari ini?',
    'beban-tidak-melebihi': 'Langkah kecil apa yang paling masuk akal untuk kita kerjakan dulu saat merasa kewalahan?',
    'perkataan-lebih-baik': 'Bagaimana cara menasihati tanpa membuat orang merasa direndahkan?',
    'waktu-yang-berharga': 'Satu hal penting apa yang ingin kita beri waktu hari ini?',
    'kepedulian-pada-miskin': 'Kepedulian kecil apa yang bisa kita tunjukkan kepada yang membutuhkan?',
    'berbakti-orang-tua': 'Apa satu hal sederhana yang bisa kita lakukan untuk orang tua hari ini?',
    'sekecil-apapun': 'Kebaikan kecil apa yang sering kita anggap sepele padahal bisa membantu?',
    'silaturahim': 'Siapa yang bisa kita hubungi hari ini untuk menguatkan hubungan?',
    'jangan-putus-asa': 'Apa yang bisa kita lakukan saat harapan terasa menipis?',
    'adil-tanpa-kebencian': 'Bagaimana kita tetap adil ketika sedang tidak menyukai pendapat orang lain?',
    'berbuat-baik-seimbang': 'Kebaikan apa yang bisa kita lakukan tanpa merugikan orang lain?',
    'jangan-gunjing': 'Apa yang perlu kita tanyakan sebelum membicarakan orang yang tidak hadir?',
    'syukur-hal-kecil': 'Apa satu nikmat kecil yang ingin kita syukuri hari ini?',
    'niat-amal': 'Untuk siapa kita melakukan hal baik hari ini?',
    'cinta-untuk-saudara': 'Apa yang kita inginkan untuk diri sendiri yang juga bisa kita berikan untuk orang lain?',
}


def comment_for(planned):
    content.validate(planned)
    question = QUESTIONS.get(planned['key'])
    if not question:
        raise ValueError('Topik Community belum memiliki komentar yang diperiksa.')
    return f"{planned['line']}\n\n{question}"


def plan(planned):
    return dict(version=VERSION, status='pending', comment_text=comment_for(planned),
        caption_sha256=hashlib.sha256(planned['caption'].encode()).hexdigest(),
        liked=False, comment_submission_started=False, comment_confirmed=False,
        comment_id='', pin_submission_started=False, pinned=False,
        attempts=0, next_retry_at=None, last_error='', completed_at=None)


def validate(row):
    from youtube_community_browser import valid_post_url
    from youtube_community import TARGET_ID
    state = row.get('engagement') or {}
    if (row.get('status') != 'published' or row.get('upload_confirmed') is not True
            or row.get('target_channel_id') != TARGET_ID or not valid_post_url(row.get('post_url', ''))
            or state.get('version') != VERSION
            or state.get('post_url') != row.get('post_url')
            or state.get('comment_text') != comment_for(row['content'])
            or row.get('caption') != row['content']['caption']
            or state.get('caption_sha256') != hashlib.sha256(row['caption'].encode()).hexdigest()):
        raise ValueError('Identitas publikasi atau komentar Community berubah; aksi ditahan.')
