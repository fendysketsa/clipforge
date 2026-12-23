import {WIDTH, HEIGHT, drawActor, drawForegroundShoulder, drawGrip, drawProp, drawTable, makeBackdrop}
  from './film-illustration.mjs';

const canvas = document.querySelector('canvas');
const ctx = canvas.getContext('2d', {alpha:false});
const response = await fetch('./film.json');
if (!response.ok) throw new Error('Screenplay frame manifest is missing');
const data = await response.json();
const portraits = new Image();
portraits.src = './film-portraits.png';
const bodies = new Image();
bodies.src = './film-bodies.png';
await Promise.all([portraits.decode(), bodies.decode()]);
const first = data.frames[0].production_scene;
const backdrop = makeBackdrop(first.setting, first.time_of_day, data.suspense);
const {width,height} = canvas;
const portrait = width < height;
const base = Math.max(width/WIDTH,height/HEIGHT);
const limit = (value, min, max)=>Math.max(min,Math.min(max,value));
const smooth = value=>value*value*(3-2*value);
const easeInOutCubic = t => {
  t = Math.max(0, Math.min(1, t));
  return t < .5 ? 4*t*t*t : 1 - Math.pow(-2*t+2,3)/2;
};

const mask = ctx.createRadialGradient(width*.5,height*.48,Math.min(width,height)*.29,
  width*.5,height*.48,Math.hypot(width,height)*.59);
mask.addColorStop(0,'#211c3300');
mask.addColorStop(.72,'#211c331c');
mask.addColorStop(1,'#16162777');
ctx.imageSmoothingEnabled=true;
ctx.imageSmoothingQuality='high';

function camera(model) {
  const {direction_frame:direction,actors,object:prop} = model;
  const lead = actors.find(actor=>actor.id===direction.lead)??actors[0];
  const positions = actors.map(actor=>actor.x);
  const left=Math.min(...positions), right=Math.max(...positions);
  const group = (left+right)/2;
  const close = direction.camera==='close'||direction.camera==='reaction';
  const partner = actors.filter(actor=>actor.id!==lead.id)
    .sort((a,b)=>Math.abs(a.x-lead.x)-Math.abs(b.x-lead.x))[0];
  const shoulder = direction.camera==='over_shoulder'&&partner;
  const insert = direction.camera==='insert'&&prop.kind!=='none';
  let zoom=direction.camera==='wide'?1.0:portrait?1.09:1.27;
  let x=group, y=portrait?496:489, visible=actors;
  if (direction.camera==='medium') {
    zoom=portrait?1.43:1.65;
    x=lead.x; y=478;
  }
  if(close||shoulder){
    zoom=portrait?1.72:2.20;
    x=lead.x + (group-lead.x)*(shoulder?.19:portrait?.05:.12);
    y=453;
    // Do not present a fragment of the second face as a second subject.
    // The shadow, background and lead are still drawn in the same viewport.
    if(shoulder||portrait) visible=[lead];
  }
  if (insert) {
    // A silent insert composes the object and table as their own shot.
    zoom=portrait?2.03:2.28;
    x=prop.x; y=prop.y+19;
    visible=[];
  }
  const t=easeInOutCubic(limit(direction.shot_progress,0,1));
  if(direction.move==='push_in') zoom*=1+t*.054;
  if(direction.move==='pull_out') zoom*=1.065-t*.063;
  if(direction.move==='pan_left') x-=t*36;
  if(direction.move==='pan_right') x+=t*36;
  if(direction.move==='drift_up') y-=t*23;
  if(direction.move==='tilt_down') y+=t*23;
  // Preserve the headroom and side margins for conversation coverage on both ratios.
  if (['wide','two_shot'].includes(direction.camera) && right-left < 560) {
    const margin=114;
    const maxZoom=width/(base*(right-left+margin*2));
    zoom=Math.min(zoom,Math.max(1,maxZoom));
    const space=width/(base*zoom)/2;
    if(space>=(right-left)/2+margin) x=limit(x,right+margin-space,left-margin+space);
  }
  const scale=base*zoom, halfW=width/scale/2, halfH=height/scale/2;
  return {scale,x:limit(x,halfW,WIDTH-halfW),y:limit(y,halfH,HEIGHT-halfH),visible,shoulder};
}

function dust(seconds) {
  if(!['dusk','dawn'].includes(first.time_of_day)) return;
  ctx.fillStyle='#f0c3a3aa';
  for(let i=0;i<22;i++){
    const x=245+(i*71)%670+Math.cos(seconds*.44+i)*19;
    const y=191+(i*83)%403+Math.sin(seconds*.56+i)*19;
    const r=.8+(i%5)*.29;
    ctx.beginPath();ctx.ellipse(x,y,r,r*.68,0,0,2*Math.PI);ctx.fill();
  }
}

function draw(second) {
  const frameIndex=limit(Math.round(second*data.fps),0,data.frames.length-1);
  const model=data.frames[frameIndex].production_scene;
  const {x,y,scale,visible,shoulder}=camera(model);
  const seconds=second+data.timelineOffsetSeconds;
  ctx.resetTransform();
  ctx.fillStyle='#383952';ctx.fillRect(0,0,width,height);
  ctx.save();
  ctx.setTransform(scale,0,0,scale,width/2-x*scale,height/2-y*scale);
  if(backdrop.vista){
    ctx.save();
    ctx.beginPath();ctx.rect(247,145,680,316);ctx.clip();
    const drift=limit((800-x)*.035,-13,13);
    ctx.drawImage(backdrop.vista,233+drift,145);
    ctx.restore();
  }
  ctx.drawImage(backdrop.canvas,0,0);
  drawTable(ctx,model.object);
  for(const actor of visible) drawActor(ctx,actor,portraits,bodies);
  if(!model.object.owner || visible.some(actor=>actor.id===model.object.owner)) {
    drawProp(ctx,model.object);
    for(const actor of visible) drawGrip(ctx,actor,bodies);
  }
  dust(seconds);
  if(shoulder){
    const side=shoulder.x<x?-1:1;
    drawForegroundShoulder(ctx,shoulder,x+side*width/(2*scale),side,portraits,bodies);
  }
  ctx.restore();
  ctx.fillStyle=mask;ctx.fillRect(0,0,width,height);
}

window.TOTAL=data.durationSeconds;
window.renderAt=draw;
window.ready=Promise.resolve().then(()=>draw(0));
