import {figureFor, paintArm, paintLeg, paintTorso, torsoShift} from './film-body.mjs';

// Original, layered 2D illustrations for ClipForge's screenplay renderer.
export const WIDTH = 1600, HEIGHT = 900, GROUND = 742;
const INK = '#252b40';
const PORTRAITS = [
  {x: 294, base: 473, lips: [294, 328, 43], eyes: [[244, 229], [343, 226]], skin: '#db9569'},
  {x: 264, base: 483, lips: [262, 320, 45], eyes: [[206, 219], [317, 218]], skin: '#d99068'},
  {x: 271, base: 486, lips: [273, 354, 42], eyes: [[218, 249], [320, 248]], skin: '#df9b76'},
  {x: 286, base: 484, lips: [286, 314, 52], eyes: [[231, 209], [333, 208]], skin: '#b97757'},
  {x: 262, base: 486, lips: [262, 332, 46], eyes: [[208, 212], [313, 213]], skin: '#ca8c69'},
  {x: 260, base: 485, lips: [261, 322, 49], eyes: [[206, 211], [312, 212]], skin: '#c1845f'},
];
const palettes = {
  day:   {wall:['#94a899','#526f73'],floor:['#8f7d75','#575670'],sky:['#89c5ce','#f2d5ad'],ridge:'#779ca7',light:'#ffe1ab',wood:'#927064'},
  dawn:  {wall:['#9795a5','#575e79'],floor:['#847587','#4f506d'],sky:['#9b97d1','#ffc191'],ridge:'#8b82a3',light:'#ffdbb1',wood:'#825f66'},
  dusk:  {wall:['#72748d','#3d5261'],floor:['#78677b','#3c4260'],sky:['#9271aa','#ffb57d'],ridge:'#7d6e96',light:'#ffd4aa',wood:'#94615d'},
  night: {wall:['#465570','#29354e'],floor:['#4c4f70','#2b3250'],sky:['#2f3e68','#68769b'],ridge:'#465e83',light:'#babef1',wood:'#62546d'},
};

export function color(ctx, run) { ctx.save(); run(); ctx.restore(); }
function grad(ctx, y1, y2, a, b) {
  const value = ctx.createLinearGradient(0,y1,0,y2);
  value.addColorStop(0,a);
  value.addColorStop(1,b);
  return value;
}
export function path(ctx, commands, fill, edge = null, width = 2.4) {
  const shape = new Path2D(commands);
  if (fill) { ctx.fillStyle=fill; ctx.fill(shape); }
  if (edge) { ctx.strokeStyle=edge; ctx.lineWidth=width; ctx.stroke(shape); }
}
function box(ctx, x, y, w, h, fill, edge = null, radius = 0) {
  ctx.beginPath();
  ctx.roundRect(x,y,w,h,radius);
  ctx.fillStyle=fill;
  ctx.fill();
  if (edge) { ctx.strokeStyle=edge;ctx.lineWidth=2;ctx.stroke(); }
}
function line(ctx, points, stroke, width = 2) {
  ctx.beginPath();
  points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
  ctx.strokeStyle=stroke;
  ctx.lineWidth=width;
  ctx.stroke();
}
export function oval(ctx,x,y,rx,ry,fill,edge = null, width = 2) {
  ctx.beginPath();
  ctx.ellipse(x,y,Math.max(.2,rx),Math.max(.2,ry),0,0,Math.PI*2);
  ctx.fillStyle=fill;
  ctx.fill();
  if(edge){ctx.strokeStyle=edge;ctx.lineWidth=width;ctx.stroke();}
}
function glow(ctx,x,y,r,light,opacity=1) {
  const lamp = ctx.createRadialGradient(x,y,2,x,y,r);
  lamp.addColorStop(0,light);
  lamp.addColorStop(.3,light+'65');
  lamp.addColorStop(1,light+'00');
  color(ctx,()=>{
    ctx.globalAlpha *= opacity;
    ctx.fillStyle=lamp;
    ctx.fillRect(x-r,y-r,r*2,r*2);
  });
}
function speckle(ctx,w,h) {
  let seed=682195;
  const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  for(let i=0;i<5800;i++){
    ctx.fillStyle=i%3===0?'#e8d2ca19':'#131b3417';
    ctx.fillRect(rand()*w,rand()*h,.6+rand()*2.8,.5+rand()*1.7);
  }
}

