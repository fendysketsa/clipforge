"use client";
import { useCallback, useEffect, useState } from 'react';
import { Box, Check, Clock3, Loader2, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { facebookRequest, type ThreeDConsent } from '../../lib/facebook';

const when = (value?: string | null) => value
  ? new Date(value).toLocaleString('id-ID', { timeZone: 'Asia/Jakarta', hour: '2-digit', minute: '2-digit', day: 'numeric', month: 'short' }) + ' WIB'
  : '';

export function ThreeDConsentPrompt() {
  const [consent, setConsent] = useState<ThreeDConsent | null>(null);
  const [busy, setBusy] = useState(false);
  const [dismissed, setDismissed] = useState(false);

  const load = useCallback(async () => {
    try { setConsent(await facebookRequest<ThreeDConsent>('facebook/3d-consent')); }
    catch { /* backend lama tanpa endpoint: jangan ganggu */ }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => { if (!document.hidden) void load(); }, 60_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const reply = async (answer: 'yes' | 'no') => {
    if (busy) return;
    setBusy(true);
    try {
      const next = await facebookRequest<ThreeDConsent>('facebook/3d-consent', { answer });
      setConsent(next);
      setDismissed(true);
      toast.success(answer === 'yes'
        ? '3D diizinkan untuk 3 jam ke depan; antrean 3D didahulukan.'
        : 'Dilewati. Produksi lanjut tanpa animasi 3D.');
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Jawaban belum tersimpan.');
    } finally { setBusy(false); }
  };

  if (!consent?.due || dismissed) return null;
  return (
    <div className="threeDPromptBackdrop" role="dialog" aria-modal="true" aria-labelledby="three-d-title">
      <div className="threeDPrompt">
        <header><Box size={18} /><h2 id="three-d-title">Ingin membuat 3D?</h2></header>
        <p>Antrean 3D memakai GPU lebih lama. Kalau Anda pilih ya, pekerjaan 3D didahulukan. Pertanyaan ini muncul lagi tiap {consent.interval_hours} jam.</p>
        {consent.answered_at ? <small><Clock3 size={12} /> Jawaban terakhir: {consent.answer === 'yes' ? 'ya' : 'tidak'} · {when(consent.answered_at)}</small> : null}
        <div className="threeDPromptActions">
          <button type="button" className="threeDYes" disabled={busy} onClick={() => void reply('yes')}>
            {busy ? <Loader2 size={14} className="spin" /> : <Check size={14} />} Ya, buat 3D
          </button>
          <button type="button" className="threeDNo" disabled={busy} onClick={() => void reply('no')}>
            <X size={14} /> Tidak
          </button>
        </div>
      </div>
    </div>
  );
}
