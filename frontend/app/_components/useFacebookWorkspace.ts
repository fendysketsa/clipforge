"use client";
import { useCallback, useEffect, useRef, useState } from 'react';
import { facebookRequest, type FacebookWorkspaceData } from '../../lib/facebook';

export function useFacebookWorkspace() {
  const [data,setData]=useState<FacebookWorkspaceData|null>(null);
  const [error,setError]=useState('');
  const current=useRef<FacebookWorkspaceData|null>(null);
  const flight=useRef<Promise<void>|null>(null);
  const controller=useRef<AbortController|null>(null);
  const alive=useRef(false);
  const refresh=useCallback(():Promise<void>=>{
    if(flight.current)return flight.current;
    const abort=new AbortController();controller.current=abort;
    const request=facebookRequest<FacebookWorkspaceData>(`facebook/workspace${current.current?.config?'':'?include_config=true'}`,
      undefined,{signal:abort.signal}).then(value=>{
      if(!alive.current||controller.current!==abort)return;
      const next={...value,config:value.config || current.current?.config};
      if(value.session&&next.config)next.config={...next.config,session:value.session};
      current.current=next;setData(next);setError('');
    }).catch(reason=>{
      if(alive.current&&!abort.signal.aborted)setError(reason instanceof Error?reason.message:'Status Facebook belum tersedia.');
    }).finally(()=>{if(controller.current===abort){flight.current=null;controller.current=null;}});
    flight.current=request;return request;
  },[]);
  useEffect(()=>{
    alive.current=true;let timer:ReturnType<typeof setTimeout>|undefined;let mounted=true;let generation=0;
    const visibleNow=()=>document.visibilityState!=='hidden';
    const cycle=async()=>{
      if(!visibleNow())return;
      const own=++generation;
      await refresh();
      const snapshot = current.current;
      const working = (snapshot?.autopilot.config.enabled && Boolean(snapshot.autopilot.active))
        || snapshot?.productions.some(row => ['queued', 'running'].includes(row.job.status))
        || snapshot?.uploads.some(row => ['queued', 'running'].includes(row.status));
      if(mounted&&own===generation&&visibleNow())timer=setTimeout(()=>void cycle(),working?5000:30000);
    };
    const cancel=()=>{controller.current?.abort();controller.current=null;flight.current=null;};
    const visible=()=>{clearTimeout(timer);generation++;if(document.visibilityState==='hidden')cancel();else void cycle();};
    const update=()=>{void refresh();};
    void cycle();document.addEventListener('visibilitychange',visible);
    window.addEventListener('clipforge:facebook:refresh',update);
    return()=>{mounted=false;alive.current=false;clearTimeout(timer);cancel();
      document.removeEventListener('visibilitychange',visible);window.removeEventListener('clipforge:facebook:refresh',update);};
  },[refresh]);
  return {data,error,refresh};
}