function landscape(ctx, x, y, w, h, p, night) {
  color(ctx,()=>{
    ctx.translate(x,y);
    ctx.scale(w/620,h/280);
    const frame=new Path2D();
    frame.rect(0,0,620,280);
    ctx.clip(frame);
    box(ctx,0,0,620,280,grad(ctx,0,280,...p.sky));
    glow(ctx,288,157,124,p.light);
    oval(ctx,288,154,night?22:34,night?22:34,p.light);
    path(ctx,'M0 197 Q83 119 155 181 Q201 216 271 184 Q346 144 391 166 Q463 214 518 179 Q557 158 620 161 V280 H0Z',p.ridge);
    path(ctx,'M0 225 Q74 181 124 212 Q193 241 254 210 Q331 182 401 222 Q475 243 543 207 Q579 196 620 208 V280 H0Z','#586c83');
    for(let i=0;i<12;i++){
      const left=17+i*54, roof=244-((i*29)%41);
      path(ctx,`M${left-6} ${roof+4} l22 -22 l25 22 v63 h-45z`, i%2?'#48536c':'#505977');
      box(ctx,left+7,roof+15,7,13,night?'#e5ae83':'#a2a6a6');
    }
    if(night){
      for(let i=0;i<18;i++) oval(ctx,(i*83)%620,18+(i*29)%94,1.4,1.4,'#e1d0e8b0');
    }else{
      path(ctx,'M36 84 Q105 65 141 77 T274 73 Q249 86 152 86Z','#ffd8b76b');
      path(ctx,'M432 96 Q484 76 521 86 T603 89 Q557 100 488 101Z','#ffdbc46a');
    }
  });
}

function shelf(ctx,x,y,w) {
  box(ctx,x,y,w,320,'#4a3e57',INK,7);
  box(ctx,x+14,y+15,w-28,289,'#364157');
  for(let row=0;row<3;row++){
    const baseline=y+105+row*97;
    for(let i=0;i<8;i++){
      const h=32+(i*37+row*23)%43, left=x+20+i*(w-40)/8;
      box(ctx,left,baseline-h,18+(i%3)*3,h,['#cc9476','#657f82','#a786a0','#d4bb8f'][i%4],null,2);
      line(ctx,[[left+4,baseline-h+11],[left+12,baseline-h+11]],'#ece0c188',2);
    }
    box(ctx,x+9,baseline,w-18,9,'#977470');
  }
}

function desk(ctx,x,y,scale,wall) {
  color(ctx,()=>{
    ctx.translate(x,y);
    ctx.scale(scale,scale);
    path(ctx,'M-78 1 H89 L99 14 H-88Z','#ba8c78',INK);
    box(ctx,-88,14,188,13,'#77596c');
    path(ctx,'M-78 27 h9 l-3 109 h-10z M80 27 h9 l4 109 h-11z',wall,INK);
    path(ctx,'M-28 33 H35 V101 H-26Z','#4d536d',INK);
    path(ctx,'M-37 101 H48 L54 109 H-45Z','#726680',INK);
  });
}

