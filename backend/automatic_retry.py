"""Conservative retries for proven pre-submission failures, never unknown posts."""
from __future__ import annotations
import re
from tiktok_dialogs import is_cancel_upload_confirmation

MAX_RETRIES = 3
BACKOFF_SECONDS = (60, 180, 600)
TIKTOK_TRANSIENT_NETWORK_ERRORS = (
    'ERR_ADDRESS_UNREACHABLE', 'ERR_INTERNET_DISCONNECTED', 'ERR_NETWORK_CHANGED',
    'ERR_CONNECTION_RESET', 'ERR_CONNECTION_CLOSED', 'ERR_CONNECTION_TIMED_OUT',
    'ERR_TIMED_OUT', 'ERR_NAME_NOT_RESOLVED',
)


def tiktok_profile_network_failure(error, logs):
    """The initial account check navigates here before any file selection."""
    match = re.fullmatch(
        r'TikTok tidak dapat dibuka: Page\.goto: net::(' +
        '|'.join(TIKTOK_TRANSIENT_NETWORK_ERRORS) +
        r') at https://www\.tiktok\.com/@[A-Za-z0-9_.]+', str(error or ''))
    file_markers = ('Video dipilih:', 'DRAFT_FILE_RECOVERED:', 'CDP_FILE_TRANSFER_',
                    'DRAFT_RESUME_ONLY:')
    return bool(match and not any(str(line).startswith(file_markers) for line in logs))

TIKTOK_BROWSER_UNAVAILABLE = (
    'Chrome TikTok belum tersedia. Sesi login tersimpan dipertahankan; '
    'menunggu koneksi browser pulih. File belum dipilih dan Post belum dikirim.'
)

TIKTOK_DRAFT_IDENTITY_CONFLICT = (
    'TikTok memulihkan draft yang belum dapat dicocokkan dengan file job ini. '
    'Draft tidak dibuang dan upload baru tidak dimulai; periksa editor TikTok agar tidak duplikat.'
)


def tiktok_submission_possible(logs, *, started=False, accepted=False):
    if started or accepted:
        return True
    return any((str(line).startswith('POST_') and not str(line).startswith('POST_BASELINE_'))
        or str(line).startswith(('UPLOAD_CONFIRMED:', 'VIDEO_URL:'))
        or 'tombol post diklik' in str(line).casefold() for line in logs)


def tiktok_account_mismatch(error):
    return re.fullmatch(
        r'Akun browser aktif @([A-Za-z0-9._]+) bukan akun target @([A-Za-z0-9._]+)'
        r'(?: \([^\n()]+\))?\. Upload dihentikan sebelum file dipilih\.', str(error or ''))


def tiktok_rename_before_file(error, logs):
    mismatch = tiktok_account_mismatch(error)
    return bool(mismatch and not any(str(line).startswith((
        'Video dipilih:', 'DRAFT_FILE_RECOVERED:', 'CDP_FILE_TRANSFER_', 'DRAFT_RESUME_ONLY:'
    )) for line in logs))


def tiktok_target_rename_updates(row, previous, target):
    """Only an operator-configured rename may repair a proven pre-file attempt."""
    previous, target = previous.casefold().lstrip('@'), target.casefold().lstrip('@')
    mismatch = tiktok_account_mismatch(row.get('error'))
    logs = row.get('logs') or []
    if (not previous or not target or previous == target
            or row.get('target_handle', '').casefold().lstrip('@') != previous
            or row.get('status') != 'failed' or row.get('dry_run') or row.get('attention_archived_at')
            or row.get('profile_url') or row.get('upload_confirmed') or row.get('resume_existing_draft_only')
            or tiktok_submission_possible(logs, started=row.get('submission_started'), accepted=row.get('submission_accepted'))
            or not tiktok_rename_before_file(row.get('error'), logs)
            or (mismatch[1].casefold(), mismatch[2].casefold()) != (target, previous)):
        return {}
    return dict(target_handle=target, logs=[*logs, f'TARGET_HANDLE_RENAMED:@{previous}->@{target}'][-160:])


