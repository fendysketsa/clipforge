"use client";
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Clapperboard, Loader2, Sparkles } from 'lucide-react';
import toast from 'react-hot-toast';
import { FacebookRequestError, facebookRequest, type FacebookAutopilot, type FacebookStoryStyle } from '../../lib/facebook';

const STORAGE='clipforge.facebook.pending-build';
type Format='story'|'informative'|'adaptive';
type PendingBuild={request_id:string;series:string;custom_topic:string|null;style:string|null;destination_id?:string;shot_count?:6|7;format?:Exclude<Format,'story'>;references?:string[]};
const remember=(value:PendingBuild|null)=>{try{if(value)sessionStorage.setItem(STORAGE,JSON.stringify(value));else sessionStorage.removeItem(STORAGE);}catch{/* The server ledger remains authoritative. */}};

export function FacebookAutopilotPanel({data,styles,targetSeconds,shotSeconds,documentaryEnabled,adaptiveLimit,onRefresh}:{data:FacebookAutopilot|null;styles:FacebookStoryStyle[];targetSeconds?:number;shotSeconds?:number;documentaryEnabled?:boolean;adaptiveLimit?:number;onRefresh:()=>Promise<void>}) {
  const [topic,setTopic]=useState('');
  const [style,setStyle]=useState('');
  const [format,setFormat]=useState<Format>('story');
  const [references,setReferences]=useState('');
  const [destination,setDestination]=useState('auto');
  const [shotCount,setShotCount]=useState<6|7>(6);
  const [busy,setBusy]=useState(false);
  const [pending,setPending]=useState<PendingBuild|null>(null);
  const customFormat=format!=='story';
  const adaptive=format==='adaptive';
  const minuteStory=!customFormat&&targetSeconds===60&&data?.config.render_style==='cinematic_3d'&&((pending?.series||data.config.series||'topik')==='topik'||!!topic.trim());
  const locked=useRef(false);
  const intent=useRef<PendingBuild|null>(null);
  useEffect(()=>{try{
    const saved=JSON.parse(sessionStorage.getItem(STORAGE)||'null') as PendingBuild|null;
    if(saved&&/^[a-f0-9]{32}$/.test(saved.request_id)){
      intent.current=saved;setPending(saved);setTopic(saved.custom_topic||'');setStyle(saved.style||'');
      setDestination(saved.destination_id||'auto');
      setShotCount(saved.shot_count||6);
      setFormat(saved.format||'story');
      setReferences(saved.references?.join('\n')||'');
    }
  }catch{remember(null);}},[]);
  useEffect(()=>{
    const value=intent.current;if(!value)return;
    if(data?.active?.key===`requested:${value.request_id}`||data?.runs.some(row=>row.key===`requested:${value.request_id}`)){
      intent.current=null;setPending(null);remember(null);
    }
  },[data]);
  const create=async(event:FormEvent)=>{
    event.preventDefault();if(locked.current||!data||!data.config.enabled||data.active)return;
    const urls=adaptive?references.split('\n').map(url=>url.trim()).filter(Boolean):[];
    if(!intent.current&&urls.length>(adaptiveLimit||0)){
      toast.error(`Maksimal ${adaptiveLimit} link referensi.`);
      return;
    }
    locked.current=true;setBusy(true);
    const value:PendingBuild=intent.current||{request_id:crypto.randomUUID().replaceAll('-',''),
       series:topic.trim()?'topik':data.config.series||'topik',custom_topic:topic.trim()||null,style:customFormat?null:style||null};
    if(!intent.current&&format!=='story')value.format=format;
    if(!intent.current&&urls.length)value.references=urls;
    if(!intent.current&&destination!=='auto')value.destination_id=destination;
    if(!intent.current&&minuteStory&&shotSeconds===10&&shotCount===7)value.shot_count=shotCount;
    intent.current=value;setPending(value);remember(value);
    try{
      await facebookRequest('facebook/originals',value);
      intent.current=null;setPending(null);remember(null);setTopic('');setStyle('');setReferences('');
      toast.success('Permintaan video dicatat. Progres tampil di antrean.');
      await onRefresh();
    }catch(reason){
      if(reason instanceof FacebookRequestError&&reason.status>=400&&reason.status<500&&![408,429].includes(reason.status)){
        intent.current=null;setPending(null);remember(null);
      }
      toast.error(reason instanceof Error?reason.message:'Permintaan belum terkonfirmasi. Coba lagi dengan permintaan yang sama.');
    }finally{locked.current=false;setBusy(false);}
  };
  return <section className="fbAutopilot" aria-label="Buat video Facebook">
    <header className="fbBuildHeading"><span className="fbBuildIcon"><Clapperboard size={20}/></span><div><h2>{adaptive?'Buat Reel dari ide':format==='informative'?'Buat Reel cerita informatif':minuteStory?`Buat Reel cerita ${shotSeconds===10?shotCount*shotSeconds:targetSeconds} detik`:'Buat video'}</h2><p>{adaptive?'Tulis naskah utuh, lalu arahkan dialog, narasi, atau visual.':format==='informative'?'Riset sumber, susun narasi, lalu arahkan gambar.':'Mulai dari ide sendiri atau ikuti tren terbaru.'}</p></div></header>
    <form className="fbBuildForm" onSubmit={event=>void create(event)}>
      {(documentaryEnabled||!!adaptiveLimit)&&<label>Jenis video<select value={format} disabled={busy||!!pending} onChange={event=>setFormat(event.target.value as Format)}>
        <option value="story">Cerita atau animasi</option>{documentaryEnabled&&<option value="informative">Cerita informatif</option>}{!!adaptiveLimit&&<option value="adaptive">Otomatis dari ide</option>}
      </select></label>}
      <label>Topik video {!customFormat&&<span className="fbOptional">opsional</span>}
        <textarea aria-label="Topik video" value={topic} maxLength={adaptive?900:140} rows={4} disabled={busy||!!pending}
          required={customFormat} minLength={customFormat?5:undefined}
          placeholder={adaptive?'Contoh: penjual koran menunggu pelanggan terakhir saat hujan mulai turun':format==='informative'?'Contoh: Mengapa ada celah di sambungan jembatan?':'Contoh: pocong bangkit dari kubur untuk menyampaikan pesan terakhir'}
          onChange={event=>setTopic(event.target.value)}/>
      </label>
      <p className="fbHint">{adaptive?'Tulis isi atau suasana yang ingin disampaikan.':format==='informative'?'Tulis pertanyaan yang ingin dijawab. Video mengikuti durasi narasinya.':'Kosongkan topik untuk memilih cerita otomatis.'}</p>
      {adaptive&&<label>Referensi YouTube <span className="fbOptional">opsional</span>
        <textarea value={references} rows={3} maxLength={(adaptiveLimit||6)*501} disabled={busy||!!pending}
          placeholder={`Satu link per baris, maksimal ${adaptiveLimit||6} link bersubtitel`}
          onChange={event=>setReferences(event.target.value)}/>
      </label>}
      {minuteStory&&shotSeconds===10?<label>Jumlah shot<select value={shotCount} disabled={busy||!!pending} onChange={event=>setShotCount(event.target.value==='7'?7:6)}>
        <option value={6}>6 shot × 10 detik (60 detik)</option><option value={7}>7 shot × 10 detik (70 detik)</option>
      </select></label>:null}
      {(!customFormat||(data?.destinations?.targets.length||0)>1)&&<details className="fbBuildOptions"><summary>{customFormat?'Tujuan video':'Gaya cerita dan tujuan'}</summary>
        {(data?.destinations?.targets.length||0)>1?<label>Tujuan video<select aria-label="Tujuan video" value={destination} disabled={busy||!!pending} onChange={event=>setDestination(event.target.value)}>
          <option value="auto">Otomatis mengikuti giliran</option>{data?.destinations?.targets.map(target=><option key={target.id} value={target.id} disabled={!target.enabled||!target.verified}>{target.label}</option>)}
        </select></label>:null}
        {!customFormat&&<label>Gaya<select aria-label="Gaya cerita" value={style} disabled={busy||!!pending} onChange={event=>setStyle(event.target.value)}>
        <option value="">Pilih otomatis</option>{styles.map(item=><option key={item.key} value={item.key}>{item.label}</option>)}</select></label>}</details>}
      <button type="submit" className="uiButton uiButton--primary fbSubmit" disabled={!data||!data.config.enabled||!data.scheduler_running||busy||!!data.active}>
        {busy?<Loader2 size={17} className="spin"/>:<Sparkles size={17}/>}{busy?'Mencatat permintaan…':pending?'Coba lagi permintaan yang sama':'Buat video'}
      </button>
      {pending&&!busy?<p className="fbHint" role="status">Permintaan belum terkonfirmasi. Percobaan berikutnya memakai identitas yang sama.</p>:null}
      {data&&!data.config.enabled?<p className="fbHint">Lanjutkan otomasi untuk membuat video baru.</p>:<p className="fbHint">Hasil melewati QC sebelum masuk antrean upload.</p>}
    </form>
  </section>;
}