function windowFrame(ctx) {
  const x=247,y=145,w=680,h=316;
  box(ctx,x-12,y-11,w+24,h+23,'#35364c',INK,8);
  ctx.clearRect(x,y,w,h);
  color(ctx,()=>{
    ctx.beginPath();ctx.rect(x,y,w,h);ctx.clip();
    path(ctx,'M265 463 L422 146 H480 L321 463Z M544 463 L697 145 H734 L584 463Z','#f3c5ad22');
    for(let index=0;index<3;index++){
      box(ctx,x+(index+1)*w/4-4,y,10,h,'#3c3c59');
      line(ctx,[[x+(index+1)*w/4+6,y],[x+(index+1)*w/4+6,y+h]],'#e1a68b9c',2);
    }
    box(ctx,x,y+177,w,8,'#4f4965');
    line(ctx,[[x,y+185],[x+w,y+185]],'#d1a38785',3);
  });
  box(ctx,x-21,y+h-2,w+44,17,'#a37a77',INK,3);
  line(ctx,[[x-13,y+h+2],[x+w+10,y+h+2]],'#e2b69eaa',3);
}

function street(ctx,p,night) {
  landscape(ctx,0,30,1600,535,p,night);
  const facades=['#735a75','#7b657f','#536d82','#987784','#607184'];
  for(let i=0;i<5;i++){
    const x=i*319,y=111+(i*53)%98;
    path(ctx,`M${x-10} ${y+16} l23 -33 H${x+286} l34 33 V${y+31} H${x-10}Z`,'#3d405a',INK);
    box(ctx,x,y+29,315,430,facades[i],INK);
    for(let j=0;j<4;j++){
      box(ctx,x+31+j*71,y+84,46,69,'#3e465e',INK,2);
      box(ctx,x+36+j*71,y+89,36,58,night?'#dba379':'#977589');
      line(ctx,[[x+53+j*71,y+88],[x+53+j*71,y+151]],'#4b4d69',4);
    }
    box(ctx,x+31,y+235,105,190,'#48475c');
    box(ctx,x+156,y+257,121,150,'#535469');
    path(ctx,`M${x+145} ${y+245} h144 l-16 -31 h-111z`,'#b77b79',INK);
  }
  box(ctx,0,606,1600,35,'#9d7984');
  line(ctx,[[0,637],[1600,637]],'#444761',5);
  for(let i=0;i<9;i++){
    path(ctx,`M${i*189-20} 675 q35 -9 100 2 q-62 14 -106 4z`,'#b5a1b145');
  }
  line(ctx,[[240,627],[240,230],[285,207]],'#3e4058',8);
  path(ctx,'M272 214 h43 l-8 12 h-27z',p.light,INK);
  glow(ctx,293,218,113,p.light,.34);
}

