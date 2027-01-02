"""Owner-directed original life stories, admitted only by the scheduled campaign.

Reservations precede local generation and survive restarts. Rendering and platform
submission retain their existing QC, license, identity and publication gates.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import fcntl
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
from zoneinfo import ZoneInfo

from failed_upload_cleanup import write_json

VERSION = 1
THEME = 'life_comeback'
SERIES = 'Langkah Kecil RYUUNDY'
REFERENCE = 'https://www.youtube.com/shorts/mTjyPANpdGw'
ROLES = ('hook', 'problem', 'decision', 'action', 'consequence', 'payoff')
TOPICS = (
    'Pekerja kehilangan pekerjaan, meminta informasi lowongan dan mendapat kesempatan kerja harian yang masuk akal',
    'Pedagang sepi pembeli, bertanya kebutuhan tetangga dan menguji pesanan kecil tanpa menambah utang',
    'Pekerja malu menerima pekerjaan sederhana, belajar menjaga kebutuhan pokok sambil mencari pekerjaan tetap',
    'Keluarga berselisih soal pengeluaran, mencatat kebutuhan bersama dan menyepakati satu perubahan kecil',
    'Sahabat merasa dilupakan, mengutarakan kebutuhan secara jelas tanpa menuduh semua teman meninggalkannya',
    'Anak dewasa lelah membandingkan pencapaian, memilih satu target realistis dan menyelesaikannya perlahan',
    'Pekerja kelelahan menerima semua permintaan, belajar menyampaikan batas waktu dengan sopan',
    'Usaha rumahan mendapat kritik, memeriksa satu keluhan nyata dan memperbaiki layanan tanpa janji berlebihan',
    'Orang tua dan anak salah paham lewat pesan singkat, memilih berbicara langsung dan saling mendengarkan',
    'Pekerja mendapat penghasilan pertama setelah masa sulit, memisahkan kebutuhan pokok dari belanja impulsif',
    'Tetangga sungkan meminta bantuan, menawarkan pertukaran keterampilan yang jelas dan saling menghargai',
    'Pelamar ditolak berkali-kali, memperbaiki satu contoh hasil kerja dan menerima masukan yang spesifik',
    'Pedagang mengambil terlalu banyak pesanan, menyampaikan batas kapasitas sebelum kualitas menurun',
    'Keluarga menghadapi rencana yang tertunda, membagi tugas kecil tanpa menyalahkan anggota keluarga',
    'Pekerja baru takut bertanya, mencatat instruksi dan mengonfirmasi tugas sebelum melakukan kesalahan',
    'Teman salah paham tentang pinjaman barang, mengembalikan barang dan menyepakati batas dengan jujur',
)
RECOVERY_GENRES = (
    'life', 'mystery', 'emotion', 'comedy', 'life', 'mystery', 'emotion', 'moral',
    'life', 'mystery', 'comedy', 'emotion', 'life', 'mystery', 'emotion', 'life',
    'comedy', 'mystery', 'life', 'moral',
)
RECOVERY_TOPICS = {
    'life': TOPICS,
    'mystery': (
        'Di perpustakaan yang sudah tutup, bunyi halaman terus terdengar. Penjaga mengikuti petunjuk kecil dan menemukan asalnya.',
        'Urutan lampu koridor berubah setiap malam. Penghuni mencatat polanya dan menemukan alasan yang menyentuh.',
        'Sebuah jam berhenti pada menit yang sama di rumah kosong. Dua tetangga menguji petunjuk yang berbeda.',
        'Lonceng terdengar di pasar yang sepi. Seorang pedagang mengikuti bunyinya dan menemukan benda peninggalan yang terlupakan.',
        'Pintu gudang kebun bergerak tanpa ada orang. Penjaga memperhatikan jejaknya dan mengambil tindakan yang masuk akal.',
    ),
    'emotion': (
        'Seorang penjahit menemukan catatan ucapan terima kasih dari pelanggan yang dulu ia bantu.',
        'Dua saudara berdamai setelah memahami alasan masing-masing menyimpan barang peninggalan yang sama.',
        'Seorang teman kembali ke tempat latihan yang dulu ia tinggalkan dan meminta kesempatan memperbaiki kesalahpahaman.',
        'Warga mengira tetangganya ingin menyendiri sampai mereka memahami satu kebiasaan kecil yang berarti baginya.',
    ),
    'comedy': (
        'Dua panitia membawa dua kotak berlabel sama ke acara yang berbeda dan harus mengatasi pertukaran itu.',
        'Seorang penghuni memasang petunjuk untuk kurir. Tetangganya membaca petunjuk itu dengan cara yang tidak ia duga.',
        'Tiga relawan berlatih peran yang sama untuk pertunjukan lingkungan dan menemukan cara memakai kekacauan itu.',
    ),
    'moral': (
        'Penjaga perpustakaan menghadapi buku rusak dan menunjukkan bagaimana mengakui kesalahan serta memperbaikinya.',
        'Seorang pegawai menemukan catatan pembayaran ganda dan mencari cara mengembalikannya dengan sopan.',
    ),
}
BRIEF = (
    'Arahan seri yang disetujui pemilik RYUUNDY: cerita kehidupan orisinal Indonesia, '
    'situasi konkret -> konflik -> keputusan -> tindakan -> konsekuensi -> penyelesaian. '
    'Tokoh dewasa konsisten, ilustrasi 2D orisinal, gerakan kamera lembut; '
    'caption frasa stabil tanpa kedipan. Empatik, tidak menghakimi. '
    'Tidak meniru tokoh, pakaian khas, dialog, suara, logo atau gambar referensi. '
    'Cerita merupakan ilustrasi fiksi, bukan kesaksian nyata atau nasihat profesional. '
    'Hindari klaim agama, diagnosis, investasi, janji sukses, tokoh publik dan penghinaan. '
    'Tindakan pertama muncul sebelum sepertiga durasi. Akhir menuntaskan masalah kecil, '
    'bukan menjanjikan semua kesulitan selesai. Maksimal satu pertanyaan pengalaman penonton.'
)


def read(path: Path) -> dict:
    if not path.exists():
        return {'version': VERSION, 'episodes': {}}
    state = json.loads(path.read_text())
    if (not isinstance(state, dict) or state.get('version') != VERSION
            or not isinstance(state.get('episodes'), dict)
            or any(not isinstance(row, dict) or not row.get('day') or not row.get('status')
                   for row in state['episodes'].values())):
        raise ValueError('Ledger cerita cron tidak valid; reservasi dipertahankan')
    return state


def today(now=None) -> str:
    return (now or datetime.now(ZoneInfo('Asia/Jakarta'))).astimezone(ZoneInfo('Asia/Jakarta')).date().isoformat()


def due(state: dict, plan: dict, limit: int, now=None, *, lane='scheduled_short') -> bool:
    budget = plan.get('lanes', {}).get(lane, {})
    day = today(now)
    attempts = sum(row.get('day') == day for row in state['episodes'].values())
    # Two experiments fit inside the existing 17; space the second after six
    # occupied slots. Failed attempts consume this feature's daily budget too.
    return bool(plan.get('enabled') and plan.get('day') == day and budget.get('remaining', 0) > 0
                and attempts < max(0, min(2, limit))
                and (lane == 'private_short' or attempts == 0 or budget.get('used', 0) >= 6))


def unused_local_episodes(state):
    from cron_local_episodes import EPISODES

    used = {row.get('topic') for row in state['episodes'].values()}
    return {topic: kind for topic, (kind, _) in EPISODES.items() if topic not in used}


def reserve(path: Path, run_id: str, day: str, limit: int, topic_seed: str = "", *, recovery=False,
            catalog_only=False) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read(path)
        if run_id in state['episodes']:
            return dict(state['episodes'][run_id])
        if sum(row.get('day') == day for row in state['episodes'].values()) >= min(2, max(0, limit)):
            raise ValueError('Jatah eksperimen cerita cron hari ini sudah terpakai')
        cutoff = (datetime.fromisoformat(day) - timedelta(days=7)).date().isoformat()
        recent = {row.get('topic') for row in state['episodes'].values() if row.get('day', '') >= cutoff}
        genre = None
        if recovery:
            index = sum(row.get('genre') in RECOVERY_TOPICS for row in state['episodes'].values())
            genre = RECOVERY_GENRES[index % len(RECOVERY_GENRES)]
        catalog = unused_local_episodes(state)
        ready = [topic for topic, kind in catalog.items() if kind == (genre or 'life')]
        generated = [topic for topic in RECOVERY_TOPICS.get(genre, TOPICS) if topic not in recent]
        choices = ready or (list(catalog) if catalog_only else generated)
        if not choices:
            raise ValueError('Topik segar cerita cron belum tersedia')
        if topic_seed and catalog_only and topic_seed not in catalog:
            raise ValueError('Niche ini memerlukan model pengarahan lokal yang belum siap.')
        topic = topic_seed if topic_seed and topic_seed not in recent else ""
        if topic_seed and not topic:
            raise ValueError('Topik orisinal niche sudah dicoba pekan ini')
        if not topic:
            topic = choices[int(hashlib.sha256(run_id.encode()).hexdigest(), 16) % len(choices)]
        row = dict(day=day, topic=topic, status='reserved')
        if genre:
            row['genre'] = catalog.get(topic, genre)
        state['episodes'][run_id] = row
        write_json(path, state)
        return dict(row)


def update(path: Path, run_id: str, **changes):
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read(path)
        state['episodes'][run_id].update(changes)
        write_json(path, state)


def tokens(text: str) -> set[str]:
    return set(re.findall(r'\w+', text.casefold()))


def validate(payload: dict, previous: list[str], *, recovery=False) -> tuple[str, str]:
    if not isinstance(payload, dict):
        raise ValueError('Naskah cerita harus berupa objek')
    title, character = str(payload.get('title') or '').strip(), str(payload.get('character_bible') or '').strip()
    scenes = payload.get('scenes')
    if not 4 <= len(title.split()) <= 14 or len(character.split()) < 12:
        raise ValueError('Judul atau identitas karakter cerita belum lengkap')
    if not isinstance(scenes, list) or len(scenes) != len(ROLES):
        raise ValueError('Cerita wajib memiliki enam beat lengkap')
    paragraphs, narration, visuals = [], [], []
    for index, (scene, role) in enumerate(zip(scenes, ROLES), 1):
        if not isinstance(scene, dict) or scene.get('role') != role:
            raise ValueError('Urutan beat cerita tidak lengkap')
        voice, visual = str(scene.get('narration') or '').strip(), str(scene.get('visual') or '').strip()
        minimum, maximum = (6, 26) if recovery else (12, 48)
        if '\n' in voice or '\n' in visual or not minimum <= len(voice.split()) <= maximum or len(visual.split()) < 10:
            raise ValueError('Narasi atau aksi visual cerita belum konkret')
        narration.append(voice); visuals.append(visual)
        paragraphs.append(f'## Adegan {index} — {role}\nNarasi: {voice}\nVisual: {character}. {visual}\n'
                          'Arahan sutradara: Ilustrasi 2D Indonesia orisinal, satu aksi yang terlihat; '
                          'kamera pelan, ekspresi sesuai narasi, tanpa tulisan di dalam gambar.')
    spoken = ' '.join(narration)
    total_min, total_max = (65, 120) if recovery else (150, 240)
    if not total_min <= len(spoken.split()) <= total_max or len(set(narration)) != 6 or len(set(visuals)) != 6:
        raise ValueError('Durasi atau variasi adegan cerita belum layak')
    if re.search(r'(?i)https?://|pasti (?:kaya|sukses|sembuh)|dijamin|bunuh diri|investasi|azab|kisah nyata', title + ' ' + spoken):
        raise ValueError('Cerita memuat klaim atau topik yang perlu review terpisah')
    current = tokens(spoken)
    for old in previous:
        baseline = tokens(old)
        if current and len(current & baseline) / len(current | baseline) >= .58:
            raise ValueError('Naskah terlalu mirip episode sebelumnya')
    # Explicit scene blocks keep the TTS from reading production directions.
    return title, '\n\n'.join(paragraphs)


def disclose(value: str, limit: int) -> str:
    line = 'Cerita ilustrasi fiksi RYUUNDY; narasi dan visual dibuat dengan bantuan AI.'
    if line in value:
        return value[:limit]
    return value[:max(0, limit-len(line)-2)].rstrip() + '\n\n' + line


def preflight(sidecar: dict, expected_script: str | None = None, *, recovery=False) -> str | None:
    def section(key):
        value = sidecar.get(key)
        return value if isinstance(value, dict) else {}
    marker = section('cron_life_story')
    if marker.get('version') != VERSION or marker.get('series') != SERIES:
        return 'Bukti seri cerita cron belum tersedia.'
    if expected_script is not None and marker.get('script_sha256') != hashlib.sha256(expected_script.encode()).hexdigest():
        return 'Identitas naskah cerita cron tidak cocok dengan hasil render.'
    try:
        duration = float(sidecar.get('duration') or 0)
    except (TypeError, ValueError):
        duration = 0
    local = section('local_production')
    from cron_local_story import ENGINE, ILLUSTRATED_MOTION
    if local:
        from cron_local_story import MIN_SECONDS, MAX_SECONDS, MODEL
        provider = local.get('provider')
        if (local.get('version') != 1 or provider not in {'ollama_loopback','clipforge_local_episode'}
                or (provider == 'ollama_loopback' and local.get('model') != MODEL)
                or local.get('external_providers_used') is not False
                or section('video_generation').get('engine') not in {'motlab_cinematic_3d', 'motlab_cinematic_2d', ENGINE}
                or local.get('visual_review', {}).get('passed') is not True
                or local.get('visual_review', {}).get('method') not in {
                    'decoded_frames_and_planned_contacts','decoded_frames_and_local_vision'}
                or local.get('contacts', {}).get('passed') is not True
                or local.get('media_sha256') != section('final_qc').get('media_sha256')):
            return 'Bukti produksi lokal dan QC visual cerita cron belum sah.'
        if ('character_motion' in local
                or section('narration_quality').get('timestamps') in {
                    'measured_phrase_and_pcm_phonemes', 'measured_phrase_and_word_timings'}):
            from local_character_motion import VERSION as MOTION_VERSION
            motion = local.get('character_motion')
            if (not isinstance(motion, dict) or motion.get('version') != MOTION_VERSION
                    or motion.get('passed') is not True):
                return 'Bukti sinkronisasi dialog dan gerak tokoh belum sah.'
        minimum, maximum = MIN_SECONDS, MAX_SECONDS
    else:
        minimum, maximum = (25, 60) if recovery else (60, 180)
    if (sidecar.get('aspect_ratio') != '9:16' or not math.isfinite(duration) or not minimum <= duration <= maximum
            or section('final_qc').get('passed') is not True
            or section('narration_quality').get('passed') is not True
            or section('cold_open_contract').get('quality_gate_passed') is not True
            or section('dynamic_captions').get('presentation') != 'stable_phrase_no_active_word_flicker'):
        return 'Cerita cron tertahan QC durasi, narasi, visual, pembuka atau caption.'
    ledger = section('asset_license_ledger')
    if ledger.get('complete') is not True:
        return 'Bukti izin provider gambar, suara dan musik cerita cron belum lengkap.'
    generation = section('video_generation')
    visual_motion_ok = (generation.get('subject_motion_enabled') is True
        or (generation.get('engine') == ENGINE and generation.get('visual_motion') == ILLUSTRATED_MOTION))
    if (recovery or local) and (
        not visual_motion_ok
        or section('rights').get('third_party_video_used') is not False
        or (section('rights').get('third_party_music_used') is not False
            and str(section('rights').get('third_party_music_license') or '').casefold() not in {'cc0', 'cc0-1.0'})
    ):
        return 'Short pemulihan perlu bukti gerak subjek orisinal dan audio serta visual tanpa aset pihak ketiga.'
    if (recovery or local) and (section('final_qc').get('resolution') != '1080x1920'
                     or section('final_qc').get('fps') != 30):
        return 'Short pemulihan harus terverifikasi 1080 × 1920 pada 30 FPS.'
    return None


def mark_render(path: Path, sidecar: dict, script: str, title: str) -> Path:
    """Use a Short filename so legacy uploader and growth classifiers agree."""
    target = path.with_name('clip_01_cron_life_story.mp4')
    if path != target:
        if target.exists():
            raise ValueError('Output cerita cron sudah ada; identitas hasil dipertahankan')
        path.rename(target)
        for suffix in ('_thumb.jpg', '_thumb_b.jpg', '_thumb_c.jpg', '.srt', '.dynamic.ass'):
            source = path.with_name(path.stem + suffix)
            if source.is_file():
                shutil.copy2(source, target.with_name(target.stem + suffix))
    local_motion = bool(sidecar.get('local_production'))
    from cron_local_story import ENGINE, ILLUSTRATED_MOTION
    generation = sidecar.get('video_generation') if isinstance(sidecar.get('video_generation'), dict) else {}
    illustrated = (generation.get('engine') == ENGINE
        and generation.get('visual_motion') == ILLUSTRATED_MOTION)
    sidecar.update(title=title or sidecar.get('title'), output_format='portrait_short',
        cron_life_story=dict(version=VERSION, series=SERIES, fiction=True,
            owner_direction_sha256=hashlib.sha256(BRIEF.encode()).hexdigest(),
            script_sha256=hashlib.sha256(script.encode()).hexdigest(),
            source_media_reused=False, reference_used_for_structure_only=True,
            motion_recipe=('original_local_illustrated_scenes_with_camera' if illustrated else
                           'local_semantic_character_and_prop_motion' if local_motion else
                           'original_illustrated_scenes_with_camera'),
            subject_motion_claimed=local_motion and not illustrated))
    return target


def illustrated_recipe_allowed(enabled, aspect, duration, scenes, camera_shots):
    return bool(enabled is True and aspect == '9:16' and math.isfinite(duration)
                and 60 <= duration <= 180 and len(scenes) >= 6 and camera_shots >= 6
                and len({scene.narration for scene in scenes}) >= 6)


def run(api, run_id: str, request):
    """Called inside the single campaign owner, before source discovery."""
    with api.auto_viral_lock:
        owner = api.auto_viral_runs[run_id]
    if owner.trigger != 'schedule' or not request.cron_original_story:
        raise ValueError('Seri cerita ini khusus cron')
    recovery = request.cron_daily_lane == 'private_short'
    from cron_local_story import MAX_SECONDS, MIN_SECONDS, RIGHTS, author, capabilities
    topic_seed = ''
    if request.cron_niche_trial:
        from cron_niche_production import FICTION_TOPICS
        topic_seed = FICTION_TOPICS.get(request.cron_theme_key, '')
        if not topic_seed:
            raise ValueError('Tema ini membutuhkan produksi dan penelitian terpisah')
    api.ensure_auto_viral_campaign_not_cancelled(run_id)
    runtime = capabilities()
    if not runtime['ready']:
        raise ValueError('Produksi cerita menunggu renderer dan kapasitas lokal.')
    path = api.JOBS_PATH.parent / 'cron_life_stories.json'
    episode = reserve(path, run_id, request.cron_production_day,
                      api.env_int('AUTO_VIRAL_CRON_LIFE_STORY_DAILY_LIMIT', 2), topic_seed, recovery=recovery,
                      catalog_only=not runtime.get('adaptive_model_ready'))
    # Never restart a render or invent a new child for an interrupted reservation.
    if episode.get('status') != 'reserved':
        raise ValueError('Episode sudah memiliki percobaan; gunakan checkpoint yang sama')
    update(path, run_id, status='generating')
    api.update_auto_viral_run(run_id, progress_stage='story_writing', message='Menyusun cerita kehidupan orisinal RYUUNDY')
    state = read(path)
    try:
        title, script, narration = author(episode['topic'], run_id, list(state['episodes'].values())[-30:])
    except (OSError, ValueError, TypeError):
        update(path, run_id, status='planning_failed')
        raise
    api.ensure_auto_viral_campaign_not_cancelled(run_id)
    update(path, run_id, status='script_ready', title=title, narration=narration,
           script_sha256=hashlib.sha256(script.encode()).hexdigest())
    job_request = api.ClipJobRequest(clip_mode='long_animate', script_text=script, top=1,
        compilation_target_seconds=45,
        min_duration=MIN_SECONDS, max_duration=MAX_SECONDS, story_aspect_ratio='9:16',
        scheduled_original_story=True, scheduled_theme_key=request.cron_theme_key if topic_seed else THEME,
        scheduled_editorial_context={'series': SERIES, 'run_id': run_id, 'title': title,
                                     'monthly_niche_id': request.cron_monthly_niche_id, 'recovery': recovery,
                                     'local_production': True},
        cron_daily_lane='private_short' if recovery else 'scheduled_short',
        cron_production_day=request.cron_production_day,
        creator_perspective=BRIEF, provider_rights_evidence=RIGHTS, confirm_long_animate_rights=True,
        auto_upload_youtube=False, require_creative_commons=False, required_hashtags=['CeritaKehidupan', 'LangkahKecil', 'ShortsIndonesia'],
        ai_enabled=False, ai_base_url='', ai_model='', ai_api_key='')
    job = api.queue_auto_viral_clip_job(job_request)
    update(path, run_id, status='rendering', job_id=job.id)
    item = dict(job_id=job.id, job_status='queued', status='clipping', title=title, original_story=True)
    api.update_auto_viral_run(run_id, processed=[item])
    api.run_clip_job_with_campaign_progress(job.id, run_id, 1, 1)
    with api.jobs_lock:
        finished = api.jobs.get(job.id)
    if finished is None or finished.status != 'completed' or not finished.clips:
        update(path, run_id, status='render_failed')
        raise ValueError('Produksi cerita gagal; percobaan disimpan tanpa render ulang otomatis')
    item.update(job_status='completed', clip_count=len(finished.clips), status='clipped')
    update(path, run_id, status='rendered')
    api.update_auto_viral_run(run_id, processed=[item], clipping_finished_at=api.now_iso())
    api.ensure_auto_viral_campaign_not_cancelled(run_id)
    if request.auto_upload_youtube or request.auto_upload_tiktok:
        processed = api.upload_auto_viral_processed_jobs(run_id, request, [item])
    else:
        processed = [item]
    update(path, run_id, status='processed')
    api.update_auto_viral_run(run_id, processed=processed, status='completed', finished_at=api.now_iso(),
        progress_percent=100, progress_stage='completed', message='Episode cerita cron selesai diproses; status upload mengikuti bukti platform')