def tiktok_retry_reason(error, logs, *, started=False, accepted=False):
    if tiktok_submission_possible(logs,started=started,accepted=accepted):
        return ''
    if error == TIKTOK_BROWSER_UNAVAILABLE:
        return 'browser_connection_before_post'
    mismatch = tiktok_account_mismatch(error)
    if (tiktok_rename_before_file(error, logs) and
            f'TARGET_HANDLE_RENAMED:@{mismatch[2].casefold()}->@{mismatch[1].casefold()}' in logs):
        return 'account_renamed_before_file'
    message=str(error or '').casefold()
    if any(word in message for word in ('captcha','wrong_account','akun browser bukan','content safety',
            'copyright','hak cipta','content id','community guideline','pelanggaran','batas harian',
            'daily limit','login ulang','belum login','session tidak valid')):
        return ''
    if tiktok_profile_network_failure(error, logs):
        return 'profile_network_before_file'
    if 'kolom caption tiktok' in message and 'belum diposting' in message:
        return 'caption_not_ready'
    if 'kolom caption tiktok tidak ditemukan setelah video dipilih' in message:
        return 'caption_editor_not_ready'
    if 'caption tiktok tidak dapat menggantikan judul otomatis' in message and 'video tidak diposting' in message:
        return 'caption_replacement_not_ready'
    if ('transfer file cdp tiktok gagal sebelum posting' in message
            or ('tidak dapat menerima file video' in message and 'tidak ada posting yang dibuat' in message)):
        return 'file_transfer_before_post'
    if 'tombol post tiktok' in message and ('video tidak diterbitkan' in message or 'belum diposting' in message):
        return 'post_button_not_ready'
    if 'input upload tiktok tidak ditemukan' in message:
        return 'upload_form_not_ready'
    if 'daftar posting tiktok belum siap diverifikasi' in message and 'file belum dipilih' in message:
        return 'post_baseline_not_ready'
    if 'draft tiktok belum dapat dibuang' in message and 'belum diposting' in message:
        return 'draft_discard_not_ready'
    prefix = 'dialog tiktok menghalangi form upload: '
    suffix = '. video belum diposting.'
    if message.startswith(prefix) and message.endswith(suffix):
        if is_cancel_upload_confirmation(message[len(prefix):-len(suffix)]):
            return 'upload_cancel_dialog_before_post'
    if ('kontrol privasi tiktok' in message or 'pilihan privasi tiktok' in message) and 'belum diposting' in message:
        return 'privacy_control_not_ready'
    if 'pengaturan privasi tiktok belum selesai' in message and 'post belum dikirim' in message:
        return 'privacy_control_not_ready'
    if ('pilihan only you/' in message or 'pilihan everyone/' in message) and 'upload tidak diterbitkan' in message:
        return 'privacy_control_not_ready'
    if 'locator.inner_text' in message and 'timeout' in message:
        if any('button:has-text' in str(line).casefold() and any(
                label in str(line).casefold() for label in ('everyone','only you','semua orang','hanya anda'))
                for line in logs):
            return 'privacy_control_not_ready'
    if 'kontrol tiktok tidak dapat diklik' in message and 'belum diposting' in message:
        # Older workers wrapped the Playwright error. Only an exact privacy
        # picker locator makes that legacy generic control failure retryable.
        if any('button:has-text' in str(line).casefold() and any(
                label in str(line).casefold() for label in ('everyone','only you','semua orang','hanya anda'))
                for line in logs):
            return 'privacy_control_not_ready'
    if 'identitas akun' in message and 'halaman profil belum selesai' in message:
        return 'identity_still_loading'
    if 'connect_over_cdp' in message and any(word in message for word in ('timeout','econnrefused','connection refused')):
        return 'browser_connection_before_post'
    return ''


def retry_count(upload):
    # Migrate the older one-shot caption reservation without resetting budget.
    return max(upload.auto_retry_count, int('CAPTION_READY_RETRY_ONCE' in upload.logs))


def tiktok_verified_session_recovery_reason(error, logs, *, started=False, accepted=False):
    """An old isolated-browser rejection is recoverable only after live validation."""
    if tiktok_submission_possible(logs, started=started, accepted=accepted):
        return ''
    profile_failure = re.fullmatch(
        r'TikTok tidak dapat dibuka: Page\.goto: net::ERR_HTTP_RESPONSE_CODE_FAILURE at '
        r'https://www\.tiktok\.com/@([A-Za-z0-9_.]+)', str(error or ''))
    if profile_failure:
        # This navigation runs before the file picker. Require the same
        # previously confirmed account and a fresh session check by the caller;
        # never treat arbitrary network, login or Post failures as retryable.
        expected = 'TARGET_ACCOUNT_CONFIRMED:@' + profile_failure[1].casefold()
        file_evidence = ('Video dipilih:', 'DRAFT_FILE_RECOVERED:', 'CDP_FILE_TRANSFER_')
        if (any(str(line).casefold() == expected.casefold() for line in logs)
                and not any(str(line).startswith(file_evidence) for line in logs)):
            return 'profile_navigation_revalidated_before_file'
        return ''
    if str(error or '') == 'Backend restart saat upload TikTok berlangsung. Periksa TikTok Studio sebelum retry agar tidak membuat posting duplikat.':
        if (any(str(line).startswith('TARGET_ACCOUNT_CONFIRMED:') for line in logs)
                and any(str(line).startswith('POST_BASELINE_VISIBLE_IDS:')
                        and not str(line).endswith('unavailable') for line in logs)):
            return 'restart_before_post_revalidated'
        return ''
    if str(error or '') != 'Sesi TikTok belum login. Klik Login TikTok lalu lanjutkan dengan Google di Chrome.':
        return ''
    if (any(str(line).startswith('TARGET_ACCOUNT_CONFIRMED:') for line in logs)
            and any(str(line).startswith('Storage-state TikTok ditolak;') for line in logs)
            and any(str(line).startswith('Recovery Chrome TikTok belum tersedia:') for line in logs)):
        return 'live_session_revalidated_before_post'
    return ''


def backoff_seconds(count):
    return BACKOFF_SECONDS[min(max(0,count),len(BACKOFF_SECONDS)-1)]