export function villageLayers(time) {
  function layer(pad) {
    const canvas = document.createElement('canvas');
    canvas.width = WIDTH+pad*2;
    canvas.height = HEIGHT;
    const ctx = canvas.getContext('2d');
    ctx.translate(pad, 0);
    ctx.lineJoin = 'round';
    return [canvas, ctx];
  }
  const [far,sky] = layer(45);
  const [middle,ctx] = layer(26);
  const golden = time==='dusk'||time==='dawn';
  const night = time==='night';
  box(sky,-46,0,1692,900,grad(sky,0,620,...(golden?['#696b87','#f9c189']:night?['#202843','#697890']:['#76a6ad','#efe0b7'])));
  glow(sky,1192,215,265,night?'#b8d4ed':'#ffe4ac',.8);
  oval(sky,1192,215,43,43,night?'#e1e5d3':'#fff0c7');
  for (let i=0;i<8;i++) {
    const x = i*240-84, y = 144+(i*79)%132;
    path(sky,`M${x-65} ${y} q90 -22 185 2 q-68 13 -185 -2z`,golden?'#ffd1a46e':'#e2dfd066');
  }
  path(sky,'M-46 424 Q220 264 438 387 Q657 460 844 342 T1260 355 Q1480 279 1646 344 V900 H-46Z',golden?'#a18c89':'#748a86');
  path(sky,'M-46 488 Q240 332 493 468 Q615 527 934 421 T1646 443 V900 H-46Z',golden?'#787e73':'#536d67');
  box(ctx,-26,502,1652,400,grad(ctx,515,900,...(night?['#596b6e','#414f5f']:['#9b956e','#b78b68'])));
  path(ctx,'M-26 621 Q451 533 916 593 T1626 549 V900 H-26Z',grad(ctx,571,900,...(night?['#867985','#646375']:['#f0c099','#c7987b'])));
  path(ctx,'M-26 623 Q451 535 916 595 T1626 551',null,night?'#bd9c9177':'#ffe1ab',3);
  for(let i=0;i<110;i++){
    const x = -26+(i*167)%1652, y = 620+(i*37)%280, w = 4+(i*13)%35;
    line(ctx,[[x,y],[x+w,y-1]],i%2?'#795b563f':'#ffe1b467',1+i%3);
  }
  for (const [x,y,s] of [[-15,474,.76],[232,471,.75],[467,474,.77],[1002,484,.9],[1354,477,.82],[1566,478,.72]]) {
    color(ctx,()=>{
      ctx.translate(x,y); ctx.scale(s,s);
      path(ctx,'M12 78 L300 72 L410 156 L108 165Z','#6d5d6330');
      box(ctx,14,-118,257,185,'#b69078',null,3);
      path(ctx,'M271 -118 l54 27 v148 l-54 10Z','#8a736b');
      const roof=grad(ctx,-192,-118,'#714d57','#a87964');
      path(ctx,'M-10 -113 L112 -199 L291 -126 L340 -83 L269 -105 L103 -168 L6 -104Z',roof,'#593f49',3);
      for(let j=0;j<6;j++) line(ctx,[[7+j*17,-124-j*10],[271+j*4,-116+j*3]],'#e3a38444',2);
      box(ctx,37,-70,45,49,'#556966','#634b50',3);
      box(ctx,163,-70,50,49,'#556966','#634b50',3);
      box(ctx,107,-57,38,125,'#655052');
      line(ctx,[[61,-68],[61,-24]],'#dcb496',3);
      line(ctx,[[187,-68],[187,-24]],'#dcb496',3);
      box(ctx,100,65,56,7,'#c3a188');
    });
  }
  for (const [x,y,s] of [[76,583,1.1],[380,554,.82],[761,549,1.24],[1282,553,1.23],[1520,539,.87]]) {
    color(ctx,()=>{
      ctx.translate(x,y); ctx.scale(s,s);
      path(ctx,'M0 0 Q99 11 217 103 Q155 92 -5 13Z','#543c4c38');
      path(ctx,'M-12 4 Q10 -36 -7 -136 L-23 -199 L-5 -198 L12 -147 L52 -189 L62 -182 L21 -113 Q17 -54 28 4Z','#624b50');
      for(let j=0;j<13;j++){
        const cx = -87+(j*51)%177, cy = -133-(j*87)%126;
        oval(ctx,cx,cy,48+j%6*5,30+j%5*5,['#505f59','#5b6e5b','#73806a','#8b8968'][j%4]);
      }
    });
  }
  return {far,middle};
}

export function windLeaves(ctx, seconds, {seed, wind}) {
  if (!wind) return;
  for(let i=0;i<22;i++){
    const phase = (seed*17+i*37)%211;
    const x = ((phase*29+seconds*(32+i%5*8)*wind)%1740)-70;
    const y = 340+(phase*11)%440+Math.sin(seconds*1.4+i)*24;
    color(ctx,()=>{
      ctx.translate(x,y);
      ctx.rotate(seconds*(.8+i%3*.3)+i);
      const size = 2+i%5;
      path(ctx,`M${-size} 0 Q0 ${-size} ${size} 0 Q0 ${size*.6} ${-size} 0Z`,
           ['#f1b673db','#c48059dd','#e8ca8add','#887e57dd'][i%4]);
    });
  }
}

