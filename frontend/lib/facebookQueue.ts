import type { FacebookProduction, FacebookUpload } from './facebook.ts';

export const facebookClipKey = (job: string, clip: string) => JSON.stringify([job,clip]);
export const confirmedFacebookUpload = (row: FacebookUpload) => row.upload_confirmed === true && !!row.video_url;
const strength = (row: FacebookUpload) => confirmedFacebookUpload(row) ? 5
  : row.submission_started || row.video_url ? 4 : row.status === 'running' ? 3 : row.status === 'queued' ? 2 : 1;

/** Keep the strongest publication evidence; a later failed attempt cannot hide it. */
export function facebookUploadIndex(rows: FacebookUpload[]) {
  const byClip = new Map<string,FacebookUpload>();
  const byHash = new Map<string,FacebookUpload>();
  const prefer = (old: FacebookUpload | undefined, row: FacebookUpload) =>
    !old || strength(row)>strength(old) || (strength(row)===strength(old) &&
      (row.created_at || '')>(old.created_at || '')) ? row : old;
  for (const row of rows) {
    const key=facebookClipKey(row.job_id,row.clip_url);
    byClip.set(key,prefer(byClip.get(key),row));
    if (row.sha256) byHash.set(row.sha256,prefer(byHash.get(row.sha256),row));
  }
  for (const [key,row] of byClip) if (row.sha256) byClip.set(key,byHash.get(row.sha256)!);
  return {byClip,byHash,rows:[...new Map([...byClip.values()].map(row=>[row.id,row])).values()]};
}

export function pendingFacebookProductions(productions: FacebookProduction[], index: ReturnType<typeof facebookUploadIndex>) {
  const seen=new Set<string>();
  return productions.map(({job,results})=>({results,job:{...job,clips:job.clips.filter(clip=>{
    const post=index.byClip.get(facebookClipKey(job.id,clip.url));
    if(post&&(confirmedFacebookUpload(post)||(post.kind==='story'&&post.recovery_status==='skipped')))return false;
    const identity=post?`upload:${post.id}`:facebookClipKey(job.id,clip.url);
    if(seen.has(identity))return false;
    seen.add(identity);return true;
  })}})).filter(({job})=>job.clips.length || ['queued','running'].includes(job.status));
}
