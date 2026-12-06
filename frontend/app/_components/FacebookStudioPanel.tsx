"use client";
import { useCallback, useEffect, useState } from 'react';
import { CalendarClock, CheckCircle2, CircleAlert, DollarSign, ExternalLink, Loader2, RefreshCw, TrendingUp, Wallet } from 'lucide-react';
import toast from 'react-hot-toast';
import { facebookRequest, type FacebookAutopilot, type FacebookMonetization } from '../../lib/facebook';

const stateLabel: Record<string,string> = {
  active:'Aktif', restricted:'Dibatasi', unknown:'Belum terverifikasi',
  clear:'Tidak ada batasan', ready:'Siap', action_required:'Perlu tindakan',
};
const money = (value?: number | null) => value == null ? 'Belum terbaca'
  : new Intl.NumberFormat('id-ID',{style:'currency',currency:'USD',maximumFractionDigits:2}).format(value);
const count = (value?: number | null) => value == null ? 'Belum terbaca' : new Intl.NumberFormat('id-ID').format(value);
const date = (value?: string | null) => value
  ? new Date(value).toLocaleString('id-ID',{timeZone:'Asia/Jakarta',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})+' WIB'
  : 'Belum diperiksa';
const share = (completed?: number | null, target?: number | null) =>
  !target ? 0 : Math.max(0,Math.min(100,Math.round((completed || 0)/target*100)));

