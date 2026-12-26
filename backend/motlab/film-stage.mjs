import {WIDTH, HEIGHT, drawActor, drawForegroundShoulder, drawGrip, drawProp, drawTable, makeBackdrop}
  from './film-illustration.mjs';
import {villageLayers, windLeaves} from './film-illustration.mjs';
import {drawCartoonActor, drawCartoonShoulder} from './film-cartoon.mjs';

const canvas = document.querySelector('canvas');
const ctx = canvas.getContext('2d', {alpha:false});
let data = window.filmData;
if (!data) {
  const response = await fetch('./film.json');
  if (!response.ok) throw new Error('Screenplay frame manifest is missing');
  data = await response.json();
}
const portraits = new Image();
const bodies = new Image();
if (!data.cinematic) {
  portraits.src = './film-portraits.png';
  bodies.src = './film-bodies.png';
  await Promise.all([portraits.decode(), bodies.decode()]);
}
const first = data.frames[0].production_scene;
const village = data.village ? new Image() : null;
if (village) {
  village.src = './village.png';
  await village.decode();
}
const backdrop = makeBackdrop(first.setting, first.time_of_day, data.suspense);
const layers = data.cinematic && first.setting === 'street' ? villageLayers(first.time_of_day) : null;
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
  const extreme = direction.camera==='extreme_close';
  const pov = direction.camera==='pov';
  const wide = direction.camera==='wide'||direction.camera==='establishing';
  const close = direction.camera==='close'||direction.camera==='reaction'||extreme||pov;
  const partner = actors.filter(actor=>actor.id!==lead.id)
    .sort((a,b)=>Math.abs(a.x-lead.x)-Math.abs(b.x-lead.x))[0];
  const shoulder = direction.camera==='over_shoulder'&&partner;
  const insert = direction.camera==='insert'&&prop.kind!=='none';
  let zoom=wide?1.0:portrait?1.09:1.27;
  let x=group, y=portrait?506:489, visible=actors;
  if (portrait && actors.some(actor=>actor.motion==='walk_together')) {
    y=479;
    zoom=1.08;
  }
  if (direction.camera==='medium') {
    zoom=portrait?1.43:1.65;
    x=lead.x; y=478;
    if (data.cinematic && portrait) visible=[lead];
  }
  if(close||shoulder){
    zoom=extreme?(portrait?2.36:2.8):pov?(portrait?1.53:1.83):portrait?1.86:2.20;
    x=lead.x + (group-lead.x)*(shoulder?.19:portrait?.22:.12);
    y=extreme?391:portrait?421:453;
    // Do not present a fragment of the second face as a second subject.
    // The shadow, background and lead are still drawn in the same viewport.
    if(shoulder||portrait||pov||extreme) visible=[lead];
  }
  if (insert) {
    // A silent insert composes the object and table as their own shot.
    zoom=portrait?2.03:2.28;
    x=prop.x; y=prop.y+19;
    visible=[];
  }
  const t=easeInOutCubic(limit(direction.shot_progress,0,1));
  if(data.cinematic && wide && !portrait) {
    x = 800;
    zoom = 1;
  }
  if(data.cinematic && direction.camera==='medium' && !portrait) {
    x = lead.x + (group-lead.x)*.52;
  }
  if(direction.move==='push_in') zoom*=1+t*.054;
  if(direction.move==='pull_out') zoom*=1.065-t*.063;
  if(direction.move==='pan_left') x-=t*36;
  if(direction.move==='pan_right') x+=t*36;
  if(direction.move==='drift_up') y-=t*23;
  if(direction.move==='tilt_down') y+=t*23;
  // Preserve the headroom and side margins for conversation coverage on both ratios.
  if ((wide||direction.camera==='two_shot') && right-left < 560) {
    const margin=102;
    const maxZoom=width/(base*(right-left+margin*2));
    zoom=Math.min(zoom,Math.max(1,maxZoom));
    const space=width/(base*zoom)/2;
    if(space>=(right-left)/2+margin) x=limit(x,right+margin-space,left-margin+space);
  }
  const scale=base*zoom, halfW=width/scale/2, halfH=height/scale/2;
  const blur=direction.move==='rack_focus'?1.8*t:0;
  return {scale,x:limit(x,halfW,WIDTH-halfW),y:limit(y,halfH,HEIGHT-halfH),visible,shoulder,blur};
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
  const frameIndex=limit(Math.round((second+(data.cinematic?.poseOffset ?? 0))*data.fps),0,data.frames.length-1);
  const model=data.frames[frameIndex].production_scene;
  const {x,y,scale,visible,shoulder,blur}=camera(model);
  const seconds=second+data.timelineOffsetSeconds;
  ctx.resetTransform();
  ctx.fillStyle='#383952';ctx.fillRect(0,0,width,height);
  ctx.save();
  ctx.setTransform(scale,0,0,scale,width/2-x*scale,height/2-y*scale);
  if(blur) ctx.filter=`blur(${blur}px)`;
  if(layers){
    ctx.drawImage(layers.far, (800-x)*.036-45, 0);
    ctx.drawImage(layers.middle, (800-x)*.016-26, 0);
  } else if(backdrop.vista){
    ctx.save();
    ctx.beginPath();ctx.rect(247,145,680,316);ctx.clip();
    const drift=limit((800-x)*.035,-13,13);
    ctx.drawImage(backdrop.vista,233+drift,145);
    ctx.restore();
  }
  if (layers) {
    const glow = ctx.createLinearGradient(0,640,0,900);
    glow.addColorStop(0,'#2d3a3700');
    glow.addColorStop(1,'#34393842');
    ctx.fillStyle=glow; ctx.fillRect(0,640,WIDTH,260);
  } else if (village && portrait) {
    // Track the walkers by receding the scenery, preserving the dirt path
    // beneath their feet.
    const travel = model.direction_frame.travel || 0;
    const factor = 1 + .16*Math.exp(-travel*.28);
    const h = HEIGHT*factor, w = h*village.width/village.height;
    const left = WIDTH/2-w/2, top = (HEIGHT-h)*.66;
    ctx.drawImage(village,left,top,w,h);
  } else {
    ctx.drawImage(backdrop.canvas,0,0);
  }
  if(blur) ctx.filter='none';
  drawTable(ctx,model.object);
  for(const actor of visible) {
    if(data.cinematic) drawCartoonActor(ctx,actor);
    else drawActor(ctx,actor,portraits,bodies,model.direction_frame.progress);
  }
  if(!model.object.owner || visible.some(actor=>actor.id===model.object.owner)) {
    drawProp(ctx,model.object);
    if(!data.cinematic) for(const actor of visible) drawGrip(ctx,actor,bodies);
  }
  if (layers) windLeaves(ctx, seconds, data.cinematic);
  else dust(seconds);
  if(shoulder){
    const side=shoulder.x<x?-1:1;
    const edge=x+side*width/(2*scale);
    if(data.cinematic) drawCartoonShoulder(ctx,shoulder,edge,side);
    else drawForegroundShoulder(ctx,shoulder,edge,side,portraits,bodies);
  }
  ctx.restore();
  ctx.fillStyle=mask;ctx.fillRect(0,0,width,height);
}

window.TOTAL=data.durationSeconds;
window.renderAt=draw;
window.ready=Promise.resolve().then(()=>{
  if (window.filmClock) window.filmClock.attach(draw);
  else draw(0);
});
