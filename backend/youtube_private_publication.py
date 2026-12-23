"""Publish explicitly approved original Shorts using their existing YouTube IDs."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, Field, StrictBool

import channel_safety
from failed_upload_cleanup import write_json


VERSION = 1
ZONE = ZoneInfo("Asia/Jakarta")
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
SLOTS = (12, 19)
INTERVAL = 300
MIN_LEAD = timedelta(minutes=30)
NATIVE_WINDOW = timedelta(days=1)
MISSED = timedelta(minutes=15)
STUDIO_REVIEW_AGE = timedelta(days=1)
OAUTH_FIELDS = ("YOUTUBE_PUBLISH_CLIENT_ID", "YOUTUBE_PUBLISH_CLIENT_SECRET", "YOUTUBE_PUBLISH_REFRESH_TOKEN")
STATUS_FIELDS = ("license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")


def parse(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value)
        return stamp if stamp.tzinfo is not None else None
    except ValueError:
        return None


def utcnow():
    return datetime.now(timezone.utc)


def oauth_ready():
    return all(os.environ.get(name, "").strip() for name in OAUTH_FIELDS)


def enabled():
    return os.environ.get("YOUTUBE_PRIVATE_PUBLICATION_ENABLED", "false").strip().casefold() in {"1", "true", "yes", "on"}


def gate_reason():
    if reason := channel_safety.youtube_upload_pause_reason():
        return reason
    if reason := channel_safety.upload_resume_block_reason():
        return reason
    if channel_safety.emergency_stop_active() or channel_safety.strike_guard_configured():
        return "Publikasi otomatis ditahan sampai guard strike dibuka setelah verifikasi Studio."
    if not enabled():
        return "Publikasi otomatis dijeda."
    pause_value = os.environ.get("YOUTUBE_PUBLIC_PAUSE_UNTIL", "").strip()
    deadline = channel_safety.public_pause_until()
    if pause_value and (deadline is None or utcnow() < deadline):
        return "Jeda publikasi YouTube masih berlaku atau waktunya perlu diperiksa."
    return ""


class DataAPI:
    def __init__(self, channel_id):
        values = [os.environ.get(name, "").strip() for name in OAUTH_FIELDS]
        if not all(values):
            raise RuntimeError("OAuth YouTube Data API untuk penjadwalan belum tersedia.")
        payload = urlencode(dict(zip(("client_id", "client_secret", "refresh_token"), values)))
        request = Request("https://oauth2.googleapis.com/token",
                          data=(payload + "&grant_type=refresh_token").encode(),
                          headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urlopen(request, timeout=12) as response:
            self.token = json.load(response).get("access_token")
        if not self.token:
            raise RuntimeError("Kredensial publikasi YouTube belum terverifikasi.")
        result = self.call("channels", part="contentDetails", mine="true")
        matches = result.get("items") or []
        if len(matches) != 1 or matches[0].get("id") != channel_id:
            raise ValueError("OAuth terhubung ke channel yang berbeda.")
        self.channel_id = channel_id
        self.uploads = matches[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")

    def call(self, resource, *, body=None, etag=None, **params):
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        if etag:
            headers["If-Match"] = etag
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(f"https://www.googleapis.com/youtube/v3/{resource}?{urlencode(params)}",
                          data=json.dumps(body).encode() if body is not None else None,
                          headers=headers, method="PUT" if body is not None else "GET")
        with urlopen(request, timeout=12) as response:
            return json.load(response)

    def video(self, identity):
        result = self.call("videos", part="status,snippet,contentDetails", id=identity)
        rows = result.get("items") or []
        if not rows:
            return None
        if len(rows) != 1 or rows[0].get("id") != identity or rows[0].get("snippet", {}).get("channelId") != self.channel_id:
            raise ValueError("ID video atau channel remote berbeda.")
        return rows[0]

    def inventory(self):
        if not self.uploads:
            raise RuntimeError("Inventaris channel belum tersedia.")
        token = ""
        seen_pages = set()
        while token not in seen_pages:
            seen_pages.add(token)
            params = {"part": "contentDetails", "playlistId": self.uploads, "maxResults": 50}
            if token:
                params["pageToken"] = token
            page = self.call("playlistItems", **params)
            entries = page.get("items")
            if not isinstance(entries, list):
                raise RuntimeError("Data inventaris YouTube tidak lengkap.")
            ids = [row.get("contentDetails", {}).get("videoId") for row in entries]
            if any(not isinstance(key, str) or not VIDEO_ID.fullmatch(key) for key in ids):
                raise RuntimeError("ID inventaris YouTube belum dapat divalidasi.")
            if ids:
                batch = self.call("videos", part="status,snippet,contentDetails", id=",".join(ids))
                videos = batch.get("items")
                if not isinstance(videos, list) or any(
                    row.get("id") not in ids or row.get("snippet", {}).get("channelId") != self.channel_id
                    for row in videos
                ):
                    raise RuntimeError("Identitas inventaris YouTube berbeda dari channel target.")
                # YouTube may omit deleted or inaccessible items. Treat omitted IDs as
                # unknown in the audit and never use them as publication candidates.
                by_id = {row["id"]: row for row in videos}
                yield from (by_id.get(key, {"id": key}) for key in ids)
            token = page.get("nextPageToken")
            if not token:
                return
        raise RuntimeError("Halaman inventaris YouTube berulang.")

    def change(self, video, *, publish_at=None, public=False):
        status = video["status"]
        if (status.get("privacyStatus") != "private"
                or any(key not in status for key in ("license", "embeddable", "publicStatsViewable"))
                or not video.get("etag")):
            raise ValueError("Status video belum lengkap untuk perubahan yang aman.")
        replacement = {key: status[key] for key in STATUS_FIELDS if key in status}
        replacement["privacyStatus"] = "public" if public else "private"
        if publish_at is not None:
            if publish_at <= utcnow():
                raise ValueError("Jadwal lampau ditolak agar video tidak terbit sekarang.")
            replacement["publishAt"] = publish_at.isoformat()
        self.call("videos", part="status", body={"id": video["id"], "status": replacement}, etag=video["etag"])
        return self.video(video["id"])


def review_key(video):
    status = video.get("status", {})
    snippet = video.get("snippet", {})
    details = video.get("contentDetails", {})
    facts = {
        "id": video["id"],
        "details": {k: details.get(k) for k in ("duration", "regionRestriction", "contentRating")},
        "snippet": {k: snippet.get(k) for k in ("title", "description", "tags", "categoryId", "defaultLanguage")},
        "audience": {key: status[key] for key in STATUS_FIELDS if key in status},
    }
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def remote_issue(video):
    if not video:
        return "Video tidak tersedia untuk diverifikasi di akun pemilik."
    status = video.get("status", {})
    if status.get("uploadStatus") != "processed" or status.get("rejectionReason") or status.get("failureReason"):
        return "Pemrosesan atau status kelayakan video belum bersih."
    if status.get("privacyStatus") not in {"private", "public"}:
        return "Visibilitas diubah di luar antrean. Perlu persetujuan lagi."
    return ""


def format_issue(video):
    duration = video.get("contentDetails", {}).get("duration", "")
    match = re.fullmatch(r"PT(?:(\d+)M)?(?:(\d+)S)?", duration)
    seconds = 60 * int(match[1] or 0) + int(match[2] or 0) if match else 0
    if not 0 < seconds <= 180:
        return "Antrean ini khusus Short berdurasi maksimal tiga menit."
    return ""


def slots_after(current, occupied):
    """Reserve exact slots and count existing publications on the Jakarta day."""
    current = current.astimezone(ZONE)
    times = [when.astimezone(ZONE) for when in occupied]
    counts = Counter(when.date() for when in times)
    used = {when.replace(second=0, microsecond=0) for when in times}
    first = current + MIN_LEAD
    for offset in range(366):
        day = first.date() + timedelta(days=offset)
        for hour in SLOTS:
            candidate = datetime(day.year, day.month, day.day, hour, tzinfo=ZONE)
            if candidate >= first and counts[day] < len(SLOTS) and candidate not in used:
                counts[day] += 1
                yield candidate


class Approval(BaseModel):
    original_confirmed: StrictBool
    quality_confirmed: StrictBool
    studio_checks_clear: StrictBool
    channel_status_checked: StrictBool
    previously_public: StrictBool
    evidence_reference: str = Field(min_length=8, max_length=500)
    review_key: str = Field(pattern=r"^[a-f0-9]{64}$")


class ChannelReview(BaseModel):
    studio_checked: StrictBool
    evidence_reference: str = Field(min_length=8, max_length=500)


class Queue:
    def __init__(self, path, *, client, local_hold, local_reservations, notify=None, local_stages=None,
                 copyright_hold=None):
        self.path = Path(path)
        self.client = client
        self.local_hold = local_hold
        self.copyright_hold = copyright_hold or (lambda _: False)
        self.local_reservations = local_reservations
        self.notify = notify
        self.wakeup = threading.Event()
        self.stop = threading.Event()
        self.thread = None
        self.last_error = ""
        self.last_checked_at = None
        self.loop_errors = 0
        self.local_stages = local_stages

    def read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("videos"), dict):
            raise ValueError("Ledger publikasi tidak terbaca. Antrean ditahan.")
        rows = data["videos"]
        if any(not VIDEO_ID.fullmatch(key) or not isinstance(row, dict) or row.get("id") != key
               for key, row in rows.items()):
            raise ValueError("Identitas ledger publikasi tidak valid.")
        return rows

    def save(self, rows):
        write_json(self.path, {"version": VERSION, "videos": rows})

    @property
    def studio_review_path(self):
        return self.path.with_suffix(".studio-review.json")

    def studio_deadline(self):
        try:
            review = json.loads(self.studio_review_path.read_text(encoding="utf-8"))
            checked = parse(review.get("checked_at"))
        except (OSError, ValueError, AttributeError):
            return None
        if review.get("strike_identity") == [channel_safety.strike_count(), channel_safety.strike_date()] and checked:
            return checked + STUDIO_REVIEW_AGE
        return None

    def save_studio_review(self, reference):
        checked = utcnow()
        write_json(self.studio_review_path, {"checked_at": checked.isoformat(), "evidence_reference": reference,
                   "strike_identity": [channel_safety.strike_count(), channel_safety.strike_date()]})
        self.wakeup.set()
        return {"verified_until": (checked + STUDIO_REVIEW_AGE).isoformat()}

    def verify_channel(self, review):
        if not review.studio_checked or len(review.evidence_reference.strip()) < 8:
            raise ValueError("Selesaikan pemeriksaan channel di Studio terlebih dahulu.")
        with self.lock():
            self.client()  # Confirm the authorized OAuth account belongs to this channel.
            return self.save_studio_review(review.evidence_reference.strip())

    def pause(self, now):
        if reason := gate_reason():
            return reason
        deadline = self.studio_deadline()
        if deadline is None or now >= deadline:
            return "Status channel di Studio perlu diverifikasi kembali."
        return ""

    @contextmanager
    def lock(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.with_suffix(".lock").open("a") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("Antrean sedang diperiksa. Coba lagi sesaat.") from exc
            yield

    def inspect(self, identity):
        video = self.client().video(identity)
        reason = self.local_hold(identity) or remote_issue(video)
        if not reason:
            reason = format_issue(video)
        return {
            "id": identity, "title": (video or {}).get("snippet", {}).get("title", ""),
            "state": "BLOCKED" if reason else "UPLOADED_PRIVATE",
            "reason": reason, "review_key": review_key(video) if video and not reason else "",
            "privacy": (video or {}).get("status", {}).get("privacyStatus"),
            "scheduled_at": (video or {}).get("status", {}).get("publishAt"),
        }

    def approve(self, identity, approval):
        if len(approval.evidence_reference.strip()) < 8 or not all((approval.original_confirmed, approval.quality_confirmed,
                    approval.studio_checks_clear, approval.channel_status_checked)):
            raise ValueError("Persetujuan perlu mencakup hak aset, QC, YouTube Checks, dan status channel.")
        with self.lock():
            rows = self.read()
            existing = rows.get(identity)
            if existing and existing["state"] not in {"BLOCKED"}:
                return self.public_row(existing)
            draft = self.inspect(identity)
            if draft["reason"] or draft["privacy"] != "private":
                raise ValueError(draft["reason"] or "Persetujuan publikasi memerlukan video Private.")
            if draft["review_key"] != approval.review_key:
                raise ValueError("Metadata video berubah setelah diperiksa. Cek kembali di Studio.")
            rows[identity] = row = {
                "id": identity, "title": draft["title"], "state": "APPROVED",
                "approved_at": utcnow().isoformat(), "review_key": approval.review_key,
                "evidence_reference": approval.evidence_reference.strip(),
                "previously_public": approval.previously_public,
                "strike_identity": [channel_safety.strike_count(), channel_safety.strike_date()],
            }
            self.save(rows)
            self.save_studio_review(row["evidence_reference"])
        self.wakeup.set()
        return self.public_row(row)

    def audit(self):
        records = self.read()
        result = []
        for video in self.client().inventory():
            identity = video["id"]
            remote = video.get("status", {})
            if remote.get("privacyStatus") in {"public", "unlisted"}:
                continue
            row = records.get(identity)
            reason = self.local_hold(identity) or remote_issue(video)
            if not reason:
                reason = format_issue(video)
            result.append({
                "id": identity, "title": video.get("snippet", {}).get("title", ""),
                "state": row["state"] if row else (
                    "BLOCKED" if reason else "SCHEDULED" if remote.get("publishAt") else "COPYRIGHT_REVIEW"),
                "reason": reason or (row or {}).get("reason", ""),
                "scheduled_at": remote.get("publishAt") or (row or {}).get("scheduled_at"),
            })
        return {"counts": dict(Counter(row["state"] for row in result)), "videos": result}

    @staticmethod
    def public_row(row):
        return {key: value for key, value in row.items() if key not in {"review_key", "evidence_reference", "strike_identity"}}

    def reserve(self, rows, inventory, now, local_times):
        # Key by remote identity before counting. ClipForge and YouTube can
        # both carry the same reservation during reconciliation.
        times = dict(local_times)
        for video in inventory:
            status = video.get("status", {})
            remote_time = parse(status.get("publishAt"))
            if status.get("privacyStatus") == "public":
                remote_time = remote_time or parse(video.get("snippet", {}).get("publishedAt"))
            if remote_time:
                times[video["id"]] = remote_time
        for row in rows.values():
            when = parse(row.get("scheduled_at"))
            if when and row["state"] not in {"BLOCKED", "PUBLISHED"}:
                times[row["id"]] = when
        free = slots_after(now, times.values())
        remote = {video["id"]: video for video in inventory}
        for row in sorted(rows.values(), key=lambda item: item["approved_at"]):
            if row["state"] != "APPROVED" or row.get("scheduled_at") or self.review_block(row):
                continue
            video = remote.get(row["id"])
            issue = remote_issue(video) or format_issue(video)
            if issue or review_key(video) != row["review_key"]:
                row.update(state="BLOCKED", reason=issue or "Bukti persetujuan berbeda dari video remote.")
                continue
            if video["status"].get("privacyStatus") == "public":
                row.update(state="PUBLISHED", published_at=now.isoformat(), public_verified=True)
                continue
            existing = parse(video["status"].get("publishAt"))
            slot = existing or next(free, None)
            if slot is not None:
                row.update(state="SCHEDULED", scheduled_at=slot.isoformat(),
                           native_confirmed=bool(existing), external_native=bool(existing), reason="")

    def review_block(self, row):
        if issue := self.local_hold(row["id"]):
            return issue
        recorded = row.get("strike_identity")
        count = channel_safety.strike_count()
        if (not isinstance(recorded, list) or len(recorded) != 2 or type(recorded[0]) is not int
                or count > recorded[0] or (count > 0 and channel_safety.strike_date() != recorded[1])):
            return "Status teguran berubah setelah persetujuan. Cek kembali di Studio."
        return ""

    def reconcile(self, rows, client, row, video, now, hold):
        issue = self.review_block(row)
        expected = parse(row.get("scheduled_at"))
        status = (video or {}).get("status", {})
        remote_at = parse(status.get("publishAt"))
        external_schedule = row.get("external_native") or remote_at != expected
        if remote_at and (external_schedule or issue or hold):
            if not self.copyright_hold(row["id"]):
                row.update(state="SCHEDULED", scheduled_at=remote_at.isoformat(), native_confirmed=True,
                           external_native=bool(external_schedule), reason=issue or hold)
                return
            expected = remote_at
        if issue or hold:
            # Cancel a saved schedule only for an exact, verified incident ID.
            if remote_at and expected == remote_at and status.get("privacyStatus") == "private":
                if issue := remote_issue(video):
                    raise ValueError(issue)
                verified = client.change(video)
                if not verified or verified["status"].get("privacyStatus") != "private" or verified["status"].get("publishAt"):
                    raise RuntimeError("Pembatalan jadwal belum terverifikasi.")
            if self.review_block(row):
                row.update(state="BLOCKED", reason=self.review_block(row), scheduled_at=None)
            else:
                row.update(state="SCHEDULED" if expected else "APPROVED",
                           reason=hold, native_confirmed=False, external_native=False, write_intent=None)
            return
        if issue := remote_issue(video) or format_issue(video):
            row.update(state="BLOCKED", reason=issue)
            return
        if review_key(video) != row["review_key"]:
            # A changed title, duration or audience invalidates our approval.
            if remote_at and remote_at == expected and status.get("privacyStatus") == "private":
                verified = client.change(video)
                if not verified or verified["status"].get("privacyStatus") != "private" or verified["status"].get("publishAt"):
                    raise RuntimeError("Pembatalan jadwal setelah perubahan metadata belum terverifikasi.")
            row.update(state="BLOCKED", reason="Metadata video berubah setelah persetujuan.")
            return
        if status.get("privacyStatus") == "public":
            row.update(state="PUBLISHED", published_at=now.isoformat(), public_verified=True, reason="")
            return
        if row.get("write_intent") == "public":
            row.update(state="BLOCKED", reason="Hasil perubahan Public belum pasti. Cocokkan video di Studio.")
            return
        if row.get("native_confirmed") and not remote_at:
            row.update(state="BLOCKED", reason="Jadwal YouTube sudah dilepas. Perlu pencocokan sebelum menjadwalkan ulang.")
            return
        if expected is None:
            row.update(state="APPROVED")
            return
        if now >= expected + MISSED:
            if remote_at:
                verified = client.change(video)
                if not verified or verified["status"].get("privacyStatus") != "private" or verified["status"].get("publishAt"):
                    raise RuntimeError("Slot lama belum bisa dilepas dengan aman.")
            row.update(state="APPROVED", scheduled_at=None, native_confirmed=False,
                       external_native=False, write_intent=None,
                       reason="Slot lewat. Menunggu slot kosong berikutnya.")
            return
        if remote_at:
            row.update(state="SCHEDULED", native_confirmed=True, write_intent=None, reason="")
            return
        public = row["previously_public"] and now >= expected
        deadline = self.studio_deadline()
        native = (not row["previously_public"] and MIN_LEAD <= expected - now <= NATIVE_WINDOW
                  and deadline is not None and expected < deadline)
        if not (public or native):
            row["state"] = "SCHEDULED"
            return
        if self.pause(now) or self.review_block(row):
            return
        row.update(state="PUBLISHING" if public else "SCHEDULED", write_intent="public" if public else "schedule")
        self.save(rows)
        verified = client.change(video, publish_at=expected if native else None, public=public)
        verified_status = (verified or {}).get("status", {})
        if public and verified_status.get("privacyStatus") == "public":
            row.update(state="PUBLISHED", published_at=now.isoformat(), public_verified=True, write_intent=None, reason="")
        elif native and verified_status.get("privacyStatus") == "private" and parse(verified_status.get("publishAt")) == expected:
            row.update(state="SCHEDULED", native_confirmed=True, write_intent=None, reason="")
        else:
            raise RuntimeError("YouTube belum mengonfirmasi perubahan jadwal.")

    def tick(self, now=None):
        now = now or utcnow()
        with self.lock():
            rows = self.read()
            hold = self.pause(now)
            active = [row for row in rows.values() if row["state"] not in {"PUBLISHED", "BLOCKED"}]
            if not active:
                return
            if hold and not any(row.get("native_confirmed") or row.get("write_intent") for row in active):
                self.last_error = hold
                return
            client = self.client()
            if not hold and any(row["state"] == "APPROVED" and not row.get("scheduled_at") for row in active):
                self.reserve(rows, client.inventory(), now, self.local_reservations())
                self.save(rows)
            for row in active:
                if row["state"] in {"PUBLISHED", "BLOCKED"}:
                    continue
                retry_at = parse(row.get("retry_at"))
                if retry_at and now < retry_at and not hold:
                    continue
                expected = parse(row.get("scheduled_at"))
                if not hold and expected and expected - now > NATIVE_WINDOW and not row.get("native_confirmed"):
                    continue
                try:
                    self.reconcile(rows, client, row, client.video(row["id"]), now, hold)
                    row.update(attempts=0, retry_at=None)
                except (OSError, ValueError, RuntimeError) as exc:
                    attempt = row.get("attempts", 0) + 1
                    if isinstance(exc, HTTPError) and exc.code in {412, 403}:
                        ambiguous = exc.code == 412 or row.get("write_intent") == "public"
                        if ambiguous and not hold:
                            row.update(state="BLOCKED", reason="YouTube menolak perubahan atau statusnya berubah.")
                            self.save(rows)
                            continue
                    row.update(state="FAILED", attempts=attempt,
                               retry_at=(now + timedelta(minutes=min(360, 5 * 2 ** min(attempt - 1, 7)))).isoformat(),
                               reason=f"Status remote belum terverifikasi ({type(exc).__name__}).")
                self.save(rows)
            for row in rows.values():
                if row.get("state") == "PUBLISHED" and not row.get("notified") and self.notify:
                    row["notified"] = True
                    self.save(rows)
                    try:
                        self.notify(f"Publikasi Short terverifikasi di YouTube. https://www.youtube.com/watch?v={row['id']}")
                    except (OSError, ValueError):
                        pass
            self.last_error = hold
            self.last_checked_at = now.isoformat()

    def loop(self):
        while not self.stop.is_set():
            try:
                self.tick()
                self.loop_errors = 0
            except Exception as exc:
                self.last_error = f"Antrean ditahan ({type(exc).__name__})."
                self.loop_errors += 1
            self.wakeup.wait(min(3600, INTERVAL * 2 ** min(self.loop_errors, 4)))
            self.wakeup.clear()

    def start(self):
        if not self.thread or not self.thread.is_alive():
            self.thread = threading.Thread(target=self.loop, name="youtube-private-publication", daemon=True)
            self.thread.start()

    def state(self):
        deadline = self.studio_deadline()
        videos = self.read()
        return {"version": VERSION, "worker_running": bool(self.thread and self.thread.is_alive()),
                "oauth_configured": oauth_ready(), "gate": self.pause(utcnow()), "last_error": self.last_error,
                "studio_verified_until": deadline.isoformat() if deadline else None,
                "last_checked_at": self.last_checked_at, "interval_seconds": INTERVAL,
                "slots_wib": [f"{hour:02}:00" for hour in SLOTS],
                "intake": self.local_stages(videos) if self.local_stages else {},
                "videos": [self.public_row(row) for row in videos.values()]}

    def reserved_times(self):
        return {when for row in self.read().values()
                if row["state"] not in {"BLOCKED", "PUBLISHED"}
                and (when := parse(row.get("scheduled_at"))) is not None}


def install(app, api):
    def local_hold(identity):
        if identity in api.strike_guard_hold_video_ids():
            return "Video berada dalam daftar hold hak cipta operator."
        with api.youtube_uploads_lock:
            records = [row for row in api.youtube_uploads.values() if api.youtube_upload_demotion_video_id(row) == identity]
        for row in records:
            if (row.attention_archived_at or row.office_decision == "no" or api.youtube_upload_was_claimed(row)
                    or api.upload_attention.youtube_remote_recovery_stopped(row.model_dump())):
                return "Video memiliki klaim, takedown, atau penahanan operator."
            if row.source_video_url:
                return "Antrean ini khusus video orisinal tanpa rekaman sumber pihak ketiga."
        with api.jobs_lock:
            if any((job := api.jobs.get(row.source_job_id)) and (job.request.url or job.source_url)
                   for row in records):
                return "Riwayat produksi menautkan video ini ke sumber pihak ketiga."
        return ""

    def local_reservations():
        return {row["identity"]: row["when"] for row in api.youtube_publication_inventory()}

    def local_stages(managed):
        with api.youtube_uploads_lock:
            uploads = list(api.youtube_uploads.values())
        counts = Counter()
        for row in uploads:
            if row.dry_run or row.attention_archived_at or api.youtube_upload_is_long_form(row):
                continue
            identity = api.youtube_upload_demotion_video_id(row)
            if identity in managed:
                continue
            if row.status == "awaiting_approval":
                counts["QUALITY_REVIEW"] += 1
            elif identity and row.upload_confirmed and row.visibility == "private" and row.status == "completed":
                counts["UPLOADED_PRIVATE"] += 1
            elif row.status == "queued" and not identity:
                counts["DRAFT"] += 1
        return dict(counts)

    worker = Queue(api.JOBS_PATH.parent / "youtube_private_publication.json",
                   client=lambda: DataAPI(api.office_youtube_channel_id()),
                   local_hold=local_hold, local_reservations=local_reservations,
                   copyright_hold=lambda identity: identity in api.strike_guard_hold_video_ids(incident_verified=True),
                   notify=lambda message: api.send_telegram_alert(message, owner_only=True),
                   local_stages=local_stages)

    @app.get("/api/youtube/private-publication")
    def status():
        try:
            return worker.state()
        except (OSError, ValueError) as exc:
            raise HTTPException(409, "Ledger publikasi belum dapat diperiksa.") from exc

    @app.get("/api/youtube/private-publication/videos/{identity}")
    def inspect(identity: str):
        if not VIDEO_ID.fullmatch(identity):
            raise HTTPException(422, "Masukkan ID video YouTube yang tepat.")
        try:
            return worker.inspect(identity)
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(409, "Identitas remote belum terverifikasi. Periksa OAuth dan channel target.") from exc

    @app.get("/api/youtube/private-publication/audit")
    def audit():
        try:
            return worker.audit()
        except (OSError, ValueError, RuntimeError) as exc:
            raise HTTPException(409, "Katalog Private belum dapat diperiksa melalui OAuth YouTube.") from exc

    @app.post("/api/youtube/private-publication/channel-review")
    def channel_review(request: ChannelReview):
        try:
            return worker.verify_channel(request)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (OSError, RuntimeError) as exc:
            raise HTTPException(409, "Channel target belum terverifikasi melalui OAuth YouTube.") from exc

    @app.post("/api/youtube/private-publication/videos/{identity}/approve")
    def approve(identity: str, request: Approval):
        if not VIDEO_ID.fullmatch(identity):
            raise HTTPException(422, "Masukkan ID video YouTube yang tepat.")
        try:
            return worker.approve(identity, request)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (OSError, RuntimeError) as exc:
            raise HTTPException(409, "Identitas remote belum terverifikasi. Periksa OAuth dan channel target.") from exc

    @app.on_event("startup")
    def startup():
        worker.start()

    @app.on_event("shutdown")
    def shutdown():
        worker.stop.set()
        worker.wakeup.set()

    return worker