export function FacebookStudioPanel() {
  const [monetization,setMonetization]=useState<FacebookMonetization|null>(null);
  const [autopilot,setAutopilot]=useState<FacebookAutopilot|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState('');
  const load=useCallback(async()=>{
    try {
      const [earnings,automation]=await Promise.all([
        facebookRequest<FacebookMonetization>('facebook/monetization'),
        facebookRequest<FacebookAutopilot>('facebook/autopilot'),
      ]);
      setMonetization(earnings);setAutopilot(automation);setError('');
    } catch(reason) {setError(reason instanceof Error?reason.message:'Status Studio belum tersedia.');}
  },[]);
  useEffect(()=>{void load();const timer=setInterval(()=>void load(),20_000);return()=>clearInterval(timer);},[load]);
  const check=async(kind:'monetization'|'activity')=>{
    setBusy(kind);
    try {
      await facebookRequest(kind==='monetization'?'facebook/monetization/check':'facebook/activity/check',{});
      toast.success(kind==='monetization'
        ? 'Pemeriksaan pendapatan dijalankan di browser bersama.'
        : 'Pemeriksaan tugas mingguan dijalankan di browser bersama.');
      await load();
    } catch(reason) {toast.error(reason instanceof Error?reason.message:'Pemeriksaan belum berhasil.');}
    finally {setBusy('');}
  };
  const activity=autopilot?.activity;
  const bonus=monetization?.bonus;
  const earnings=monetization?.earnings;
  const actions=monetization?.actions || [];
  const guidance=activity?.guidance;
  return <section className="fbStudio" aria-label="Pendapatan dan tugas Facebook Studio">
    <header className="fbStudioHeader">
      <div><span className="fbEyebrow"><DollarSign size={15}/> FACEBOOK STUDIO · PENDAPATAN</span>
        <h2>Uang mengikuti bukti, bukan jumlah unggahan.</h2>
        <p>Status program, bonus, pencairan dan tugas mingguan dibaca langsung dari Professional Dashboard. Angka yang tidak terbaca tetap kosong.</p></div>
      <div className="fbStudioChecks">
        <button type="button" className="uiButton" disabled={!!busy} onClick={()=>void check('monetization')}>
          {busy==='monetization'?<Loader2 size={15} className="spin"/>:<RefreshCw size={15}/>} Periksa pendapatan
        </button>
        <button type="button" className="uiButton" disabled={!!busy} onClick={()=>void check('activity')}>
          {busy==='activity'?<Loader2 size={15} className="spin"/>:<CalendarClock size={15}/>} Periksa tugas
        </button>
      </div>
    </header>
    {error ? <p role="alert" className="fbError">{error}</p> : null}
    {monetization ? <>
      <div className="fbStudioStats">
        <article className={monetization.program.state==='restricted'?'hasIssue':''}>
          <span><TrendingUp size={15}/> Program monetisasi</span>
          <strong>{stateLabel[monetization.program.state] || monetization.program.state}</strong>
          <small>{monetization.program.evidence || 'Facebook belum menampilkan bukti status program.'}</small>
        </article>
        <article className={monetization.payout.state==='action_required'?'hasIssue':''}>
          <span><Wallet size={15}/> Pencairan</span>
          <strong>{stateLabel[monetization.payout.state] || monetization.payout.state}</strong>
          <small>{monetization.payout.message}</small>
        </article>
        <article>
          <span><DollarSign size={15}/> Perkiraan pendapatan</span>
          <strong>{money(earnings?.estimated_usd)}</strong>
          <small>{earnings?.period ? `Periode ${earnings.period}` : 'Periode belum terbaca'}</small>
        </article>
        <article>
          <span><CheckCircle2 size={15}/> Tayangan memenuhi syarat</span>
          <strong>{count(earnings?.qualified_views)}</strong>
          <small>{earnings?.rate_usd_per_1000 != null ? `${money(earnings.rate_usd_per_1000)} per 1.000 tayangan` : 'Tingkat pendapatan belum terbaca'}</small>
        </article>
      </div>
      {earnings?.non_qualified_reasons.length ? <p className="fbStudioNotice"><CircleAlert size={14}/> Alasan tayangan tidak memenuhi syarat: {earnings.non_qualified_reasons.map(row=>`${row.label} (${row.percent}%)`).join(' · ')}</p> : null}
      {bonus ? <article className="fbStudioCard">
        <header><div><h3>Bonus Reel</h3><p>{bonus.period_label || 'Periode belum terbaca'} · {bonus.days_remaining_at_check == null ? 'Sisa hari belum terbaca' : `${bonus.days_remaining_at_check} hari tersisa`}</p></div>
          <strong className="fbStudioAmount">{money(bonus.amount_usd)}</strong></header>
        <div className="fbStudioMeter" role="progressbar" aria-label="Progres bonus Reel" aria-valuenow={share(bonus.completed_reels,bonus.required_reels)} aria-valuemin={0} aria-valuemax={100}>
          <span style={{width:`${share(bonus.completed_reels,bonus.required_reels)}%`}}/>
        </div>
        <p><strong>{bonus.completed_reels ?? '?'} / {bonus.required_reels ?? '?'}</strong> reel yang memenuhi syarat{bonus.awarded ? ' · bonus telah diperoleh' : ''}.</p>
        <ul className="fbStudioFacts">
          {bonus.minimum_duration_seconds != null ? <li>Durasi minimal {bonus.minimum_duration_seconds} detik</li> : null}
          {bonus.minimum_qualified_views != null ? <li>Minimal {count(bonus.minimum_qualified_views)} tayangan memenuhi syarat</li> : null}
          {bonus.minimum_reels_with_qualified_views != null ? <li>{bonus.minimum_reels_with_qualified_views} reel berbayar tayangan</li> : null}
        </ul>
        <small>Facebook yang menentukan kelayakan dan pemberian bonus; unggahan lokal tidak dihitung sebagai kredit.</small>
      </article> : <p className="fbStudioNotice"><CircleAlert size={14}/> Detail bonus belum terbaca. Periksa pendapatan untuk memperbarui data.</p>}
      <article className="fbStudioCard">
        <header><div><h3>Tugas mingguan</h3><p>{activity?.period_label || 'Periode belum terbaca'} · {activity?.percent == null ? 'Persentase belum terbaca' : `${activity.percent}% selesai`}</p></div>
          <small>{date(activity?.checked_at)}</small></header>
        {activity?.tasks.length ? <ul className="fbStudioTasks">
          {activity.tasks.map(task=><li key={task.key}>
            <div><span>{task.label}</span><strong>{task.completed} / {task.target}</strong></div>
            <div className="fbStudioMeter" role="progressbar" aria-label={`Progres ${task.label}`} aria-valuenow={share(task.completed,task.target)} aria-valuemin={0} aria-valuemax={100}><span style={{width:`${share(task.completed,task.target)}%`}}/></div>
          </li>)}
        </ul> : <p className="fbStudioEmpty">Belum ada bukti tugas mingguan. Tekan <strong>Periksa tugas</strong> saat sesi Facebook siap.</p>}
        {activity?.stories ? <p className="fbStudioNotice"><CalendarClock size={14}/> Cerita: {activity.stories.completed} / {activity.stories.target}</p> : null}
        {guidance ? <p className="fbStudioNotice"><TrendingUp size={14}/> Panduan kreator level {guidance.level}{guidance.max_level ? ` dari ${guidance.max_level}` : ''}{guidance.label ? ` · ${guidance.label}` : ''}. Level bukan bukti kelayakan monetisasi.</p> : null}
        <small>{activity?.note || 'Facebook menentukan progres tugas. Unggahan lokal tidak dihitung sebagai kredit.'}</small>
      </article>
      {actions.length ? <article className="fbStudioCard">
        <header><div><h3>Langkah berikutnya</h3><p>Diurutkan dari tindakan yang paling mendesak menurut data Facebook.</p></div></header>
        <ol className="fbStudioActions">{actions.map(action=><li key={action.key}>
          <span className="fbStudioPriority">{action.priority}</span>
          <div><strong>{action.title}</strong><p>{action.detail}</p></div>
          <a href={action.href} target="_blank" rel="noreferrer" aria-label={`Buka ${action.title} di Facebook`}><ExternalLink size={15}/></a>
        </li>)}</ol>
      </article> : null}
      <footer className="fbStudioFooter"><span>Diperiksa {date(monetization.checked_at)}</span>
        <span>{monetization.limits}</span></footer>
    </> : <div className="fbStudioLoading"><Loader2 size={18} className="spin"/> Memuat bukti pendapatan dari Facebook…</div>}
  </section>;
}