export function makeBackdrop(setting, time, suspense) {
  const canvas = document.createElement('canvas');
  canvas.width=WIDTH;canvas.height=HEIGHT;
  const ctx=canvas.getContext('2d');
  ctx.lineJoin='round';ctx.lineCap='round';
  const p=palettes[time]??palettes.day, night=time==='night';
  box(ctx,0,0,WIDTH,HEIGHT,grad(ctx,0,605,...p.wall));
  box(ctx,0,590,WIDTH,310,grad(ctx,590,900,...p.floor));
  if(setting==='street'){
    street(ctx,p,night);
  }else{
    path(ctx,'M0 21 H1600 V89 Q865 76 184 117 L0 130Z','#26394c40');
    path(ctx,'M0 501 Q784 536 1600 499 V594 H0Z','#2c405067');
    for(let i=0;i<11;i++) box(ctx,i*151+13,507,129,73,'#66728526');
    line(ctx,[[0,505],[1600,505]],'#2a3f58c4',5);
    line(ctx,[[0,509],[1600,509]],'#d7b1a16b',2);
    line(ctx,[[0,594],[1600,594]],'#2b354a',8);
    windowFrame(ctx);
    if(setting==='school'){
      box(ctx,1010,184,458,264,'#a17c7c',INK,8);
      box(ctx,1020,195,438,238,grad(ctx,198,438,'#3f676b','#30485c'),null,4);
      line(ctx,[[1041,416],[1441,416]],'#93b0aa55',2);
      path(ctx,'M1052 334 l49 -78 l53 78 z M1201 267 q53 7 85 -5 M1201 296 q64 6 114 -1 M1201 325 q73 5 126 -6',null,'#c3d2bd94',4);
      box(ctx,1049,437,415,10,'#c69889');
      desk(ctx,1223,560,.92,'#53536e');
      desk(ctx,187,545,.77,'#555b72');
      for(let i=0;i<4;i++) box(ctx,1258+i*4,545-i*6,52-i*4,5,['#937889','#cfa98c','#5d9a97','#684e72'][i]);
    }else if(setting==='canteen'){
      box(ctx,1060,198,390,115,'#6d4f65',INK,5);
      for(let i=0;i<5;i++) box(ctx,1091+i*64,221,51,12,'#d1aa9a',null,4);
      box(ctx,1070,469,444,129,'#845b72',INK);
      box(ctx,1056,457,469,20,'#bf947d',INK);
      for(let i=0;i<4;i++) oval(ctx,1102+i*87,456,34,6,'#d3b8a1',INK,1.4);
    }else{
      shelf(ctx,1150,218,293);
      if(setting==='home'){
        box(ctx,58,466,257,114,'#8b718a',INK,17);
        box(ctx,65,519,250,63,'#b997ac',INK,12);
        path(ctx,'M108 505 l62 -6 l3 41 l-66 3z','#d2a78a',INK,1.5);
      }else{
        desk(ctx,147,523,.87,'#536078');
        box(ctx,116,456,74,46,'#374056',INK,5);
        box(ctx,123,462,60,34,'#77939b');
      }
    }
    color(ctx,()=>{
      ctx.globalCompositeOperation='screen';
      const light=ctx.createLinearGradient(231,416,935,840);
      light.addColorStop(0,p.light+'38');light.addColorStop(.62,p.light+'13');light.addColorStop(1,p.light+'00');
      path(ctx,'M248 390 H922 L1408 853 H503Z',light);
    });
  }
  for(let i=0;i<9;i++) line(ctx,[[624+i*43,603],[-698+i*391,900]],'#2c30494a',2);
  for(const y of [636,677,745,850]) line(ctx,[[0,y],[1600,y]],'#c5a3aa35',2);
  speckle(ctx,WIDTH,HEIGHT);
  if(suspense){
    box(ctx,0,0,WIDTH,HEIGHT,grad(ctx,50,HEIGHT,'#1b24326c','#321a3e35'));
    glow(ctx,329,298,244,'#c7b3de',.17);
  }
  const vista=setting==='street'?null:document.createElement('canvas');
  if(vista){
    vista.width=708;vista.height=316;
    landscape(vista.getContext('2d'),0,0,708,316,p,night);
  }
  return {canvas,vista};
}

