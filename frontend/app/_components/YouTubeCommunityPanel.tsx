'use client';
import { useCallback, useEffect, useState } from 'react';
import { ArrowUpRight, CalendarClock, ImageIcon, Loader2, Pause, Play } from 'lucide-react';
import { communityImage, communityRequest, type CommunityState } from '../../lib/youtubeCommunity';

const dateLabel = (value: string) => new Date(value).toLocaleString('id-ID', {
  timeZone: 'Asia/Jakarta', dateStyle: 'medium', timeStyle: 'short',
});
const labels: Record<string, string> = {ready:'Siap sesuai jadwal', rendering:'Menyiapkan gambar',
  publishing:'Mengirim posting', published:'Terpublikasi', needs_review:'Perlu pencocokan remote',
  retry_wait:'Menunggu pemeriksaan sesi', rescheduled:'Jadwal diganti'};

export function YouTubeCommunityPanel() {
  const [state, setState] = useState<CommunityState | null>(null);
  const [autoEngagement, setAutoEngagement] = useState(false);
  const [interval, setIntervalDays] = useState<1 | 3>(3);
  const [time, setTime] = useState('07:00');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [remoteUrl, setRemoteUrl] = useState('');
  const load = useCallback(async (initialize = false) => {
    const value = await communityRequest<CommunityState>();
    setState(value);
    if (initialize) {setIntervalDays(value.config.interval_days); setTime(value.config.post_time); setAutoEngagement(value.config.auto_engagement === true);}
  }, []);
  useEffect(() => {
    let alive = true;
    communityRequest<CommunityState>().then(value => {
      if (alive) {setState(value); setIntervalDays(value.config.interval_days); setTime(value.config.post_time); setAutoEngagement(value.config.auto_engagement === true);}
    }).catch(reason => {if (alive) setError(reason.message);});
    const timer = setInterval(() => {void load().catch(() => {});}, 30_000);
    return () => {alive = false; clearInterval(timer);};
  }, [load]);
  async function action(path: string, body: unknown) {
    setBusy(true); setError(''); setNotice('');
    try {
      await communityRequest(path, body);
      await load(true);
      setNotice(path === '/preview' ? 'Gambar dan caption pratinjau sudah siap.' : 'Perubahan tersimpan.');
    } catch (reason) {setError(reason instanceof Error ? reason.message : 'Perubahan belum tersimpan.');}
    finally {setBusy(false);}
  }
  const post = state?.next_post;
  const uncertain = state?.posts.find(row => row.submission_started && !row.upload_confirmed);
  const automationAvailable = state?.engagement_automation?.available === true;
  async function copyComment(text: string) {
    try {await navigator.clipboard.writeText(text);setNotice('Draf komentar disalin. Tempel dan sematkan melalui YouTube.');}
    catch {setError('Belum bisa menyalin. Pilih dan salin teks draf komentar.');}
  }
  return <section className="communityPanel" aria-label="Posting Community YouTube">
    <header className="communityHeading"><CalendarClock size={19}/><div><h3>Community Islami</h3>
      <p>Sahabat Nabi, pesan Al-Qur’an, dan pengingat kebaikan.</p></div></header>
    <div className="communityStatus" role="status">
      <span>{!state ? 'Menunggu koneksi backend' : !state.config.enabled ? 'Dijeda' :
        !state.scheduler_running ? 'Worker belum berjalan' :
        state.catch_up_interval_hours ? 'Jadwal susulan aktif' : 'Jadwal aktif'}</span>
      {state ? <button type="button" className="uiButton" disabled={busy} onClick={() => action('/settings', {
        enabled: !state.config.enabled,
      })}>{state.config.enabled ? <Pause size={13}/> : <Play size={13}/>}{state.config.enabled ? 'Jeda' : 'Aktifkan'}</button> : null}
    </div>
    <form className="communitySettings" onSubmit={event => {event.preventDefault(); void action('/settings', {
      enabled: state?.config.enabled ?? true, interval_days: interval, post_time: time,
      ...(automationAvailable ? {auto_engagement: autoEngagement} : {}),
    });}}>
      <label>Frekuensi<select value={interval} onChange={event => setIntervalDays(Number(event.target.value) as 1 | 3)} disabled={busy || !state}>
        <option value={3}>Setiap 3 hari</option><option value={1}>Setiap hari</option></select></label>
      <label>Waktu WIB<input type="time" value={time} required disabled={busy || !state} onChange={event => setTime(event.target.value)}/></label>
      <button className="uiButton" type="submit" disabled={busy || !state}>{busy ? <Loader2 size={14} className="spin"/> : null}Simpan</button>
      {automationAvailable ? <label className="communityEngagementToggle"><input type="checkbox" checked={autoEngagement}
        disabled={busy || state?.engagement_version !== 1} onChange={event => setAutoEngagement(event.target.checked)}/>
        <span>Setelah terbit: like, komentar, dan sematkan otomatis</span></label>
        : <p className="communityNext">{state?.engagement_automation?.reason || 'Interaksi otomatis belum tersedia. Draf komentar dapat disalin dan dipasang melalui YouTube.'}</p>}
    </form>
    {state ? <p className="communityNext">Posting berikutnya <strong>{dateLabel(state.next_attempt_at || state.next_due_at)} WIB</strong>
      {state.catch_up_interval_hours ? <> · Jeda susulan {state.catch_up_interval_hours} jam</> : null}
    </p> : null}
    {post?.image_url ? <div className="communityPreview">
      <a href={communityImage(post.image_url)} target="_blank" rel="noreferrer" aria-label="Lihat gambar posting ukuran penuh">
        {/* The backend serves the original poster and its own small preview. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={communityImage(post.thumbnail_url)} alt={post.title} width={120} height={120}/></a>
      <div><small>{post.content.label} · {labels[post.status] || post.status}</small><h4>{post.title}</h4>
        <a href={post.content.source_url} target="_blank" rel="noreferrer">{post.content.reference} <ArrowUpRight size={12}/></a></div>
      <details><summary>Baca caption posting</summary><p>{post.caption}</p></details>
      {post.engagement?.comment_text ? <details><summary>Draf komentar</summary><p>{post.engagement.comment_text}</p>
        <button type="button" className="uiButton" onClick={() => copyComment(post.engagement!.comment_text)}>Salin komentar</button>
        <small>{automationAvailable && state?.config.auto_engagement ? 'Dikirim setelah publikasi terkonfirmasi.' : 'Tempel dan sematkan pada posting melalui akun channel.'}</small></details> : null}
    </div> : <p className="communityEmpty">Gambar persegi dan caption dengan rujukan akan disiapkan untuk jadwal berikutnya.</p>}
    <div className="communityActions"><button className="uiButton" type="button" disabled={busy || !state}
      onClick={() => action('/preview', {})}><ImageIcon size={14}/>Siapkan pratinjau</button>
      <a href={state?.target_url || 'https://www.youtube.com/@ryuundy88/community'} target="_blank" rel="noreferrer">Buka Community <ArrowUpRight size={13}/></a></div>
    {uncertain ? <form className="communityReconcile" onSubmit={event => {event.preventDefault();
      void action(`/posts/${uncertain.id}/verify`, {post_url: remoteUrl || uncertain.post_url});}}>
      <label>URL posting yang perlu dicocokkan<input type="url" value={remoteUrl || uncertain.post_url} placeholder="https://www.youtube.com/post/…"
        onChange={event => setRemoteUrl(event.target.value)} disabled={busy} required/></label>
      <button className="uiButton" disabled={busy} type="submit">Cocokkan posting</button>
    </form> : null}
    {state?.posts.some(row => row.upload_confirmed) ? <details className="communityHistory"><summary>Riwayat posting</summary><ul>
      {state.posts.filter(row => row.upload_confirmed).slice(0, 5).map(row => <li key={row.id}><a href={row.post_url} target="_blank" rel="noreferrer">{row.title}</a><span title={row.engagement?.last_error}>
        {row.engagement?.status === 'completed' ? 'Terpublikasi · like, komentar & sematan terverifikasi'
          : !automationAvailable || !state.config.auto_engagement ? 'Terpublikasi · interaksi otomatis nonaktif'
          : row.engagement?.last_error ? `Terpublikasi · ${row.engagement.attempts >= 3 || ['needs_review', 'held'].includes(row.engagement.status) ? 'komentar perlu diperiksa' : 'aksi berikutnya tertunda'}`
          : row.engagement ? 'Terpublikasi · menyiapkan like, komentar & sematan' : 'Terpublikasi'}</span>
        {row.engagement?.comment_text ? <details><summary>Draf komentar</summary><p>{row.engagement.comment_text}</p>
          <button type="button" className="uiButton" onClick={() => copyComment(row.engagement!.comment_text)}>Salin komentar</button></details> : null}
        </li>)}
    </ul></details> : null}
    {error ? <p className="communityError" role="alert">{error}</p> : null}
    {notice ? <p role="status" className="communityNotice">{notice}</p> : null}
    {state?.message && !error ? <details className="communityMessage">
      <summary>{/ECONNREFUSED|connect_over_cdp|websocket|timed?\s*out/i.test(state.message)
        ? 'Koneksi browser Community belum tersedia — lihat detail teknis'
        : state.message.split('\n')[0]}</summary>
      <p>{state.message}</p>
    </details> : null}
  </section>;
}
