"use client";
import { useMemo, useRef, useState, type FormEvent } from 'react';
import { CheckCircle2, Clapperboard, Copy, Download, Facebook, Loader2, RefreshCw, ShieldCheck, Upload, ChevronRight, Film, CirclePause, Play, Clock3, LogIn } from 'lucide-react';
import toast from 'react-hot-toast';
import { cancelJob, updateJobClipStatus, uploadVideo } from '../../lib/apiClient';
import { facebookRequest, mediaUrl, type FacebookQC, type FacebookUpload } from '../../lib/facebook';
import { confirmedFacebookUpload, facebookClipKey, facebookUploadIndex, pendingFacebookProductions } from '../../lib/facebookQueue';
import { FacebookAutopilotPanel } from './FacebookAutopilotPanel';
import { useFacebookWorkspace } from './useFacebookWorkspace';

const statusLabel: Record<string,string> = {reserved:'Menyiapkan ide',rendering:'Membuat video',qc:'Pemeriksaan kualitas',qc_wait:'Menunggu QC',ready:'Siap upload',queued:'Menunggu', running:'Diproses', completed:'Selesai', failed:'Gagal', cancelled:'Dibatalkan', needs_review:'Periksa hasil posting'};

export function FacebookWorkspace() {
  const {data,error,refresh}=useFacebookWorkspace();
  const config=data?.config;const session=data?.session||config?.session||{};
  const automatic=data?.autopilot;const uploads=data?.uploads;const productions=data?.productions;
  const [niche, setNiche] = useState('life_story');
  const [sourceMode, setSourceMode] = useState('file');
  const [url, setUrl] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [rights, setRights] = useState('owned');
  const [evidence, setEvidence] = useState('');
  const [perspective, setPerspective] = useState('');
  const [max, setMax] = useState(38);
  const [count, setCount] = useState(1);
  const [busy, setBusy] = useState('');
  const busyRef=useRef(false);
  const [audits, setAudits] = useState<Record<string,FacebookQC>>({});
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [remoteUrls, setRemoteUrls] = useState<Record<string,string>>({});
  const perform = async (key: string, action: () => Promise<unknown>) => {
    if(busyRef.current)return;busyRef.current=true;setBusy(key);
    try {await action(); await refresh();}
    catch (reason) {toast.error(reason instanceof Error ? reason.message : 'Tindakan belum berhasil.');}
    finally {busyRef.current=false;setBusy('');}
  };
  const create = (event: FormEvent) => {
    event.preventDefault();
    if (sourceMode === 'file' && !file) {toast.error('Pilih video terlebih dahulu.'); return;}
    void perform('create', async () => {
      const uploaded = sourceMode === 'file' && file ? await uploadVideo(file) : null;
      await facebookRequest('facebook/jobs', {url: sourceMode === 'url' ? url : '', source_file: uploaded?.source_file || '',
        niche, max_duration:max, top:count, rights, rights_evidence:evidence, creator_perspective:perspective,
        allow_reprocess_source:false});
      toast.success('Produksi Facebook masuk antrean.');
    });
  };
  const selected = config?.niches.find(item => item.key === niche);
  const uploadIndex=useMemo(()=>facebookUploadIndex(uploads||[]),[uploads]);
  const pendingProductions=useMemo(()=>pendingFacebookProductions(productions||[],uploadIndex),[productions,uploadIndex]);
  const represented=new Set(pendingProductions.flatMap(({job})=>job.clips.map(clip=>{
    const key=facebookClipKey(job.id,clip.url);return (uploadIndex.byClip.get(key)||uploadIndex.byHash.get(audits[key]?.sha256||''))?.id;
  })));
  const orphanUploads=uploadIndex.rows.filter(post=>!represented.has(post.id)&&!confirmedFacebookUpload(post)&&post.recovery_status!=='skipped'&&['queued','running','needs_review','failed'].includes(post.status));
  const destinationNames=useMemo(()=>new Map((automatic?.runs||[]).map(row=>[row.job_id,row.destination_label])),[automatic]);
  const active=automatic?.active;
  const standalone=active&&!pendingProductions.some(({job})=>job.id===active.job_id);
  const waiting=pendingProductions.length+orphanUploads.length+(standalone?1:0);
  const enabled=automatic?.config.enabled;
  const toggle=()=>void perform('toggle',()=>facebookRequest('facebook/autopilot',{enabled:!enabled}));
  const accountCheck=(login=false)=>void perform('session',()=>facebookRequest(login?'social/login':'facebook/session/check',{}));
  const uploadStatus=(post:FacebookUpload)=><div className="fbPost" role="status"><strong>{post.destination_label?`${post.destination_label} · `:''}{confirmedFacebookUpload(post)?`${post.kind==='story'?'Cerita':'Reel'} terkonfirmasi`:post.recovery_status==='skipped'?'Dilewati; hasil belum terverifikasi':statusLabel[post.status]}</strong><p>{post.message}</p>
    {post.video_url&&post.upload_confirmed?<a href={post.video_url} target="_blank" rel="noreferrer">Lihat {post.kind==='story'?'Cerita':'Reel'} ↗</a>:null}
    {post.can_retry===true?<button type="button" className="uiButton" disabled={!!busy} onClick={()=>void perform(`retry:${post.id}`,()=>facebookRequest(`facebook/uploads/${post.id}/retry`,{}))}>Ulangi proses sebelum Post</button>:post.status==='failed'?<p className="fbHint">{post.retry_block_reason||'Perbarui status upload sebelum mencoba lagi.'}</p>:null}
    {post.status==='needs_review'?<div className="fbReconcile"><label>Permalink {post.kind==='story'?'Cerita':'Reel'} yang sudah diposting<input type="url" value={remoteUrls[post.id]||''} placeholder={post.kind==='story'?'https://www.facebook.com/stories/…/':'https://www.facebook.com/reel/…/'} onChange={event=>setRemoteUrls(previous=>({...previous,[post.id]:event.target.value}))}/></label><button type="button" className="uiButton" disabled={!!busy||!remoteUrls[post.id]} onClick={()=>void perform(`verify:${post.id}`,()=>facebookRequest(`facebook/uploads/${post.id}/verify-remote`,{video_url:remoteUrls[post.id]}))}>Cocokkan hasil posting</button></div>:null}
  </div>;
  return <div className="fbWorkspace">
    <div className="fbIntro"><div><span className="fbEyebrow"><Facebook size={15}/> FACEBOOK STUDIO</span>
      <h1>Buat dan upload video.</h1><p>Satu antrean untuk produksi, pemeriksaan, dan publikasi.</p></div>
      <div className={`fbAccountState ${session.account_verified?'isReady':''}`}><ShieldCheck size={16}/><span>{session.account_verified?'Akun terhubung':!config?'Memuat akun…':'Periksa koneksi akun'}</span>
        <button className="uiButton" type="button" disabled={!!busy||!config} aria-label="Periksa sesi Facebook" onClick={()=>accountCheck()}>{busy==='session'?<Loader2 size={15} className="spin"/>:<RefreshCw size={15}/>}</button>
        {config&&!session.account_verified?<button className="uiButton" type="button" disabled={!!busy} onClick={()=>accountCheck(true)}><LogIn size={15}/> Login akun</button>:null}</div></div>
    <div className="fbScheduleBar"><span className={`fbAutoLive ${enabled&&automatic?.scheduler_running?'isRunning':''}`}><span className="fbStatusDot"/>{!automatic?'Memuat otomasi…':enabled&&automatic.scheduler_running?'Otomasi aktif':enabled?'Worker belum siap':'Otomasi dijeda'}</span>
      <span className="fbScheduleTime"><Clock3 size={15}/>{automatic?.next_slot?`${automatic.next_slot.kind==='story'?'Cerita':'Reel'} terjadwal · ${new Date(automatic.next_slot.due_at).toLocaleString('id-ID',{timeZone:'Asia/Jakarta',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})} WIB`:'Menunggu jadwal'}</span>
      <button className="uiButton" type="button" disabled={!!busy||!automatic} onClick={toggle}>{enabled?<CirclePause size={15}/>:<Play size={15}/>}{enabled?'Jeda otomasi':'Lanjutkan otomasi'}</button></div>
    {error ? <p role="alert" className="fbError">{error}</p> : null}
    {(automatic?.destinations?.targets.length||0)>1?<details className="fbRouting"><summary>
      {automatic?.destinations?.rotation_enabled?'Upload bergantian':'Tujuan upload'} · {automatic?.destinations?.targets.length} tujuan
      <span>Berikutnya: {automatic?.destinations?.targets.find(target=>target.id===automatic.destinations?.next_destination_id)?.label||'Menunggu verifikasi'}</span>
    </summary><ul>{automatic?.destinations?.targets.map(target=><li key={target.id}>
      <strong>{target.label}</strong><span>{target.niche}</span><small>{target.verified&&target.enabled?'Terverifikasi':'Belum siap upload'}</small>
    </li>)}</ul></details>:null}
    <div className="fbBuildGrid"><div className="fbCreationColumn">
      <FacebookAutopilotPanel data={automatic||null} styles={config?.story_styles||[]} targetSeconds={config?.target_seconds} shotSeconds={config?.shot_seconds} onRefresh={refresh}/>
      <details className="fbManual" id="facebook-manual"><summary><span className="fbManualIcon"><Upload size={18}/></span><span><strong>Gunakan video sendiri</strong><small>Potong rekaman menjadi Reel siap upload</small></span><ChevronRight size={17}/></summary>
      <form className="fbComposer" id="facebook-composer" onSubmit={create}>
        <header><Clapperboard size={19}/><h2>Produksi khusus Facebook</h2></header>
        <label>Niche<select value={niche} onChange={event => setNiche(event.target.value)}>
          {(config?.niches || [{key:'tech_daily', label:'Tips teknologi & trik HP sehari-hari'}, {key:'digital_simple', label:'Digital sehari-hari untuk keluarga'}, {key:'life_story', label:'Kisah Inspirasi & Hikmah Hidup'}]).map(item => <option key={item.key} value={item.key}>{item.label}</option>)}</select></label>
        <p className="fbHint">{selected?.brief || 'Pilih satu masalah sehari-hari dengan langkah dan hasil yang jelas di video.'}</p>
        <label>Video yang akan dipotong<select value={sourceMode} onChange={event => setSourceMode(event.target.value)}><option value="file">Video dari perangkat</option><option value="url">URL YouTube milik sendiri / berizin</option></select></label>
        {sourceMode === 'file' ? <label className="fbFile"><Upload size={18}/><span>{file?.name || 'Pilih video panjang'}</span><input type="file" accept="video/*" onChange={event => setFile(event.target.files?.[0] || null)}/></label> :
          <label>URL video<input type="url" required value={url} onChange={event => setUrl(event.target.value)} placeholder="https://www.youtube.com/watch?v=…"/></label>}
        <div className="fbFormPair"><label>Batas durasi<select value={max} onChange={event => setMax(Number(event.target.value))}><option value={38}>Sekitar 30 detik (maks. 38)</option><option value={45}>Maksimal 45 detik</option><option value={55}>Maksimal 55 detik</option></select></label>
          <label>Jumlah clip<select value={count} onChange={event => setCount(Number(event.target.value))}>{[1,2,3].map(value => <option key={value} value={value}>{value} clip terbaik</option>)}</select></label></div>
        <label>Hak video dan audio<select value={rights} onChange={event => setRights(event.target.value)}><option value="owned">Rekaman milik sendiri</option><option value="permission_no_credit">Izin penggunaan tanpa atribusi publik</option></select></label>
        <label>Bukti hak penggunaan<textarea required minLength={20} value={evidence} onChange={event => setEvidence(event.target.value)} placeholder="Jelaskan kepemilikan rekaman dan audio, atau referensi izin pemilik (minimal 6 kata)." rows={3}/></label>
        <label>Sudut pandang editor <span className="fbOptional">opsional</span><textarea value={perspective} onChange={event => setPerspective(event.target.value)} rows={2} placeholder="Contoh: prioritaskan cara merapikan foto dan hasilnya."/></label>
        <p className="fbHint">Caption publik tanpa sumber. Materi yang mewajibkan kredit perlu izin terpisah. Data asal tetap tersimpan untuk pemeriksaan.</p>
        <button className="uiButton uiButton--primary fbSubmit" disabled={!!busy || !config} type="submit">{busy === 'create' ? <Loader2 size={17} className="spin"/> : <Clapperboard size={17}/>} {busy === 'create' ? 'Menyiapkan produksi…' : 'Buat clip Facebook'}</button>
      </form></details></div>
      <section className="fbResults" aria-label="Antrean produksi dan upload Facebook">
        <header className="fbResultsHeading"><div><h2>Antrean produksi & upload</h2><p>{!config?'Memuat antrean…':waiting?`${waiting} pekerjaan perlu dipantau`:'Belum ada pekerjaan dalam antrean'}</p></div><button className="uiButton" onClick={() => void refresh()} type="button" aria-label="Perbarui antrean Facebook"><RefreshCw size={15}/></button></header>
        {config&&!error&&!waiting?<div className="fbEmpty"><CheckCircle2 size={28}/><h3>Siap untuk video berikutnya.</h3><p>Buat video baru atau tunggu produksi terjadwal. Progres dan hasil siap upload tampil di sini.</p></div>:null}
        {standalone?<article className="fbProduction"><header><div><span className="fbState">{active.destination_label?`${active.destination_label} · `:''}{statusLabel[active.status]||active.status}</span><h3>{active.title||'Menyiapkan video'}</h3></div></header><div className="fbProgress"><progress value={active.progress_percent||0} max={100}/><span>{active.message||'Menunggu worker…'}</span></div></article>:null}
        {pendingProductions.map(({job,results}) => <article className="fbProduction" key={job.id}>
          <header><div><span className={`fbState is-${job.status}`}>{destinationNames.get(job.id)?`${destinationNames.get(job.id)} · `:''}{job.status === 'completed' ? 'Render selesai · menunggu publikasi' : statusLabel[job.status] || job.status}</span><h3>{job.source_title || `Produksi Facebook · ${job.id.slice(0,8)}`}</h3></div><small>{new Date(job.created_at).toLocaleDateString('id-ID', {timeZone:'Asia/Jakarta'})}</small></header>
          {['queued','running'].includes(job.status) ? <div className="fbProgress" aria-live="polite"><progress value={job.progress_percent || 0} max={100}/><span>{job.progress_detail || 'Menunggu worker…'}</span><button type="button" disabled={!!busy} onClick={() => void perform(job.id, () => cancelJob(job.id))}>Batalkan produksi</button></div> : null}
          {job.error ? <details className="fbFailureDetail"><summary>Lihat kendala produksi</summary><p className="fbError">{job.error}</p></details> : null}
          {job.clips.map(clip => {
            const key = facebookClipKey(job.id,clip.url);
            const result = results.find(item => item.clip_url === clip.url);
            const caption = result?.caption || '';
            const audit = audits[key];
            const post=uploadIndex.byClip.get(key)||(audit?.sha256?uploadIndex.byHash.get(audit.sha256):undefined);
            const automatic = !!job.request.facebook_autopilot_key;
            return <div className="fbResult" key={clip.url}>
              <div className="fbPreview">{expanded[key] ? <video controls playsInline preload="none" poster={clip.thumbnail_url ? mediaUrl(clip.thumbnail_url) : undefined} src={mediaUrl(clip.url)} aria-label={`Preview ${clip.title || clip.name}`}/> : null}<button className="uiButton" type="button" aria-expanded={!!expanded[key]} onClick={() => setExpanded(previous => ({...previous, [key]: !previous[key]}))}><Film size={16}/>{expanded[key] ? 'Tutup preview' : 'Tonton preview'}</button></div>
              <div className="fbResultDetail"><details className="fbCaptionDetails"><summary>Caption Facebook</summary><p className="fbCaption">{caption || 'Caption belum tersedia.'}</p></details>
                <div className="fbActions"><button className="uiButton" disabled={!caption} type="button" onClick={() => void perform(`copy:${key}`, () => navigator.clipboard.writeText(caption).then(() => toast.success('Caption disalin.')))}><Copy size={14}/> Salin caption</button><a className="uiButton" href={mediaUrl(clip.url)} download><Download size={14}/> Unduh video</a>{result?.screenplay_url&&<a className="uiButton" href={mediaUrl(result.screenplay_url)} download><Download size={14}/> Naskah per shot</a>}</div>
                {automatic ? null : <>
                <label className="fbCheck"><input type="checkbox" checked={clip.is_correct} disabled={!!busy || !!post} onChange={event => {const checked = event.target.checked; setAudits(previous => {const next = {...previous}; delete next[key]; return next;}); void perform(`review:${key}`, () => updateJobClipStatus(job.id,clip.url,checked));}}/> Saya sudah menonton; konteks, subtitle, dan hasil sudah benar.</label>
                <div className="fbActions"><button className="uiButton" type="button" disabled={!!busy} onClick={() => void perform(`qc:${key}`, async () => {const value = await facebookRequest<FacebookQC>('facebook/qc',{job_id:job.id,clip_url:clip.url}); setAudits(previous => ({...previous,[key]:value}));})}><ShieldCheck size={15}/> Periksa QC</button>
                  <button className="uiButton uiButton--primary" type="button" disabled={!!busy || !!post || audit?.decision !== 'PASS_UPLOAD' || !session.account_verified || !!error} onClick={() => void perform(`post:${key}`, () => facebookRequest('facebook/uploads',{job_id:job.id,clip_url:clip.url}))}><Facebook size={15}/> Upload Reel publik</button></div></>}
                {audit ? <div className="fbAudit" role="status">{audit.decision === 'PASS_UPLOAD' ? <p><CheckCircle2 size={14}/> QC lulus; siap masuk antrean.</p> : <><strong>Ditahan untuk diperiksa</strong><ul>{audit.issues.map(issue => <li key={issue}>{issue}</li>)}</ul></>}</div> : !automatic ? <p className="fbHint">Tonton preview dan periksa QC sebelum upload.</p> : null}
                {audit?.monetization ? <p className="fbHint"><strong>{audit.monetization.label}.</strong> {audit.monetization.message}</p> : null}
                {post?uploadStatus(post):null}
              </div></div>;
          })}
        </article>)}
        {orphanUploads.map(post=><article className="fbProduction" key={`upload:${post.id}`}><header><div><span className="fbState">Upload Facebook</span><h3>{post.title||post.clip_name||'Video menunggu pemeriksaan'}</h3></div></header><div className="fbUploadOnly">{uploadStatus(post)}</div></article>)}
      </section>
    </div>
  </div>;
}