export function propPosition(prop) { return [prop.x,prop.y]; }

export function drawTable(ctx,prop) {
  if(prop.kind==='none') return;
  color(ctx,()=>{
    ctx.translate(prop.table_x,prop.table_y);
    oval(ctx,2,131,112,14,'#24273f47');
    path(ctx,'M-82 0 h163 l22 18 H-103Z','#be8c76',INK);
    box(ctx,-103,18,206,12,'#835d70',INK,1);
    path(ctx,'M-91 30 h13 l-4 105 h-14z M80 30 h14 l6 105 h-14z','#745568',INK);
    line(ctx,[[-92,23],[92,23]],'#e1b39770',2);
    line(ctx,[[-78,7],[-19,7],[12,8],[84,7]],'#e6bb948d',1.5);
  });
}

export function drawProp(ctx,prop) {
  if(prop.kind==='none') return;
  const [x,y]=propPosition(prop);
  color(ctx,()=>{
    ctx.translate(x,y);
    ctx.rotate(prop.rotation);
    ctx.scale(prop.scale,prop.scale);
    switch(prop.kind){
      case 'book': case 'cards':
        path(ctx,'M-43 -9 L30 -11 L46 -4 L41 10 L-40 12Z','#efddad',INK);
        path(ctx,'M-44 -12 L32 -14 L47 -5 L-40 -2Z','#4f8881',INK);
        path(ctx,'M-45 -11 L-39 -2 L-39 12 L-46 8Z','#346364',INK,1.5);
        line(ctx,[[-31,5],[37,4]],'#a48883',1.6);
        path(ctx,'M-15 -10 l37 -1 l10 4 l-41 1z','#d5b586',null);
        break;
      case 'phone':
        box(ctx,-29,-11,58,23,'#323952',INK,6);
        box(ctx,-23,-8,46,15,'#7697a7',null,4);
        line(ctx,[[-19,-6],[3,-6]],'#cedbe2ac');
        break;
      case 'coin':
        oval(ctx,0,0,14,9,'#dfb26b',INK);
        oval(ctx,0,0,8,5,'#a97662');
        break;
      case 'cup':
        path(ctx,'M21 -13 Q49 -15 38 8 Q29 18 21 14 L23 8 Q37 9 31 -5 L22 -5Z','#ba7e79',INK);
        path(ctx,'M-23 -14 Q0 -24 23 -14 L19 19 Q0 28 -18 19Z','#dfa187',INK);
        oval(ctx,0,-14,22,6,'#815e68',INK);
        break;
      case 'box':
        box(ctx,-37,-22,74,44,'#b88567',INK,2);
        path(ctx,'M-38 -14 l9 -21 h57 l10 21z','#c8a289',INK);
        box(ctx,-6,-34,12,42,'#e0b793');
        break;
      case 'broom':
        line(ctx,[[0,22],[16,-46]],'#875c60',7);
        path(ctx,'M-7 10 h18 l10 34 q-29 8 -40 0z','#c49971',INK);
        break;
      case 'sign':
        box(ctx,-30,-27,60,37,'#849a90',INK,3);
        line(ctx,[[0,11],[0,33]],'#624454',6);
        break;
      case 'lamp':
        glow(ctx,0,-15,125,'#ffd2a3',.24);
        path(ctx,'M-32 0 l12 -37 h43 L32 0Z','#f7c795',INK);
        line(ctx,[[0,0],[0,24]],'#794e59',6);
        oval(ctx,0,24,18,5,'#745769',INK);
        break;
    }
  });
}

function portraitSlot(actor) {
  return Number.isInteger(actor.portrait) ? actor.portrait : 4;
}

function paintPortrait(ctx, atlas, slot) {
  const column=slot%3, row=Math.floor(slot/3), art=PORTRAITS[slot];
  ctx.drawImage(atlas,column*512,row*512,512,512,-art.x,-art.base,512,512);
}

export function drawGrip(ctx,actor,bodies) {
  const p=actor.body_pose, figure=figureFor(portraitSlot(actor));
  color(ctx,()=>{
    ctx.translate(actor.x,GROUND);
    const here=([x,y])=>[x-actor.x,y-GROUND];
    p.arms.forEach((arm,index)=>{
      if(arm.attached) paintArm(ctx,bodies,figure,arm,index,p,here,true);
    });
  });
}

export function drawForegroundShoulder(ctx,actor,edge,side,portraits,bodies) {
  const p=actor.body_pose, slot=portraitSlot(actor), figure=figureFor(slot);
  color(ctx,()=>{
    ctx.translate(edge,p.offset+540);
    ctx.scale(-side*1.5,1.5);
    ctx.translate(-19,-figure.neckline+15);
    paintTorso(ctx,bodies,figure);
    ctx.translate(0,figure.neckline);
    ctx.scale(.214,.214);
    paintPortrait(ctx,portraits,slot);
  });
}

function face(ctx, actor, atlas, neckline) {
  const p=actor.body_pose, [open,round,spread]=p.mouth;
  const stress=Math.max(-1,Math.min(1,p.stress??0));
  const attention=Math.max(0,Math.min(1,p.attention??.5));
  const slot=portraitSlot(actor), art=PORTRAITS[slot];
  ctx.translate(p.gaze*5*attention,neckline);
  ctx.rotate(p.tilt*.025+stress*.045);
  ctx.scale(.214*(1-.12*Math.abs(p.gaze)*attention),.214);
  paintPortrait(ctx,atlas,slot);

  // Shift the painted iris within the eye opening. Keep the eye socket,
  // glasses and brow fixed while the actor tracks the other speaker.
  if (p.gaze && p.blink >= .61) {
    const shift = p.gaze * attention * 9;
    for (const [eyeX,eyeY] of art.eyes) {
      const x=eyeX-art.x, y=eyeY-art.base;
      color(ctx,()=>{
        ctx.beginPath();
        ctx.ellipse(x,y,20,9,0,0,Math.PI*2);
        ctx.clip();
        ctx.translate(shift,0);
        paintPortrait(ctx,atlas,slot);
      });
    }
  }
  // Eyes follow the pose clock. Closing only the lid preserves brows and frames.
  if(p.blink < .61) {
    for(const [eyeX,eyeY] of art.eyes) {
      const x=eyeX-art.x,y=eyeY-art.base;
      const closeness=1-p.blink/.61;
      const lid=grad(ctx,y-15,y+11,art.skin,'#a56856');
      oval(ctx,x,y,25,11*closeness,lid);
      path(ctx,`M${x-24} ${y} Q${x} ${y+10*closeness} ${x+24} ${y}`,null,'#492f36',3);
    }
  }
  // Brows carry the emotion so a listening or worried character reacts.
  const [lipX,lipY,half]=art.lips;
  const browY=art.eyes[0][1]-art.base-29;
  for(const [eyeX,eyeY] of art.eyes) {
    const x=eyeX-art.x, y=browY+(eyeY-art.eyes[0][1])*.3;
    const tilt=stress*9+(p.speaking?open*7:0);
    if (Math.abs(tilt)<3) continue;
    path(ctx,`M${x-19} ${y-tilt*.5} Q${x} ${y-5-stress*4} ${x+19} ${y+tilt*.5}`,null,'#3d2830',3.6);
  }
  if(!p.speaking || open < .09) {
    if(Math.abs(stress)>.12) {
      const mx=lipX-art.x, my=lipY-art.base;
      const smile=stress<0?Math.abs(stress)*11:-stress*8;
      path(ctx,`M${mx-half*.62} ${my+smile*.4} Q${mx} ${my+smile+3} ${mx+half*.62} ${my+smile*.4}`,null,'#7c4343',2.6);
    }
    return;
  }
  const mx=lipX-art.x, my=lipY-art.base;
  const spreadWidth=half*(.96+spread*.14-round*.32);
  const lower=12+open*31, upper=7+open*7;
  const lip=grad(ctx,my-upper,my+lower,'#a45c50','#c18069');
  path(ctx,`M${mx-half-2} ${my-3} Q${mx-half*.56} ${my-upper} ${mx} ${my-upper*.8}
    Q${mx+half*.61} ${my-upper} ${mx+half+2} ${my-3}
    Q${mx+half*.6} ${my+lower*.91} ${mx} ${my+lower}
    Q${mx-half*.62} ${my+lower*.88} ${mx-half-2} ${my-3}Z`,lip);
  path(ctx,`M${mx-spreadWidth} ${my-2} Q${mx} ${my-upper*.84} ${mx+spreadWidth} ${my-2}
    Q${mx} ${my+lower*1.55} ${mx-spreadWidth} ${my-2}Z`,'#4c2932');
  if(open>.24 && round<.54) {
    path(ctx,`M${mx-spreadWidth*.69} ${my-3} Q${mx} ${my-upper*.62} ${mx+spreadWidth*.69} ${my-3}
      Q${mx} ${my+7} ${mx-spreadWidth*.69} ${my-3}Z`,'#f0deca');
  }
}

export function drawActor(ctx,actor,portraits,bodies,progress=0) {
  const p=actor.body_pose, figure=figureFor(portraitSlot(actor));
  const here=([x,y])=>[x-actor.x,y-GROUND];
  color(ctx,()=>{
    ctx.translate(actor.x,GROUND);

    const shadow=ctx.createRadialGradient(1,0,5,1,0,63);
    shadow.addColorStop(0,'#22284262');
    shadow.addColorStop(1,'#22284200');
    oval(ctx,1,-1,63,13,shadow);
    if (actor.walk_window) {
      color(ctx,()=>{
        ctx.translate(-36,12);
        ctx.rotate(-.16);
        oval(ctx,0,0,94,12,'#39274026');
      });
      for(const [dx,lift] of p.feet) {
        oval(ctx,dx,-1,18-lift*.28,4,'#312922'+Math.round(88-lift*3).toString(16).padStart(2,'0'));
      }
    }
    if(actor.motion==='walk_together'){
      for(const [dx,lift] of p.feet) {
        oval(ctx,dx,-1,22-lift*.28,5,'#312922'+Math.round(100-lift*3).toString(16).padStart(2,'0'));
      }
    }
    p.legs.forEach((leg,index)=>paintLeg(ctx,bodies,figure,leg,index,p,here,actor.motion==='walk'||actor.motion==='walk_together'));
    // Keep the far sleeve behind the shirt. The near sleeve follows the
    // camera-facing arm, including when the actor gestures across the waist.
    // A hand resting against the chest must remain in front of the shirt.
    const across = p.arms.findIndex(arm=>Math.abs(arm.end[0]-actor.x)<43 && !arm.attached);
    const near=across>=0?across:p.gaze>0?1:0, far=1-near;
    paintArm(ctx,bodies,figure,p.arms[far],far,p,here);
    paintTorso(ctx,bodies,figure,p.weight,p.offset,p.torso_lean,p);
    paintArm(ctx,bodies,figure,p.arms[near],near,p,here);
    color(ctx,()=>{
      ctx.translate(p.weight+torsoShift(figure.neckline,p.torso_lean??0),p.offset);
      face(ctx,actor,portraits,figure.neckline);
    });
  });
}
