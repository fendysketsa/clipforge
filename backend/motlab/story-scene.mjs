// Topic-driven story cards. All copy is JSON data; no external media or code.
const PALETTE = {
  dulu_sekarang:{ink:'#173B45',accent:'#168F85',soft:'#E4EFE5',warm:'#F4E2CD'},
  mitos_fakta:{ink:'#173B45',accent:'#4E8EBA',soft:'#E6EEF7',warm:'#F4DFCE'},
  salah_benar:{ink:'#173B45',accent:'#D9785F',soft:'#F7E6DF',warm:'#F6E0D6'},
  masalah_solusi:{ink:'#173B45',accent:'#C99433',soft:'#FAF0D9',warm:'#F4E2CD'},
  tiga_langkah:{ink:'#173B45',accent:'#168F85',soft:'#E4EFE5',warm:'#F4E2CD'},
  pilihan_a_b:{ink:'#173B45',accent:'#6C7BA8',soft:'#E9EBF4',warm:'#EDE6F0'},
  moral_anak:{ink:'#173B45',accent:'#3E8E6F',soft:'#E6F1E8',warm:'#F7E6D2'},
  horor_lucu:{ink:'#2A2440',accent:'#7A6BBE',soft:'#ECE9F7',warm:'#F0D9A8'},
};
const MUTED = '#54767B';

export function createStoryRenderer(ctx, data) {
  const font=(size,bold=false)=>`${bold?700:400} ${size}px "DejaVu Sans",sans-serif`;
  function rect(x,y,w,h,r,color,stroke=null,line=2){
    ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fillStyle=color;ctx.fill();
    if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=line;ctx.stroke();}
  }
  function circle(x,y,r,color,stroke=null,line=2){
    ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();
    if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=line;ctx.stroke();}
  }
  function ellipse(x,y,rx,ry,color,stroke=null,line=2){
    ctx.beginPath();ctx.ellipse(x,y,rx,ry,0,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();
    if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=line;ctx.stroke();}
  }
  function path(points,color,width=6){
    ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
    ctx.strokeStyle=color;ctx.lineWidth=width;ctx.lineCap='round';ctx.lineJoin='round';ctx.stroke();
  }
  function polygon(points,color){
    ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
    ctx.closePath();ctx.fillStyle=color;ctx.fill();
  }
  function text(value,x,y,width,size=32,color='#173B45',bold=false,max=3){
    ctx.font=font(size,bold);ctx.textAlign='left';ctx.textBaseline='top';
    const rows=[];let row='';
    for(const word of String(value).split(/\s+/)){
      const next=row?row+' '+word:word;
      if(row&&ctx.measureText(next).width>width){rows.push(row);row=word;}else row=next;
    }
    if(row)rows.push(row);
    ctx.fillStyle=color;rows.slice(0,max).forEach((v,i)=>ctx.fillText(v,x,y+i*(size+10)));
    return Math.min(rows.length,max);
  }
  function centered(value,cx,y,size=48,color='#173B45',bold=true){
    ctx.font=font(size,bold);ctx.textAlign='center';ctx.textBaseline='top';ctx.fillStyle=color;ctx.fillText(value,cx,y);
  }
  function comicText(value,x,y,maxWidth,size,fill,stroke,max=2){
    ctx.font=font(size,true);ctx.textAlign='left';ctx.textBaseline='top';
    ctx.lineJoin='round';ctx.lineWidth=Math.max(6,size*.14);ctx.strokeStyle=stroke;
    const rows=[];let row='';
    for(const word of String(value).split(/\s+/)){
      const next=row?row+' '+word:word;
      if(row&&ctx.measureText(next).width>maxWidth){rows.push(row);row=word;}else row=next;
    }
    if(row)rows.push(row);
    rows.slice(0,max).forEach((v,i)=>{
      const at=y+i*(size+14);
      ctx.strokeText(v,x,at);ctx.fillStyle=fill;ctx.fillText(v,x,at);
    });
  }
  function icon(kind,x,y,r,color){
    ctx.save();
    if(kind==='clock'){
      circle(x,y,r,color);circle(x,y,r*.78,'#fff');path([[x,y-r*.5],[x,y],[x+r*.4,y+r*.22]],color,5);
    }else if(kind==='chat'){
      rect(x-r,y-r*.8,r*2,r*1.45,r*.35,color);polygon([[x-r*.5,y+r*.55],[x-r*.15,y+r*.55],[x-r*.45,y+r],[x-r*.5,y+r*.55]],color);
      for(const dx of [-.45,0,.45])circle(x+r*dx,y-r*.08,r*.1,'#fff');
    }else if(kind==='spark'){
      const pts=[];for(let i=0;i<8;i++){const a=Math.PI*2*i/8,rad=i%2?r*.36:r;pts.push([x+Math.cos(a)*rad,y+Math.sin(a)*rad]);}
      polygon(pts,color);
    }else if(kind==='alert'){
      polygon([[x,y-r],[x+r,y+r*.75],[x-r,y+r*.75]],color);text('!',x-6,y-r*.18,40,r*.85,'#fff',true,1);
    }else if(kind==='check'){
      circle(x,y,r,color);path([[x-r*.45,y],[x-r*.1,y+r*.34],[x+r*.5,y-r*.34]],'#fff',7);
    }else if(kind==='lightbulb'){
      circle(x,y-r*.1,r*.72,color);rect(x-r*.28,y+r*.5,r*.56,r*.35,5,color);
      path([[x-r*.45,y+r*.92],[x+r*.45,y+r*.92]],color,5);
      for(const d of [-.55,.55])path([[x+r*d,y-r*.2],[x+r*d*1.5,y-r*.55]],color,4);
    }else if(kind==='list'){
      for(let i=0;i<3;i++){circle(x-r*.7,y-r*.55+i*r*.55,r*.12,color);rect(x-r*.45,y-r*.63+i*r*.55,r*1.25,r*.16,r*.08,color);}
    }else if(kind==='hand'){
      rect(x-r*.55,y-r*.1,r*1.1,r*.95,r*.3,color);
      for(let i=0;i<4;i++)rect(x-r*.52+i*r*.27,y-r*.72,r*.18,r*.7,r*.09,color);
      rect(x-r*.85,y+r*.15,r*.32,r*.55,r*.16,color);
    }else if(kind==='star'){
      const pts=[];for(let i=0;i<10;i++){const a=-Math.PI/2+Math.PI*i/5,rad=i%2?r*.45:r;pts.push([x+Math.cos(a)*rad,y+Math.sin(a)*rad]);}
      polygon(pts,color);
    }else if(kind==='heart'){
      circle(x-r*.36,y-r*.2,r*.42,color);circle(x+r*.36,y-r*.2,r*.42,color);
      polygon([[x-r*.78,y-r*.05],[x+r*.78,y-r*.05],[x,y+r*.85]],color);
    }else if(kind==='book'){
      rect(x-r*.7,y-r*.8,r*1.4,r*1.6,r*.18,color);rect(x-r*.55,y-r*.65,r*1.1,r*1.3,r*.1,'#fff');
      path([[x,y-r*.65],[x,y+r*.65]],color,4);
    }else if(kind==='phone'){
      rect(x-r*.5,y-r*.85,r,r*1.7,r*.2,color);rect(x-r*.38,y-r*.6,r*.76,r*1.05,r*.08,'#fff');circle(x,y+r*.62,r*.09,'#fff');
    }else if(kind==='people'){
      circle(x-r*.35,y-r*.35,r*.3,color);circle(x+r*.4,y-r*.28,r*.27,color);
      rect(x-r*.75,y-r*.0,r*.8,r*.7,r*.28,color);rect(x+r*.0,y+r*.02,r*.78,r*.62,r*.26,color);
    }else{
      circle(x,y,r,color);text('?',x-r*.28,y-r*.55,40,r*1.05,'#fff',true,1);
    }
    ctx.restore();
  }
  function background(pal){
    ctx.fillStyle='#F6F4E9';ctx.fillRect(0,0,1080,1920);
    circle(150,560,360,pal.soft);circle(1000,830,400,pal.warm);
    rect(60,470,960,800,64,'#F1EFE4');
    circle(930,420,42,'#F8C262');
    for(let i=0;i<5;i++)circle(120+i*200,452,4,'#C6D3C8');
  }
  function panelCard(panel,x,y,w,h,pal,steps){
    const lift=44*(1-panel.reveal), alpha=Math.max(.25,panel.reveal);
    ctx.save();ctx.globalAlpha=alpha;
    rect(x,y+lift,w,h,36,'#FFFFFF',panel.active?pal.accent:'#D8D3C4',panel.active?5:2);
    icon(panel.icon,x+70,y+lift+78,38,pal.accent);
    text(panel.label,x+130,y+lift+46,w-170,34,pal.ink,true,2);
    text(panel.caption,x+40,y+lift+(steps?112:172),w-80,steps?27:29,MUTED,false,steps?2:4);
    if(panel.active){rect(x+40,y+lift+h-42,w-80,7,4,pal.accent);}
    else{rect(x+40,y+lift+h-42,w-80,7,4,'#E6E1D4');}
    ctx.restore();
  }
  const SKIN='#f2c6a2', HAIR='#453a34';
  // Each topic gets a fitting little cast. Looks are data, never executable.
  const CAST={
    drink_choking:[{n:'Raka',s:'#3e8e7a',h:'#453a34'},{n:'Naya',s:'#e08a72',h:'#5b4638'}],
    sharing:[{n:'Sari',s:'#7c9b5b',h:'#4a3a30'},{n:'Bima',s:'#697db8',h:'#453a34'}],
    apology:[{n:'Dimas',s:'#588db7',h:'#3f352f'},{n:'Raka',s:'#3e8e7a',h:'#453a34'}],
    helping:[{n:'Naya',s:'#e08a72',h:'#5b4638'},{n:'Sari',s:'#7c9b5b',h:'#4a3a30'}],
    queueing:[{n:'Petugas',s:'#c28d54',h:'#3f352f',apron:true},{n:'Anak',s:'#3e8e7a',h:'#453a34'}],
    tidying:[{n:'Raka',s:'#3e8e7a',h:'#453a34'},{n:'Sari',s:'#7c9b5b',h:'#4a3a30'}],
    listening:[{n:'Guru',s:'#4b6f9c',h:'#45403a',glasses:true},{n:'Siswa',s:'#e08a72',h:'#453a34'}],
    gratitude:[{n:'Bima',s:'#697db8',h:'#3f352f'},{n:'Naya',s:'#e08a72',h:'#5b4638'}],
    greeting:[{n:'Tetangga',s:'#c99433',h:'#4a3a30'},{n:'Dimas',s:'#588db7',h:'#453a34'}],
    honesty:[{n:'Kasir',s:'#4b6f9c',h:'#3f352f',apron:true},{n:'Anak',s:'#7c9b5b',h:'#453a34'}],
    homework:[{n:'Sari',s:'#7c9b5b',h:'#4a3a30'},{n:'Raka',s:'#3e8e7a',h:'#453a34'}],
    then_now:[{n:'Dulu',s:'#c99433',h:'#4a3a30'},{n:'Sekarang',s:'#588db7',h:'#453a34'}],
    myth_fact:[{n:'Penyampai',s:'#e08a72',h:'#5b4638'},{n:'Pemeriksa',s:'#4b6f9c',h:'#3f352f',glasses:true}],
    wrong_right:[{n:'Tergesa',s:'#e08a72',h:'#5b4638'},{n:'Teliti',s:'#3e8e7a',h:'#453a34',glasses:true}],
    problem_solution:[{n:'Raka',s:'#3e8e7a',h:'#453a34'},{n:'Bima',s:'#697db8',h:'#3f352f'}],
    three_steps:[{n:'Panduan',s:'#4b6f9c',h:'#3f352f',glasses:true},{n:'Sari',s:'#7c9b5b',h:'#4a3a30'}],
    choice_ab:[{n:'Dimas',s:'#588db7',h:'#453a34'},{n:'Naya',s:'#e08a72',h:'#5b4638'}],
    cooking:[{n:'Ibu',s:'#c99433',h:'#4a3a30',apron:true},{n:'Anak',s:'#7c9b5b',h:'#453a34'}],
    card_game:[{n:'Rani',s:'#7c9b5b',h:'#4a3a30'},{n:'Dimas',s:'#588db7',h:'#453a34'}],
    pocong_ronda:[{n:'Pocong',s:'#F2EFE6',h:'#3A3632',shroud:true},
                   {n:'Pak RT',s:'#4b6f9c',h:'#3f352f',badge:true,sarong:true},
                   {n:'Tim Ronda',s:'#7c9b5b',h:'#453a34',cap:true,flashlight:true}],
    everyday:[{n:'Raka',s:'#3e8e7a',h:'#453a34'},{n:'Naya',s:'#e08a72',h:'#5b4638'}],
  };
  const castOf=scene=>CAST[scene]||CAST.everyday;
  function lookFrom(base, desc, index){
    const acc=(desc&&desc.accessory)||'none';
    return {...base, n:'', seed:index,
      hairStyle:(desc&&desc.hair)||'neat', expression:(desc&&desc.expression)||'calm',
      glasses:acc==='glasses'||base.glasses===true, cap:acc==='cap'||base.cap===true,
      badge:acc==='badge'||base.badge===true, apron:acc==='apron'||base.apron===true,
      sarong:acc==='sarong'||base.sarong===true, shroud:acc==='shroud'||base.shroud===true,
      flashlight:acc==='flashlight'||base.flashlight===true,
      scarf:acc==='scarf', cup:acc==='cup', phone:acc==='phone'};
  }
  function sceneBackdrop(pal,t,phase,visual){
    const v=visual||{}, time=v.time_of_day||'day', setting=v.setting||'neutral';
    cartoonWorld(pal,t,phase,{...v,time_of_day:time,setting:setting});
    if(time==='dawn'){ctx.fillStyle='rgba(255,186,120,.14)';ctx.fillRect(0,0,1080,1920);}
    if(setting==='school'){
      for(let i=0;i<3;i++)rect(160+i*280,1120,220,22,8,'#C8B08A');
    }else if(setting==='canteen'||setting==='office'){
      rect(120,1440,840,34,12,'rgba(150,110,70,.45)');
    }else if(setting==='home'){
      rect(820,980,190,180,18,'rgba(255,255,255,.45)','rgba(255,255,255,.8)',5);
    }else if(setting==='street'){
      rect(990,700,16,560,6,'#5B6B72');circle(998,690,42,'rgba(255,232,160,.55)');
    }
  }
  function dramaticBackdrop(t,pal,tense){
    const sky=ctx.createLinearGradient(0,300,0,1500);
    sky.addColorStop(0,tense?'#3d2f3a':'#f7f1e2');
    sky.addColorStop(.55,tense?'#7b5b57':'#eae9d7');
    sky.addColorStop(1,tense?'#c99a72':'#d9d2bd');
    ctx.fillStyle=sky;ctx.fillRect(0,0,1080,1920);
    const glow=ctx.createRadialGradient(540,760,60,540,760,760);
    glow.addColorStop(0,tense?'rgba(255,214,150,.42)':'rgba(255,250,225,.75)');
    glow.addColorStop(1,'rgba(0,0,0,0)');ctx.fillStyle=glow;ctx.fillRect(0,300,1080,1100);
    for(let i=0;i<7;i++){const x=90+i*150;path([[x,340],[x-40,1200]],'rgba(255,255,255,.07)',16);}
    const floor=ctx.createLinearGradient(0,1250,0,1920);
    floor.addColorStop(0,tense?'#a3765e':'#e2d7bd');floor.addColorStop(1,tense?'#5d4339':'#b8ab8f');
    ctx.fillStyle=floor;ctx.fillRect(0,1250,1080,670);
    for(let i=0;i<9;i++){const y=1290+i*i*8;path([[0,y],[1080,y]],'rgba(70,55,45,.13)',3);}
    ellipse(160,560,290,250,pal.soft);ellipse(1000,700,300,270,pal.warm);
  }
  function sunFace(x,y,r,t){
    ctx.save();ctx.translate(x,y);
    for(let i=0;i<12;i++){
      const a=i*Math.PI/6+t*.12;
      path([[Math.cos(a)*(r+10),Math.sin(a)*(r+10)],
            [Math.cos(a)*(r+36),Math.sin(a)*(r+36)]],'#F6C445',7);
    }
    circle(0,0,r,'#FFD95E');
    circle(-r*.28,-r*.12,3,'#6B4E22');circle(r*.28,-r*.12,3,'#6B4E22');
    ctx.beginPath();ctx.arc(0,r*.08,r*.4,.15,Math.PI-.15);
    ctx.strokeStyle='#6B4E22';ctx.lineWidth=3;ctx.stroke();
    ellipse(-r*.52,r*.24,r*.18,r*.11,'rgba(244,160,150,.65)');
    ellipse(r*.52,r*.24,r*.18,r*.11,'rgba(244,160,150,.65)');
    ctx.restore();
  }
  function cloud(x,y,scale,face,t){
    ctx.save();ctx.translate(x+Math.sin(t*.35+x)*16,y);ctx.scale(scale,scale);
    ellipse(-42,12,42,28,'#FFFFFF');ellipse(0,-10,52,36,'#FFFFFF');
    ellipse(46,10,40,26,'#FFFFFF');rect(-72,10,144,24,12,'#FFFFFF');
    if(face){
      circle(-22,-8,3,'#4A6B7C');circle(22,-8,3,'#4A6B7C');
      ctx.beginPath();ctx.arc(0,3,8,.2,Math.PI-.2);ctx.strokeStyle='#4A6B7C';ctx.lineWidth=2.5;ctx.stroke();
      ellipse(-34,12,7,4,'rgba(244,175,185,.7)');ellipse(34,12,7,4,'rgba(244,175,185,.7)');
    }
    ctx.restore();
  }
  function rainbow(x,y,r){
    ['#F28B82','#FDD663','#34A853','#4285F4','#A142F4'].forEach((color,i)=>{
      ctx.beginPath();ctx.arc(x,y,r-i*17,Math.PI,0);ctx.strokeStyle=color;ctx.lineWidth=12;ctx.stroke();
    });
  }
  function bubbleShape(x,y,r,alpha){
    ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);
    ctx.fillStyle=`rgba(255,255,255,${alpha*.18})`;ctx.fill();
    ctx.strokeStyle=`rgba(255,255,255,${alpha*.6})`;ctx.lineWidth=2;ctx.stroke();
    ellipse(x-r*.3,y-r*.35,r*.2,r*.1,'rgba(255,255,255,.6)');
  }
  function grassBlades(t,colors){
    for(let i=0;i<46;i++){
      const x=i*24-10, sway=Math.sin(t*2+i*.7)*7, height=34+(i*17)%48;
      polygon([[x-7,1920],[x+sway,1920-height],[x+7,1920]],colors[i%colors.length]);
    }
  }
  function flowerShape(x,y,t,color){
    for(let i=0;i<5;i++)ellipse(x+Math.cos(i*1.256)*12,y+Math.sin(i*1.256)*12,9,9,color);
    circle(x,y,6,'#F6C445');path([[x,y+12],[x,y+38]],'#3E8E6F',4);
  }
  function butterflyShape(x,y,t,color){
    ctx.save();ctx.translate(x,y+Math.sin(t*3+x)*9);
    ellipse(-9,0,9,13,color);ellipse(9,0,9,13,color);
    rect(-2,-8,4,16,'#4A3B34');ctx.restore();
  }
  function starField(t){
    for(let i=0;i<26;i++){
      const x=(i*137)%1080,y=110+(i*83)%720;
      circle(x,y,i%5===0?3:2,`rgba(255,255,255,${.35+.45*Math.abs(Math.sin(t*2+i))})`);
    }
  }
  function fireflies(t){
    for(let i=0;i<12;i++){
      const x=90+i*88+Math.sin(t+i)*28,y=1220+Math.cos(t*1.4+i)*80;
      ellipse(x,y,4,4,`rgba(255,242,156,${.25+.55*Math.abs(Math.sin(t*2+i))})`);
    }
  }
  function cartoonWorld(pal,t,phase,visual){
    const v=visual||{}, time=v.time_of_day||'day', setting=v.setting||'neutral';
    const night=time==='night'||time==='dusk';
    const sky=ctx.createLinearGradient(0,0,0,1920);
    if(night){
      sky.addColorStop(0,'#101A31');sky.addColorStop(.55,'#1B3A38');sky.addColorStop(1,'#2B4B39');
    }else if(time==='dawn'){
      sky.addColorStop(0,'#F7B978');sky.addColorStop(.45,'#BFE3F3');sky.addColorStop(1,'#EAF6D8');
    }else{
      sky.addColorStop(0,'#7FC8F5');sky.addColorStop(.55,'#BFE6FB');sky.addColorStop(1,'#EAF7DC');
    }
    ctx.fillStyle=sky;ctx.fillRect(0,0,1080,1920);
    if(night){
      starField(t);ellipse(880,280,112,112,'#F5EFD2');
      circle(930,242,96,time==='dusk'?'#2A2A45':'#16243F');
      fireflies(t);
    }else{
      sunFace(150,280,82,t);cloud(400,340,1.15,true,t);cloud(850,470,.85,false,t);
      rainbow(930,600,150);
    }
    for(let i=0;i<8;i++){
      const x=80+i*130+Math.sin(t*.6+i)*24;
      const y=720+(i*97)%620-Math.sin(t*.8+i)*22;
      bubbleShape(x,y,18+(i%3)*11,.75);
    }
    if(setting==='school'){
      rect(80,760,920,420,24,'#F4E4C9');rect(220,900,150,150,12,'#BFE1F2');
      rect(520,900,150,150,12,'#BFE1F2');rect(820,900,150,150,12,'#BFE1F2');
    }else if(setting==='street'){
      rect(60,840,300,340,18,'#D9E4E6');rect(430,780,280,400,18,'#E8D9C8');
      rect(790,860,250,320,18,'#D9E4E6');circle(990,820,34,'rgba(255,235,170,.7)');
    }else if(setting==='canteen'||setting==='office'){
      rect(120,800,840,360,22,'#EFE6D3');rect(180,850,220,180,14,'#CFE4F2');
      rect(680,850,220,180,14,'#CFE4F2');
    }else if(setting==='home'){
      rect(740,800,260,300,22,'#F3E7D2');rect(780,840,180,200,14,'#CFE4F2');
      path([[870,840],[870,1040]],'#FFFFFF',7);
    }else{
      for(let i=0;i<7;i++){
        const x=50+i*155;rect(x,800,26,380,8,'#4A6B4E');
        ellipse(x+13,790,95+((i*23)%40),125+((i*17)%35),night?'#234733':'#3E8E5A');
      }
    }
    const ground=ctx.createLinearGradient(0,1180,0,1920);
    ground.addColorStop(0,night?'#2C5B3B':'#8FD06A');ground.addColorStop(1,night?'#162C22':'#4E9E4F');
    ctx.fillStyle=ground;ctx.fillRect(0,1180,1080,740);
    grassBlades(t,night?['#2E6B46','#3E8E5A','#27623D']:['#4EAE4E','#6FCF62','#3E9B47']);
    for(let i=0;i<5;i++)flowerShape(110+i*220,1400+((i*37)%120),t,i%2?'#F49AC1':'#FFF1A8');
    butterflyShape(260,980,t,night?'#B9A6F2':'#F6C445');
    butterflyShape(830,1080,t,night?'#8FD3E8':'#F49AC1');
  }
  function dayBackdrop(pal,t,phase){
    cartoonWorld(pal,t,phase,{time_of_day:'day',setting:'neutral',mood:'warm'});
  }
  function motionMarks(x,y,t,color){
    for(let i=0;i<3;i++){
      const a=t*4+i*.9, r=118+i*20;
      path([[x+Math.cos(a)*r,y+Math.sin(a)*r],[x+Math.cos(a)*(r+36),y+Math.sin(a)*(r+36)]],color,5);
    }
  }
  function nightBackdrop(t){
    const sky=ctx.createLinearGradient(0,0,0,1500);
    sky.addColorStop(0,'#101a2e');sky.addColorStop(.55,'#183229');sky.addColorStop(1,'#26452e');
    ctx.fillStyle=sky;ctx.fillRect(0,0,1080,1920);
    const glow=ctx.createRadialGradient(540,900,80,540,900,820);
    glow.addColorStop(0,'rgba(210,235,170,.22)');glow.addColorStop(1,'rgba(0,0,0,0)');
    ctx.fillStyle=glow;ctx.fillRect(0,300,1080,1300);
    ellipse(880,300,120,120,'#f2e9bf');circle(930,265,104,'#162238');
    for(let i=0;i<8;i++){
      const x=40+i*140;
      rect(x,700,24,520,8,'#16251f');
      ellipse(x+12,690,105+((i*23)%45),135+((i*17)%40),i%2?'#1a3326':'#1f3d2c');
    }
    const floor=ctx.createLinearGradient(0,1180,0,1920);
    floor.addColorStop(0,'#2f5133');floor.addColorStop(1,'#111b17');
    ctx.fillStyle=floor;ctx.fillRect(0,1180,1080,740);
    for(let i=0;i<9;i++)ellipse(90+i*125,1490+(i%3)*90,70,16,'rgba(12,20,16,.28)');
    path([[0,1400],[1080,1400]],'rgba(220,245,190,.06)',4);
  }
  function person(x,y,t,mood,shirt,scale=1,look={}){
    ctx.save();ctx.translate(x,y);ctx.scale(scale,scale);
    const acting=look.gait!==undefined;
    const performance=look.performance;
    if(!acting)ctx.rotate(Math.sin(t*1.5)*.014+(mood==='cough'?Math.sin(t*19)*.015:0));
    const sy=performance?performance.breath-Math.abs(performance.weight):
      acting?Math.sin(t*2.2+(look.seed||0))*2-Math.abs(look.gait)*3
      :3*Math.sin(t*2.1)+Math.sin(t*3.4+(look.seed||0))*5;
    const shadow=ctx.createRadialGradient(0,sy+150,10,0,sy+150,96);
    shadow.addColorStop(0,'rgba(35,45,40,.35)');shadow.addColorStop(1,'rgba(35,45,40,0)');
    ellipse(0,(acting?0:sy)+150,96,18,shadow);
    const stride=acting?look.gait*27:look.pose==='walk'?Math.sin(t*9)*22:0;
    const leftFoot=acting?132-14*Math.max(0,look.gait):sy+132;
    const rightFoot=acting?132-14*Math.max(0,-look.gait):sy+132;
    if(performance){
      performance.feet.forEach(([footX,lift],index)=>{
        const hipX=index===0?-20:20;
        const ankleY=132-lift;
        const kneeX=hipX+(footX-hipX)*.48+performance.weight*.58;
        path([[hipX,sy+64],[kneeX,(sy+64+ankleY)*.5-lift*.20],[footX,ankleY]],'#3b4a47',16);
        rect(footX-16,ankleY-6,32,14,6,'#2b3633');
      });
    }else if(acting){
      path([[-20,sy+64],[-26+stride*.4,sy+99],[-30+stride,leftFoot]],'#3b4a47',16);
      path([[20,sy+64],[26-stride*.4,sy+99],[30-stride,rightFoot]],'#3b4a47',16);
      rect(-45+stride,leftFoot-6,32,14,6,'#2b3633');rect(14-stride,rightFoot-6,32,14,6,'#2b3633');
    }else{
      path([[-20,sy+64],[-30+stride,sy+132]],'#3b4a47',16);path([[20,sy+64],[30-stride,sy+132]],'#3b4a47',16);
      rect(-34+stride,sy+126,30,14,6,'#2b3633');rect(4-stride,sy+126,30,14,6,'#2b3633');
    }
    const torso=ctx.createLinearGradient(-50,sy-20,50,sy+80);
    torso.addColorStop(0,shirt);torso.addColorStop(1,performance?shirt:'rgba(0,0,0,.22)');
    rect(-48,sy-16,96,96,30,torso);
    polygon([[-46,sy-14],[-10,sy+8],[-46,sy+34]],'rgba(255,255,255,.14)');
    if(look.apron){
      rect(-34,sy+4,68,76,10,'#e8dcc4');
      path([[-34,sy+4],[-20,sy-12]],'#c8b99c',5);path([[34,sy+4],[20,sy-12]],'#c8b99c',5);
      rect(-16,sy+38,32,20,4,'#d8c9ad');path([[-34,sy+26],[34,sy+26]],'#c8b99c',3);
    }
    if(look.badge)rect(28,sy+4,18,22,3,'#f4edd8');
    if(look.sarong){
      polygon([[-50,sy+30],[50,sy+30],[62,sy+140],[-62,sy+140]],'#C8B99C');
      path([[-56,sy+104],[56,sy+104]],'#A99576',5);
    }
    path([[-8,sy-16],[0,sy+12],[8,sy-16]],'rgba(255,255,255,.32)',4);
    const armL=mood==='cough'?[-14,sy-26]:mood==='drink'?[40,sy-72]:mood==='help'?[-82,sy-16]:[-68,sy+28];
    const armR=mood==='help'?[84,sy-16]:mood==='drink'?[8,sy-30]:[68,sy+28];
    if(look.pose==='point'){armL[0]=-96;armL[1]=sy-54;armR[0]=74;armR[1]=sy+6;}
    if(look.pose==='wave'){armR[0]=96;armR[1]=sy-96;}
    if(look.pose==='think'){armR[0]=26;armR[1]=sy-88;}
    if(look.pose==='give'||look.pose==='pick_up'||look.pose==='put_down'){
      const hand=look.hand||[84,sy-16];armR[0]=hand[0];armR[1]=hand[1];
    }
    if(look.pose==='work'){armR[0]=74+Math.sin(t*5)*12;armR[1]=sy+25+Math.cos(t*5)*12;}
    if(acting){
      const swing=performance?performance.weight*3.2:stride*.55;
      armL[0]=-63-swing;armR[0]=63+(performance?-swing:swing);
      armL[1]=armR[1]=sy+40;
      if(performance){armL[1]-=swing*.55;armR[1]+=swing*.55;}
      const weight=look.gesture;
      if(look.hand){
        const [x,y]=look.hand, sign=x<0?-1:1, arm=sign<0?armL:armR;
        arm[0]+=(Math.max(-142,Math.min(142,x))-arm[0])*weight;
        arm[1]+=(Math.max(-56,Math.min(100,y))-arm[1])*weight;
      }else if(['point','wave','talk'].includes(look.pose)){
        armR[0]+=24*weight;
        armR[1]-=(look.pose==='wave'?112+Math.sin(t*12)*12:48)*weight;
      }
    }
    for(const [hx,hy] of [armL,armR]){
      path([[hx>0?42:-42,sy-2],[hx*.72,hy+10],[hx,hy]],shirt,17);
      ellipse(hx,hy,12,12,SKIN);
      for(let f=0;f<3;f++)path([[hx+ (f-1)*5,hy+5],[hx+(f-1)*7,hy+16]],SKIN,3);
    }
    const hair=look.hair||HAIR, hs=look.hairStyle||'neat', expr=look.expression||'';
    if(performance){
      ctx.save();
      ctx.translate(0,sy-22);
      ctx.rotate(performance.tilt*Math.PI/180);
      ctx.translate(0,22-sy);
    }
    if(hs==='wild'){
      for(let i=0;i<9;i++){
        const a=Math.PI+i*Math.PI/8;
        polygon([[Math.cos(a)*50,sy-72],
                 [Math.cos(a)*74+Math.sin(t*3+i)*14,sy-152-(i%3)*22],
                 [Math.cos(a+.35)*40,sy-74]],hair);
      }
      ellipse(0,sy-88,56,58,hair);
    }else if(hs==='messy'){
      ellipse(0,sy-86,62,64,hair);
      for(let i=0;i<4;i++)polygon([[i*28-46,sy-128],[i*28-32,sy-174-(i%2)*20],[i*28-12,sy-130]],hair);
    }else if(hs==='long'){
      ellipse(0,sy-86,60,66,hair);rect(-66,sy-82,26,148,12,hair);rect(40,sy-82,26,148,12,hair);
    }else if(hs==='curly'){
      for(let i=0;i<7;i++)circle(-54+i*18,sy-104-(i%2)*14,23,hair);
      ellipse(0,sy-86,56,56,hair);
    }else if(hs==='bald'){
      ellipse(0,sy-86,58,60,hair);circle(0,sy-138,10,hair);
    }else ellipse(0,sy-86,60,66,hair);
    ellipse(0,sy-73,49,52,SKIN);
    ellipse(-53,sy-70,13,24,hair);ellipse(53,sy-70,13,24,hair);
    if(look.cap){ellipse(0,sy-112,62,26,hair);rect(24,sy-116,58,10,5,hair);}
    const blink=acting?1+5*Math.min(1,Math.abs((t+(look.seed||0)*.63)%4.4-.1)/.1):t%4.4<.12?1:6;
    const eye=performance?Math.max(1,performance.blink*(6+Math.abs(performance.tension)*2)):
      expr==='wide'&&!acting?14:mood==='cough'?3:expr==='angry'?(acting?Math.min(4,blink):4):blink;
    const pupil=expr==='wide'?3.4:2.6;
    ellipse(-17,sy-79,6,eye,'#fff');ellipse(17,sy-79,6,eye,'#fff');
    const gaze=look.gaze||0;
    ellipse(-17+gaze,sy-79,pupil,Math.max(acting?1.1:1.6,eye*.45),'#263a35');
    ellipse(17+gaze,sy-79,pupil,Math.max(acting?1.1:1.6,eye*.45),'#263a35');
    const brow=performance?(performance.tension>0?.16:.04)*performance.tension:
      expr==='angry'?.24:expr==='wide'?-.22:expr==='sad'?.2:
      (mood==='cough'||mood==='worried')?.14:-.05;
    path([[-28,sy-96+brow*40],[-8,sy-98-brow*40]],'#3a3a35',expr==='angry'?6:4);
    path([[8,sy-98-brow*40],[28,sy-96+brow*40]],'#3a3a35',expr==='angry'?6:4);
    ellipse(-33,sy-59,9,5,'rgba(226,138,120,.55)');ellipse(33,sy-59,9,5,'rgba(226,138,120,.55)');
    if(look.glasses){
      ellipse(-18,sy-79,17,15,'rgba(255,255,255,.35)',hair,3);
      ellipse(18,sy-79,17,15,'rgba(255,255,255,.35)',hair,3);
      path([[-1,sy-79],[1,sy-79]],hair,3);
    }
    if(look.scarf){rect(-46,sy-6,92,20,9,'#C4634F');polygon([[18,sy+8],[34,sy+8],[28,sy+64]],'#C4634F');}
    if(look.cup){ellipse(72,sy+26,17,13,'#F7F3E8');path([[86,sy+20],[96,sy+32]],'#F7F3E8',5);}
    if(look.phone){rect(56,sy-48,24,44,5,'#33454E');rect(59,sy-42,18,30,3,'#DCEDE6');}
    if(look.n)text(look.n,-34,sy+172,70,18,'rgba(255,255,255,.8)',false,1);
    if(performance){
      const [opening,rounding,spread]=performance.mouth;
      const center=sy-48+opening*3;
      if(performance.speaking&&opening>.10){
        const width=11+spread*9-rounding*5;
        const height=2+opening*10;
        ellipse(0,center,width,height,'#924f50');
        ellipse(0,center+1,width*.75,height*.66,'#542e30');
        if(opening>.55&&rounding<.55)ellipse(0,center+height*.39,width*.42,height*.24,'#c4777e');
      }else{
        const width=performance.speaking?12+spread*8:14;
        const curve=performance.speaking?0:2-performance.tension*6;
        ctx.beginPath();
        ctx.moveTo(-width,center-curve*.22);
        ctx.quadraticCurveTo(0,center+curve*2,width,center-curve*.22);
        ctx.strokeStyle='#7c5750';ctx.lineWidth=3.7;ctx.lineCap='round';ctx.stroke();
      }
      ctx.restore();
    }else if(look.pose==='talk'&&(!acting||look.gesture>.2)){
      ellipse(0,sy-48,10,4+Math.abs(Math.sin(t*10))*6,'#8d4f4d');
    }else if(mood==='cough'||mood==='gasp'||expr==='wide'){
      ellipse(0,sy-48,15,expr==='wide'?17:mood==='cough'?14:11,'#8d4f4d');
      ellipse(0,sy-45,9,6,'#5c2f30');
    }else if(mood==='worried'||mood==='sad'||expr==='sad'){
      ctx.beginPath();ctx.arc(0,sy-36,14,Math.PI+.2,2*Math.PI-.2);ctx.strokeStyle='#7c5750';ctx.lineWidth=4;ctx.stroke();
    }else if(expr==='silly'){
      ctx.beginPath();ctx.arc(0,sy-50,17,.1,Math.PI-.1);ctx.strokeStyle='#7c5750';ctx.lineWidth=4;ctx.stroke();
      ellipse(8,sy-30,9,11,'#D97E86');
    }else if(expr==='smug'){
      ctx.beginPath();ctx.arc(6,sy-50,15,.35,Math.PI-.55);ctx.strokeStyle='#7c5750';ctx.lineWidth=4;ctx.stroke();
    }else if(expr==='angry'){
      path([[-14,sy-42],[14,sy-42]],'#7c5750',5);
    }else{
      ctx.beginPath();ctx.arc(0,sy-52,15,.25,Math.PI-.25);ctx.strokeStyle='#7c5750';ctx.lineWidth=4;ctx.stroke();
    }
    if(mood==='cough'){
      for(let i=0;i<4;i++){const a=t*6+i*1.7;path([[62+i*14,sy-88+Math.sin(a)*10],[88+i*16,sy-100+Math.sin(a)*14]],'rgba(160,210,225,.9)',5);}
      ellipse(52,sy-20,10,10,'rgba(233,169,162,.85)');
    }
    if(mood==='help'){path([[-70,sy-30],[-30,sy-18]],'rgba(255,255,255,.25)',6);}
    if(look.shroud){
      polygon([[-64,sy-118],[-44,sy-122],[0,sy-152],[44,sy-122],[64,sy-118],[58,sy+92],[-58,sy+92]],'#F7F3E8');
      ellipse(0,sy-66,44,50,'#F7F3E8');
      ellipse(-17,sy-74,7,11,'#2A2440');ellipse(17,sy-74,7,11,'#2A2440');
      path([[-56,sy+10],[0,sy-18],[56,sy+10]],'rgba(122,107,190,.45)',5);
      ellipse(0,sy+92,11,20,'#E6DCC8');
    }
    if(look.flashlight){
      polygon([[70,sy+8],[240,sy-56],[240,sy+78]],'rgba(255,232,160,.18)');
      rect(62,sy-8,18,44,5,'#3c4752');ellipse(71,sy+8,9,9,'#F0D9A8');
    }
    ctx.restore();
  }
  function glass(x,y,tilt=0){
    ctx.save();ctx.translate(x,y);ctx.rotate(tilt);
    polygon([[-26,-62],[26,-62],[18,46],[-18,46]],'#e6f5fb');
    polygon([[-22,-18],[22,-18],[17,43],[-17,43]],'#74c3e0');
    rect(-18,-44,15,15,3,'#d9f2fb');rect(6,-32,14,14,3,'#d9f2fb');rect(-4,-10,13,13,3,'#d9f2fb');
    path([[-28,-62],[28,-62]],'#8fd4e8',5);
    ctx.restore();
  }
  function bubble(x,y,mark,color){
    ellipse(x,y,42,42,'#fff',color,4);
    polygon([[x-14,y+30],[x+14,y+30],[x,y+54]],'#fff');
    if(mark==='?')text('?',x-11,y-25,40,44,color,true,1);
    else path([[x-16,y],[x-4,y+13],[x+18,y-15]],color,6);
  }
  function arrow(x1,y1,x2,y2,color,width=6){
    path([[x1,y1],[x2,y2]],color,width);
    const a=Math.atan2(y2-y1,x2-x1), s=18;
    polygon([[x2,y2],[x2-Math.cos(a-.5)*s,y2-Math.sin(a-.5)*s],
             [x2-Math.cos(a+.5)*s,y2-Math.sin(a+.5)*s]],color);
  }
  function highlightRing(x,y,r,color){
    ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);
    ctx.strokeStyle=color;ctx.lineWidth=6;ctx.setLineDash([14,10]);ctx.stroke();ctx.setLineDash([]);
  }
  function simulationBackdrop(t){
    const wall=ctx.createLinearGradient(0,0,0,1920);
    wall.addColorStop(0,'#DCE7EA');wall.addColorStop(.62,'#F1F3E9');wall.addColorStop(1,'#D8D0BC');
    ctx.fillStyle=wall;ctx.fillRect(0,0,1080,1920);
    rect(90,330,300,300,18,'rgba(255,255,255,.45)','rgba(120,150,160,.35)',6);
    path([[240,330],[240,630]],'rgba(120,150,160,.35)',6);
    path([[90,480],[390,480]],'rgba(120,150,160,.35)',6);
    rect(0,1250,1080,670,'#CBC3AE');
    for(let i=0;i<7;i++)path([[i*180,1250],[i*180-70,1920]],'rgba(90,80,65,.12)',3);
  }
  function simulationScene(model,t,pal,data){
    // Grounded process simulation: one machine, visible input → mechanism → output.
    simulationBackdrop(t);
    const focus=(model.shot&&model.shot.focus)||'none';
    rect(300,470,480,54,10,'#5B7C86');
    polygon([[360,524],[720,524],[660,720],[420,720]],'#7FA0A6');
    polygon([[420,720],[660,720],[640,790],[440,790]],'#6C8D94');
    for(let i=0;i<7;i++){
      const px=440+(i*34)%180, py=560+(i*47)%150;
      ellipse(px,py,7,5,'#D9A94E');
    }
    rect(310,1080,470,46,12,'#4E666D');
    for(let i=0;i<10;i++){
      const px=330+((i*58+t*90)%430);
      rect(px,1090,26,9,4,'#D9A94E');
    }
    rect(350,740,380,340,14,'#6C8D94');rect(390,790,300,260,10,'#DCE6E2');
    const rollers=[[445,900],[635,900]];
    rollers.forEach(([x,y],i)=>{
      circle(x,y,82,'#466A72','#33525B',6);
      circle(x,y,58,'#8FB0B2');
      for(let s=0;s<4;s++){
        const a=t*2.4+i*Math.PI/4+s*Math.PI/2;
        path([[x+Math.cos(a)*16,y+Math.sin(a)*16],[x+Math.cos(a)*50,y+Math.sin(a)*50]],'#466A72',9);
      }
    });
    rect(210,860,80,150,16,'#5B7C86');ellipse(250,860,42,18,'#7FA0A6');
    circle(250,930,44,'#9FBCC0');
    for(let s=0;s<4;s++){
      const a=t*4+s*Math.PI/2;
      path([[250,930],[250+Math.cos(a)*38,930+Math.sin(a)*38]],'#466A72',7);
    }
    ellipse(890,1240,110,48,'#D9A94E');ellipse(890,1218,78,34,'#E8C271');
    arrow(540,800,540,1060,'#C06B4A',7);
    arrow(760,1110,880,1180,'#C06B4A',7);
    if(focus==='input')highlightRing(540,640,190,'#F4D35E');
    else if(focus==='mechanism'){highlightRing(445,900,104,'#F4D35E');highlightRing(635,900,104,'#F4D35E');}
    else if(focus==='output')highlightRing(890,1225,150,'#F4D35E');
    else if(focus==='warning')bubble(890,700,'!','#C06B4A');
    if(phaseAtLabel(focus))text(phaseAtLabel(focus),100,1370,880,34,pal.ink,true,1);
    rect(70,1600,940,220,26,'rgba(24,38,44,.82)');
    const cue=data.captionCues.find(c=>c.start<=t&&t<c.end);
    if(cue){
      ctx.font=font(data.captionFontSize||42,true);ctx.textAlign='center';ctx.textBaseline='top';
      ctx.fillStyle='#FFF6E2';
      cue.text.split('\n').slice(0,2).forEach((v,i)=>ctx.fillText(v,540,1640+i*72));
    }
  }
  function phaseAtLabel(focus){
    return {input:'Input: bahan masuk',mechanism:'Mekanisme: bagian yang bekerja',
      output:'Output: hasil keluar',comparison:'Bandingkan sebelum dan sesudah',
      warning:'Periksa bagian ini'}[focus]||'';
  }
  function object(x,y,kind,color,active=true){
    if(kind==='book'){rect(x-40,y-30,80,60,8,color);path([[x,y-30],[x,y+30]],'#fff',4);}
    else if(kind==='box'){rect(x-45,y-35,90,70,8,color);rect(x-45,y-35,90,16,5,'#fff');}
    else if(kind==='phone'){rect(x-25,y-48,50,96,10,color);rect(x-18,y-36,36,66,6,'#eaf5f0');}
    else if(kind==='coin'){ellipse(x,y,34,34,'#efc65a',color,3);text('Rp',x-18,y-12,40,24,'#7a5b22',true,1);}
    else if(kind==='pan'){ellipse(x,y,56,28,'#4b5550');path([[x+52,y],[x+92,y]],'#4b5550',10);}
    else if(kind==='broom'){path([[x-38,y-62],[x+36,y+48]],'#a97c50',10);rect(x+22,y+30,54,16,4,'#d9c48a');}
    else if(kind==='cards'){for(let i=0;i<3;i++)rect(x-30+i*18,y-22+i*6,34,46,5,i%2?'#f6f0de':color,'#c9bda4',2);}
    else if(kind==='cup'){rect(x-24,y-20,42,48,8,'#F7F3E8');path([[x+16,y-8],[x+34,y+8]],'#F7F3E8',6);ellipse(x-3,y-20,21,7,'#C98B63');}
    else if(kind==='glass'){rect(x-22,y-34,44,68,10,'rgba(230,245,251,.85)',color,3);path([[x-22,y+6],[x+22,y+6]],color,3);}
    else if(kind==='lamp'){
      path([[x,y+50],[x,y-30]],'#5B6B72',8);
      if(active){
        const glow=ctx.createRadialGradient(x,y-38,2,x,y-38,40);
        glow.addColorStop(0,'rgba(255,242,190,.95)');glow.addColorStop(1,'rgba(255,220,140,0)');
        ctx.beginPath();ctx.arc(x,y-38,40,0,TPI);ctx.fillStyle=glow;ctx.fill();
        ellipse(x,y-38,34,26,'rgba(255,235,170,.9)',color,3);
      }else{
        ellipse(x,y-38,34,26,'rgba(150,150,150,.45)','#7a7a7a',3);
        ctx.fillStyle='rgba(255,245,200,.12)';ctx.beginPath();ctx.arc(x,y-38,18,0,TPI);ctx.fill();
      }
    }
    else if(kind==='sign'){rect(x-46,y-24,92,48,8,'#F7F3E8',color,3);text('!',x-7,y-18,36,32,color,true,1);}
    else ellipse(x,y,40,40,color);
  }
  // ---------------------------------------------------------------------
  // Cinematic 3D renderer: one perspective camera, shaded volumes and a
  // single motivated key light. The narration-timed body_pose (planted feet,
  // phoneme mouth, blink, tilt) drives a real 3D rig instead of a flat card.
  // ---------------------------------------------------------------------
  const TPI=Math.PI*2;
  const _rgbCache=new Map();
  function rgbOf(color){
    const key=String(color);
    if(_rgbCache.has(key))return _rgbCache.get(key);
    let value=key.trim(), result=[120,120,120];
    if(value[0]==='#'){
      if(value.length===4)value='#'+value[1]+value[1]+value[2]+value[2]+value[3]+value[3];
      result=[parseInt(value.slice(1,3),16),parseInt(value.slice(3,5),16),parseInt(value.slice(5,7),16)];
    }else{
      const match=value.match(/rgba?\(([^)]+)\)/);
      if(match)result=match[1].split(',').slice(0,3).map(Number);
    }
    _rgbCache.set(key,result);return result;
  }
  function tone(color,amount,alpha=1){
    const [r,g,b]=rgbOf(color), target=amount>0?255:0, k=Math.abs(amount);
    const mix=(v)=>Math.max(0,Math.min(255,Math.round(v+(target-v)*k)));
    return `rgba(${mix(r)},${mix(g)},${mix(b)},${alpha})`;
  }
  function project(cam,x,y,z=0){
    const s=cam.focal/(z+cam.depth);
    return {x:cam.cx+(x-cam.x)*s,y:cam.cy+(y-cam.y)*s,s};
  }
  function ik2(root,target,upper,lower,bend){
    const dx=target[0]-root[0], dy=target[1]-root[1];
    const reach=Math.min(upper+lower-1.5,Math.max(Math.abs(upper-lower)+1.5,Math.hypot(dx,dy)||1.5));
    const base=Math.atan2(dy,dx);
    const cos=Math.max(-1,Math.min(1,(upper*upper+reach*reach-lower*lower)/(2*upper*reach)));
    const angle=Math.acos(cos)*bend;
    return [[root[0]+upper*Math.cos(base+angle),root[1]+upper*Math.sin(base+angle)],
            [root[0]+reach*Math.cos(base),root[1]+reach*Math.sin(base)]];
  }
  function limb3(cam,a,b,wa,wb,color){
    const A=project(cam,a.x,a.y,a.z||0), B=project(cam,b.x,b.y,b.z||0);
    const ra=Math.max(1,wa*A.s), rb=Math.max(1,wb*B.s);
    const dx=B.x-A.x, dy=B.y-A.y, length=Math.hypot(dx,dy)||1;
    const nx=-dy/length, ny=dx/length, side=Math.sign(nx+ny)||1;
    ctx.lineCap='round';ctx.lineJoin='round';
    ctx.beginPath();ctx.moveTo(A.x,A.y);ctx.lineTo(B.x,B.y);
    ctx.strokeStyle='rgba(43,30,25,.85)';ctx.lineWidth=(ra+rb)+5.5*Math.min(A.s,B.s);ctx.stroke();
    const shade=ctx.createLinearGradient(A.x-nx*ra*side,A.y-ny*ra*side,A.x+nx*ra*side,A.y+ny*ra*side);
    shade.addColorStop(0,tone(color,.32));shade.addColorStop(.48,color);shade.addColorStop(1,tone(color,-.36));
    ctx.beginPath();
    ctx.moveTo(A.x+nx*ra,A.y+ny*ra);ctx.lineTo(B.x+nx*rb,B.y+ny*rb);
    ctx.lineTo(B.x-nx*rb,B.y-ny*rb);ctx.lineTo(A.x-nx*ra,A.y-ny*ra);ctx.closePath();
    ctx.fillStyle=shade;ctx.fill();
    ctx.beginPath();ctx.arc(A.x,A.y,ra,0,TPI);ctx.fillStyle=tone(color,.02);ctx.fill();
    ctx.beginPath();ctx.arc(B.x,B.y,rb,0,TPI);ctx.fillStyle=tone(color,-.02);ctx.fill();
    ctx.beginPath();ctx.moveTo(A.x-nx*ra*.42,A.y-ny*ra*.42);ctx.lineTo(B.x-nx*rb*.42,B.y-ny*rb*.42);
    ctx.strokeStyle=tone(color,.55,.30);ctx.lineWidth=Math.max(1,ra*.22);ctx.stroke();
  }
  function sphere3(cam,p,r,color,outline='rgba(43,30,25,.85)'){
    const P=project(cam,p.x,p.y,p.z||0), radius=Math.max(1.2,r*P.s);
    const shade=ctx.createRadialGradient(P.x-radius*.36,P.y-radius*.42,radius*.1,P.x,P.y,radius*1.15);
    shade.addColorStop(0,tone(color,.42));shade.addColorStop(.48,color);shade.addColorStop(1,tone(color,-.42));
    ctx.beginPath();ctx.arc(P.x,P.y,radius,0,TPI);ctx.fillStyle=shade;ctx.fill();
    ctx.strokeStyle=outline;ctx.lineWidth=Math.max(1.4,radius*.085);ctx.stroke();
    ctx.beginPath();ctx.arc(P.x-radius*.30,P.y-radius*.38,radius*.24,0,TPI);
    ctx.fillStyle='rgba(255,246,226,.16)';ctx.fill();
    return {x:P.x,y:P.y,r:radius,s:P.s};
  }
  function contactShadow(cam,x,z=0,width=120){
    const P=project(cam,x,1230,z);
    const radius=width*P.s;
    ctx.save();ctx.translate(P.x,P.y);ctx.scale(1,.26);ctx.translate(-P.x,-P.y);
    const shade=ctx.createRadialGradient(P.x,P.y,radius*.08,P.x,P.y,radius);
    shade.addColorStop(0,'rgba(16,22,20,.52)');shade.addColorStop(.6,'rgba(16,22,20,.20)');shade.addColorStop(1,'rgba(16,22,20,0)');
    ctx.beginPath();ctx.arc(P.x,P.y,radius,0,TPI);ctx.fillStyle=shade;ctx.fill();ctx.restore();
  }
  function prop3(cam,x,y,z,kind,color){
    const P=project(cam,x,y,z), s=P.s;
    ctx.save();ctx.translate(P.x,P.y);ctx.scale(s,s);
    const panel=(w,h,r,fill)=>{ctx.beginPath();ctx.roundRect(-w/2,-h/2,w,h,r);ctx.fillStyle=fill;ctx.fill();};
    if(kind==='book'){
      panel(84,56,7,tone(color,-.42));
      const cover=ctx.createLinearGradient(-34,-26,34,26);
      cover.addColorStop(0,tone(color,.28));cover.addColorStop(.6,color);cover.addColorStop(1,tone(color,-.25));
      panel(78,50,6,cover);
      ctx.fillStyle='rgba(250,244,226,.92)';ctx.fillRect(26,-22,8,44);
      ctx.strokeStyle='rgba(255,255,255,.55)';ctx.lineWidth=2.4;
      ctx.beginPath();ctx.moveTo(0,-23);ctx.lineTo(0,23);ctx.stroke();
    }else if(kind==='box'){
      panel(84,62,8,tone(color,-.4));
      const body=ctx.createLinearGradient(-42,-30,42,32);
      body.addColorStop(0,tone(color,.26));body.addColorStop(.6,color);body.addColorStop(1,tone(color,-.26));
      panel(88,66,8,body);
      ctx.fillStyle='rgba(20,30,30,.32)';ctx.fillRect(-8,-33,16,66);
      const top=ctx.createLinearGradient(-42,-34,42,-14);
      top.addColorStop(0,tone(color,.44));top.addColorStop(1,tone(color,.06));
      ctx.beginPath();ctx.moveTo(-44,-30);ctx.lineTo(-30,-40);ctx.lineTo(52,-40);ctx.lineTo(44,-30);ctx.closePath();
      ctx.fillStyle=top;ctx.fill();
    }else if(kind==='phone'){
      panel(50,96,11,tone(color,-.5));
      const body=ctx.createLinearGradient(-24,-44,24,44);
      body.addColorStop(0,tone(color,.3));body.addColorStop(1,tone(color,-.22));
      panel(46,92,10,body);
      const glass=ctx.createLinearGradient(-16,-34,16,34);
      glass.addColorStop(0,'#dff4f0');glass.addColorStop(1,'#7fb7ba');
      panel(34,64,6,glass);
    }else if(kind==='cup'){
      const body=ctx.createLinearGradient(-22,-18,22,26);
      body.addColorStop(0,tone('#f5efe0',.2));body.addColorStop(1,tone('#f5efe0',-.34));
      ctx.beginPath();ctx.moveTo(-22,-18);ctx.lineTo(24,26);ctx.lineTo(-18,30);ctx.lineTo(-26,-18);ctx.closePath();
      ctx.fillStyle=body;ctx.fill();ctx.strokeStyle='rgba(120,92,70,.65)';ctx.lineWidth=2;ctx.stroke();
      ctx.beginPath();ctx.ellipse(-2,-18,24,8,0,0,TPI);ctx.fillStyle='#e8dcc6';ctx.fill();
      ctx.beginPath();ctx.ellipse(-2,-18,17,5,0,0,TPI);ctx.fillStyle='#a9704e';ctx.fill();
      ctx.beginPath();ctx.ellipse(28,4,10,13,0,-Math.PI/2,Math.PI/2);ctx.strokeStyle='#e8dcc6';ctx.lineWidth=6;ctx.stroke();
    }else if(kind==='coin'){
      ctx.beginPath();ctx.ellipse(3,5,34,34,0,0,TPI);ctx.fillStyle='rgba(60,40,20,.35)';ctx.fill();
      const body=ctx.createRadialGradient(-10,-12,4,0,0,36);
      body.addColorStop(0,'#ffe9a2');body.addColorStop(.55,'#efc65a');body.addColorStop(1,'#a9822c');
      ctx.beginPath();ctx.arc(0,0,34,0,TPI);ctx.fillStyle=body;ctx.fill();
      ctx.strokeStyle='#8a6a20';ctx.lineWidth=3;ctx.stroke();
      ctx.fillStyle='#8a6a20';ctx.font='700 24px "DejaVu Sans",sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText('Rp',0,1);
    }else if(kind==='cards'){
      for(let i=0;i<3;i++){
        ctx.save();ctx.translate(-14+i*15,-8+i*7);ctx.rotate((i-1)*.10);
        panel(36,50,5,tone(color,-.15+i*.09));
        ctx.strokeStyle='rgba(255,250,234,.7)';ctx.lineWidth=2;ctx.strokeRect(-12,-20,24,40);ctx.restore();
      }
    }else if(kind==='broom'){
      ctx.save();ctx.rotate(-.6);
      const handle=ctx.createLinearGradient(-6,0,6,0);
      handle.addColorStop(0,'#c9a06a');handle.addColorStop(1,'#8a653f');
      ctx.fillStyle=handle;ctx.fillRect(-5,-64,10,100);
      ctx.beginPath();ctx.moveTo(-16,34);ctx.lineTo(18,32);ctx.lineTo(30,70);ctx.lineTo(-28,72);ctx.closePath();
      ctx.fillStyle='#d9c48a';ctx.fill();ctx.restore();
    }else if(kind==='lamp'){
      ctx.strokeStyle='#5b6b72';ctx.lineWidth=7;
      ctx.beginPath();ctx.moveTo(0,52);ctx.lineTo(0,-22);ctx.stroke();
      const glow=ctx.createRadialGradient(0,-38,2,0,-38,40);
      glow.addColorStop(0,'rgba(255,242,190,.95)');glow.addColorStop(1,'rgba(255,220,140,0)');
      ctx.beginPath();ctx.arc(0,-38,40,0,TPI);ctx.fillStyle=glow;ctx.fill();
      ctx.beginPath();ctx.ellipse(0,-38,26,20,0,0,TPI);ctx.fillStyle='#ffe9a8';ctx.fill();
    }else if(kind==='sign'){
      panel(92,48,8,tone(color,-.4));
      panel(88,44,7,tone('#f6efdc',-.05));
      ctx.fillStyle=color;ctx.font='700 30px "DejaVu Sans",sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText('!',0,1);
    }else{
      const body=ctx.createRadialGradient(-10,-10,4,0,0,40);
      body.addColorStop(0,tone(color,.35));body.addColorStop(1,tone(color,-.3));
      ctx.beginPath();ctx.arc(0,0,40,0,TPI);ctx.fillStyle=body;ctx.fill();
    }
    ctx.restore();
  }
  function table3(cam,x,topY,width,night){
    const wood=night?'#6d5744':'#9a7551';
    const bL=project(cam,x-width/2,topY,60), bR=project(cam,x+width/2,topY,60);
    const fL=project(cam,x-width/2,topY,-56), fR=project(cam,x+width/2,topY,-56);
    const top=ctx.createLinearGradient(0,bL.y,0,fL.y);
    top.addColorStop(0,tone(wood,.30));top.addColorStop(.55,tone(wood,.06));top.addColorStop(1,tone(wood,-.22));
    ctx.beginPath();ctx.moveTo(bL.x,bL.y);ctx.lineTo(bR.x,bR.y);ctx.lineTo(fR.x,fR.y);ctx.lineTo(fL.x,fL.y);ctx.closePath();
    ctx.fillStyle=top;ctx.fill();
    ctx.strokeStyle='rgba(52,36,24,.55)';ctx.lineWidth=2;ctx.stroke();
    const lip=10*project(cam,x,topY,0).s;
    ctx.fillStyle=tone(wood,-.30);ctx.fillRect(fL.x,fL.y,fR.x-fL.x,lip);
    for(const dx of [-width*.36,width*.34]){
      const leg=project(cam,x+dx,topY+4,-20), foot=project(cam,x+dx,topY+118,-20);
      ctx.beginPath();ctx.moveTo(leg.x,leg.y);ctx.lineTo(foot.x,foot.y);
      ctx.strokeStyle=tone(wood,-.34);ctx.lineWidth=Math.max(4,11*leg.s);ctx.lineCap='round';ctx.stroke();
    }
  }
  function room3(cam,scene,t,pal){
    const night=['dusk','night'].includes(scene.time_of_day);
    const dawn=scene.time_of_day==='dawn';
    const indoors=['home','canteen','office','school'].includes(scene.setting);
    const setting=scene.setting;
    const sky=ctx.createLinearGradient(0,0,0,1920);
    if(indoors){
      sky.addColorStop(0,night?'#1c2a3c':dawn?'#f0d9b8':'#efdfc3');
      sky.addColorStop(.55,night?'#33455b':dawn?'#f5e6cc':'#f0e6cf');
      sky.addColorStop(1,night?'#1c2b39':'#d9c4a3');
    }else{
      sky.addColorStop(0,night?'#101c34':dawn?'#efa774':'#7fb6cf');
      sky.addColorStop(.5,night?'#2c3f5c':dawn?'#f6c99d':'#c9e1e4');
      sky.addColorStop(1,night?'#243547':dawn?'#d9a878':'#e7ddc0');
    }
    ctx.fillStyle=sky;ctx.fillRect(0,0,1080,1920);
    if(indoors){
      const wallTop=project(cam,cam.x,120,540).y, wallBase=project(cam,cam.x,1230,540).y;
      const left=project(cam,cam.x-980,0,540).x, right=project(cam,cam.x+980,0,540).x;
      const wall=ctx.createLinearGradient(left,wallTop,right,wallBase);
      wall.addColorStop(0,night?'#47565f':dawn?'#f4e2c6':'#f0e1c7');
      wall.addColorStop(.5,night?'#3a4a58':dawn?'#e7cfae':'#e4d2b4');
      wall.addColorStop(1,night?'#283643':dawn?'#c6a483':'#c8b08d');
      ctx.fillStyle=wall;ctx.fillRect(left,wallTop,right-left,wallBase-wallTop+2);
      const floor=ctx.createLinearGradient(0,wallBase,0,1920);
      floor.addColorStop(0,night?'#43525c':dawn?'#c3a27c':'#c5a881');
      floor.addColorStop(.4,night?'#31404b':dawn?'#ad8a66':'#ad8c68');
      floor.addColorStop(1,night?'#1b2731':dawn?'#7f6148':'#7f6046');
      ctx.fillStyle=floor;ctx.fillRect(0,wallBase,1080,1920-wallBase);
      for(let k=-7;k<=7;k++){
        const a=project(cam,cam.x+k*112,1230,540), b=project(cam,cam.x+k*206,1230,-380);
        ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);
        ctx.strokeStyle=night?'rgba(13,24,33,.34)':'rgba(92,68,45,.16)';ctx.lineWidth=2;ctx.stroke();
      }
      for(const z of [300,140,-20,-200]){
        const a=project(cam,cam.x-980,1230,z), b=project(cam,cam.x+980,1230,z);
        ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);
        ctx.strokeStyle=night?'rgba(13,24,33,.20)':'rgba(92,68,45,.10)';ctx.lineWidth=2;ctx.stroke();
      }
      const base=project(cam,cam.x,1230,540);
      const rail=project(cam,cam.x,960,540);
      ctx.fillStyle=night?'rgba(255,246,226,.05)':'rgba(92,68,45,.10)';
      ctx.fillRect(left,rail.y,right-left,3);
      for(let k=-4;k<=4;k++){
        const v=project(cam,cam.x+k*208,0,540);
        ctx.fillStyle=night?'rgba(12,22,30,.16)':'rgba(112,86,58,.12)';
        ctx.fillRect(v.x-2,rail.y,4,base.y-rail.y);
      }
      const wallShadow=ctx.createLinearGradient(0,base.y-130,0,base.y);
      wallShadow.addColorStop(0,'rgba(0,0,0,0)');wallShadow.addColorStop(1,night?'rgba(0,0,0,.26)':'rgba(60,40,26,.14)');
      ctx.fillStyle=wallShadow;ctx.fillRect(left,base.y-130,right-left,130);
      ctx.fillStyle=night?'#546269':dawn?'#8f7459':'#8d7157';
      ctx.fillRect(left,base.y-14,right-left,18);
      ctx.fillStyle=night?'rgba(255,246,226,.05)':'rgba(255,250,236,.28)';
      ctx.fillRect(left,base.y-18,right-left,4);
      if(!night){
        const pool=project(cam,cam.x-330,1320,-40);
        ctx.save();ctx.translate(pool.x,pool.y);ctx.scale(1,.32);
        const lightPool=ctx.createRadialGradient(0,0,10,0,0,300*pool.s);
        lightPool.addColorStop(0,dawn?'rgba(255,230,180,.24)':'rgba(255,244,214,.18)');
        lightPool.addColorStop(1,'rgba(255,238,190,0)');
        ctx.beginPath();ctx.arc(0,0,300*pool.s,0,TPI);ctx.fillStyle=lightPool;ctx.fill();ctx.restore();
      }
      const wr=(x,y,z=536)=>project(cam,cam.x+x,y,z);
      if(setting==='home'){
        const win=[[-520,400,290,318]];
        for(const [x,y,w,h] of win){
          const a=wr(x,y), b=wr(x+w,y+h);
          const glass=ctx.createLinearGradient(a.x,a.y,b.x,b.y);
          glass.addColorStop(0,night?'#24394f':dawn?'#ffd9a6':'#cfe7ea');
          glass.addColorStop(1,night?'#172a3e':dawn?'#e8a574':'#a9cdd4');
          ctx.fillStyle=glass;ctx.fillRect(a.x,a.y,b.x-a.x,b.y-a.y);
          ctx.strokeStyle=night?'#6a5b4e':'#f3e5cc';ctx.lineWidth=11;ctx.strokeRect(a.x,a.y,b.x-a.x,b.y-a.y);
          ctx.lineWidth=6;ctx.beginPath();ctx.moveTo((a.x+b.x)/2,a.y);ctx.lineTo((a.x+b.x)/2,b.y);
          ctx.moveTo(a.x,(a.y+b.y)/2);ctx.lineTo(b.x,(a.y+b.y)/2);ctx.stroke();
          const sill=wr(x-16,y+h);
          ctx.fillStyle=night?'#5c4c3f':'#a98c69';ctx.fillRect(sill.x,sill.y-4,w*0.4+20,13);
          if(!night){
            ctx.save();ctx.globalCompositeOperation='screen';
            const bloom=ctx.createRadialGradient((a.x+b.x)/2,(a.y+b.y)/2,10,(a.x+b.x)/2,(a.y+b.y)/2,300);
            bloom.addColorStop(0,dawn?'rgba(255,214,158,.30)':'rgba(255,246,212,.22)');
            bloom.addColorStop(1,'rgba(255,240,200,0)');
            ctx.fillStyle=bloom;ctx.fillRect(a.x-260,a.y-220,(b.x-a.x)+520,(b.y-a.y)+520);ctx.restore();
          }
        }
        const curtain=(x,w)=>{const a=wr(x,380),b=wr(x+w,760);
          const cloth=ctx.createLinearGradient(a.x,0,b.x,0);
          cloth.addColorStop(0,night?'#5d4a48':'#c98f74');cloth.addColorStop(.5,night?'#4a3a3c':'#e3ad8d');cloth.addColorStop(1,night?'#3f3236':'#b8795f');
          ctx.fillStyle=cloth;ctx.fillRect(a.x,a.y,b.x-a.x,b.y-a.y);
          ctx.strokeStyle='rgba(70,40,30,.18)';ctx.lineWidth=3;
          for(let f=1;f<4;f++){ctx.beginPath();ctx.moveTo(a.x+(b.x-a.x)*f/4,a.y);ctx.lineTo(a.x+(b.x-a.x)*f/4,b.y);ctx.stroke();}};
        curtain(-520,52);curtain(-282,46);
        const door=[[240,330,190,900]];
        for(const [x,y,w,h] of door){
          const a=wr(x,y), b=wr(x+w,y+h);
          const panelG=ctx.createLinearGradient(a.x,a.y,b.x,b.y);
          panelG.addColorStop(0,night?'#4a3c36':'#a5825f');panelG.addColorStop(1,night?'#2f2724':'#6c523b');
          ctx.fillStyle=panelG;ctx.fillRect(a.x,a.y,b.x-a.x,b.y-a.y);
          ctx.strokeStyle=night?'#241e1c':'#5d452f';ctx.lineWidth=8;ctx.strokeRect(a.x,a.y,b.x-a.x,b.y-a.y);
          ctx.fillStyle='#d9b06a';ctx.beginPath();ctx.arc(b.x-26,(a.y+b.y)/2,7,0,TPI);ctx.fill();
        }
        const frame=wr(-520,236,300);
        ctx.fillStyle=night?'#3b3330':'#7d5b3e';ctx.fillRect(wr(-620,220).x,frame.y,wr(-150,220).x-wr(-620,220).x,34);
        const frame2=wr(120,298,58);
        ctx.fillStyle=night?'#3b3330':'#7d5b3e';ctx.fillRect(frame2.x-40,frame2.y,wr(430,300).x-wr(120,300).x+80,24);
      }else if(setting==='school'){
        const a=wr(-500,360), b=wr(220,760);
        ctx.fillStyle=night?'#24382f':'#3d5348';ctx.fillRect(a.x,a.y,b.x-a.x,b.y-a.y);
        ctx.strokeStyle=night?'#6a5233':'#a9814f';ctx.lineWidth=13;ctx.strokeRect(a.x,a.y,b.x-a.x,b.y-a.y);
        ctx.strokeStyle='rgba(238,240,216,.55)';ctx.lineWidth=3;
        for(let i=0;i<3;i++){ctx.beginPath();ctx.moveTo(a.x+34,a.y+70+i*62);ctx.lineTo(b.x-46-i*30,a.y+70+i*62);ctx.stroke();}
        const clock=wr(430,270);
        ctx.fillStyle='#f4eddb';ctx.beginPath();ctx.arc(clock.x,clock.y,34,0,TPI);ctx.fill();
        ctx.strokeStyle='#5c5148';ctx.lineWidth=6;ctx.stroke();
        const shelf=wr(470,880);
        ctx.fillStyle=night?'#5a4a3c':'#92724f';ctx.fillRect(shelf.x-40,shelf.y,190,14);
        for(let i=0;i<5;i++){ctx.fillStyle=i%2?pal.accent:'#d8c7a6';ctx.fillRect(shelf.x-24+i*34,shelf.y-34,22,34);}
      }else if(setting==='canteen'){
        const a=wr(-760,640), b=wr(760,790);
        const counter=ctx.createLinearGradient(a.x,a.y,b.x,b.y);
        counter.addColorStop(0,night?'#6b4d3d':'#b1794f');counter.addColorStop(1,night?'#4b362b':'#8a5a3b');
        ctx.fillStyle=counter;ctx.fillRect(a.x,a.y,b.x-a.x,b.y-a.y);
        ctx.fillStyle=night?'#8a7058':'#dcc6a4';ctx.fillRect(a.x,a.y-12,b.x-a.x,16);
        for(let i=0;i<5;i++){const s=wr(-560+i*280,880);ctx.fillStyle=night?'#3d4a4d':'#8a6a4b';ctx.fillRect(s.x-46,s.y,92,18);ctx.fillRect(s.x-8,s.y+18,16,86);}
      }else{
        const a=wr(-520,380), b=wr(120,820);
        ctx.fillStyle=night?'#26394c':'#9fc6ce';ctx.fillRect(a.x,a.y,b.x-a.x,b.y-a.y);
        ctx.strokeStyle=night?'#6a5b4e':'#efe2c8';ctx.lineWidth=12;ctx.strokeRect(a.x,a.y,b.x-a.x,b.y-a.y);
        ctx.strokeStyle='rgba(240,232,208,.55)';ctx.lineWidth=5;
        for(let i=0;i<5;i++){ctx.beginPath();ctx.moveTo(a.x+8,a.y+30+i*56);ctx.lineTo(b.x-8,a.y+30+i*56);ctx.stroke();}
        const desk=project(cam,cam.x+430,930,-40), desk2=project(cam,cam.x+430,1030,-40);
        ctx.fillStyle=night?'#4a3c33':'#8e6c4c';ctx.fillRect(desk.x-140,desk.y,280,desk2.y-desk.y);
        ctx.fillStyle=night?'#64503f':'#b18a5f';ctx.fillRect(desk.x-152,desk.y-16,304,20);
      }
      // Shared set dressing: wall art, a shelf, a plant, a rug and a pendant
      // lamp. They sit on their own depth planes so the camera shows parallax.
      for(const q of [[-430,300,116,88,-.03],[-260,352,80,62,.04],[330,286,98,72,-.04]]){
        const a=wr(q[0],q[1]);
        ctx.save();ctx.translate(a.x,a.y);ctx.rotate(q[4]);
        ctx.fillStyle=night?'#40342c':'#7e5f40';ctx.fillRect(-5,-5,q[2]+10,q[3]+10);
        ctx.fillStyle=night?'#66756a':'#cdd8c9';ctx.fillRect(0,0,q[2],q[3]);
        ctx.globalAlpha=.5;ctx.fillStyle=pal.accent;ctx.fillRect(q[2]*.1,q[3]*.15,q[2]*.54,q[3]*.42);
        ctx.fillStyle=night?'#4a5d53':'#8fa894';ctx.beginPath();ctx.arc(q[2]*.66,q[3]*.68,q[2]*.22,0,TPI);ctx.fill();
        ctx.globalAlpha=1;ctx.restore();
      }
      const shelf=wr(250,540,150);
      ctx.fillStyle=night?'#45362b':'#8a6746';ctx.fillRect(shelf.x-20,shelf.y,196,13);
      ctx.fillStyle=night?'#352a22':'#6f5338';ctx.fillRect(shelf.x,shelf.y+13,150,9);
      for(let i=0;i<7;i++){
        const h=32+((i*17)%22);
        ctx.fillStyle=[pal.accent,'#d8c7a6','#b6765a','#8fa98c'][i%4];
        ctx.fillRect(shelf.x+2+i*25,shelf.y-h,17,h);
      }
      const pot=wr(430,1190,120), potW=42*pot.s;
      ctx.fillStyle=night?'#5a4437':'#a8744f';
      ctx.beginPath();ctx.moveTo(pot.x-potW*.62,pot.y-58*pot.s);ctx.lineTo(pot.x+potW*.62,pot.y-58*pot.s);
      ctx.lineTo(pot.x+potW*.44,pot.y);ctx.lineTo(pot.x-potW*.44,pot.y);ctx.closePath();ctx.fill();
      for(let i=0;i<7;i++){
        const a=-Math.PI/2+(i-3)*.34, r=64*pot.s;
        ctx.beginPath();ctx.ellipse(pot.x+Math.cos(a)*r*.6,pot.y-62*pot.s+Math.sin(a)*r*.72,
          15*pot.s,30*pot.s,a+Math.PI/2,0,TPI);
        ctx.fillStyle=i%2?(night?'#2f5445':'#3f7a5c'):(night?'#27473b':'#356a50');ctx.fill();
      }
      const pendant=project(cam,cam.x+300,190,90);
      ctx.strokeStyle=night?'#2b2a28':'#5a4938';ctx.lineWidth=3;
      ctx.beginPath();ctx.moveTo(pendant.x,0);ctx.lineTo(pendant.x,pendant.y-16);ctx.stroke();
      const cone=ctx.createLinearGradient(0,pendant.y,0,1120);
      cone.addColorStop(0,night?'rgba(255,212,146,.30)':'rgba(255,232,182,.22)');
      cone.addColorStop(1,'rgba(255,222,164,0)');
      ctx.beginPath();ctx.moveTo(pendant.x-24*pendant.s,pendant.y);ctx.lineTo(pendant.x+24*pendant.s,pendant.y);
      ctx.lineTo(pendant.x+280*pendant.s,1120);ctx.lineTo(pendant.x-280*pendant.s,1120);ctx.closePath();
      ctx.fillStyle=cone;ctx.fill();
      ctx.beginPath();ctx.ellipse(pendant.x,pendant.y,30*pendant.s,10*pendant.s,0,0,TPI);
      ctx.fillStyle=night?'#ffe4a2':'#f7e4b8';ctx.fill();
      ctx.beginPath();ctx.ellipse(pendant.x,pendant.y-4,13*pendant.s,5*pendant.s,0,0,TPI);
      ctx.fillStyle='rgba(255,255,240,.9)';ctx.fill();
      const rugP=project(cam,cam.x,1316,-30);
      ctx.save();ctx.translate(rugP.x,rugP.y);ctx.scale(1,.2);
      const rug=ctx.createRadialGradient(0,0,16,0,0,430*rugP.s);
      rug.addColorStop(0,night?'rgba(76,66,86,.42)':'rgba(198,162,120,.38)');
      rug.addColorStop(.75,night?'rgba(60,52,70,.26)':'rgba(176,140,102,.22)');
      rug.addColorStop(1,'rgba(0,0,0,0)');
      ctx.beginPath();ctx.arc(0,0,430*rugP.s,0,TPI);ctx.fillStyle=rug;ctx.fill();ctx.restore();
      if(!night){
        ctx.save();ctx.globalCompositeOperation='screen';
        const a=wr(-560,470), b=wr(-140,720), far=wr(-780,1230);
        const shaft=ctx.createLinearGradient(a.x,a.y,far.x,far.y);
        shaft.addColorStop(0,dawn?'rgba(255,214,158,.34)':'rgba(255,238,198,.24)');
        shaft.addColorStop(1,'rgba(255,238,198,0)');
        ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,a.y);ctx.lineTo(far.x+430,far.y);ctx.lineTo(far.x-260,far.y);ctx.closePath();
        ctx.fillStyle=shaft;ctx.fill();ctx.restore();
      }
    }else{
      const horizon=project(cam,cam.x,1230,1500).y;
      const sun=project(cam,cam.x-(night?-520:360),night?330:430,1600);
      const glow=ctx.createRadialGradient(sun.x,sun.y,10,sun.x,sun.y,420);
      glow.addColorStop(0,night?'rgba(214,232,255,.34)':dawn?'rgba(255,206,140,.6)':'rgba(255,247,206,.5)');
      glow.addColorStop(1,'rgba(255,240,200,0)');
      ctx.fillStyle=glow;ctx.fillRect(0,0,1080,1920);
      ctx.beginPath();ctx.arc(sun.x,sun.y,night?46:64,0,TPI);
      ctx.fillStyle=night?'#e8eedd':'#fff2c0';ctx.fill();
      for(let layer=0;layer<2;layer++){
        const base=horizon-40-layer*70, tint=layer?[night?'#20344a':'#8fae9a']:[night?'#182a3d':'#a9c3b1'];
        ctx.beginPath();ctx.moveTo(-40,base+80);
        for(let x=-40;x<=1120;x+=70)ctx.lineTo(x,base+Math.sin(x/230+layer)*36+Math.sin(x/91)*13);
        ctx.lineTo(1120,1260);ctx.lineTo(-40,1260);ctx.closePath();ctx.fillStyle=tint[0];ctx.fill();
      }
      for(let i=-2;i<5;i++){
        const h=project(cam,cam.x+i*420,1230,760), w=190*h.s, top=h.y-(160+((i*73)%110))*h.s;
        ctx.fillStyle=night?'#1b2b3c':'#c4b295';ctx.fillRect(h.x-w/2,top,w,h.y-top);
        ctx.fillStyle=night?'#2b3d4f':'#d8cbb0';ctx.fillRect(h.x-w/2,top,w,14);
        for(let r=0;r<2;r++)for(let c=0;c<2;c++){
          ctx.fillStyle=night?(Math.sin(i+r+c)>-.2?'#ffdf9a':'#24384a'):'#8fa6ac';
          ctx.fillRect(h.x-w/2+22+c*(w/2-10),top+42+r*58,w/3.4,34);
        }
      }
      const road=ctx.createLinearGradient(0,horizon,0,1920);
      road.addColorStop(0,night?'#2a3644':dawn?'#a98a6b':'#a89e82');
      road.addColorStop(1,night?'#161f2a':dawn?'#6f5540':'#6f6450');
      ctx.fillStyle=road;ctx.fillRect(0,horizon,1080,1920-horizon);
      ctx.beginPath();ctx.moveTo(300,1920);ctx.lineTo(540,horizon);ctx.lineTo(760,1920);ctx.closePath();
      ctx.fillStyle=night?'#33404d':'rgba(216,202,168,.55)';ctx.fill();
      for(const x of [-380,420]){
        const p=project(cam,cam.x+x,1230,180), top=p.y-560*p.s;
        ctx.strokeStyle=night?'#34404a':'#6a6350';ctx.lineWidth=10*p.s;
        ctx.beginPath();ctx.moveTo(p.x,top);ctx.lineTo(p.x,p.y);ctx.stroke();
        const lamp=ctx.createRadialGradient(p.x,top,2,p.x,top,120*p.s);
        lamp.addColorStop(0,night?'rgba(255,226,150,.55)':'rgba(255,244,200,.18)');lamp.addColorStop(1,'rgba(255,226,150,0)');
        ctx.beginPath();ctx.arc(p.x,top,120*p.s,0,TPI);ctx.fillStyle=lamp;ctx.fill();
      }
    }
    for(let i=0;i<12;i++){
      const x=110+i*79+Math.sin(t*.5+i)*22, y=520+((i*137)%740)+Math.cos(t*.4+i)*26;
      const alpha=.10+.14*Math.abs(Math.sin(t*1.1+i));
      ctx.beginPath();ctx.arc(x,y,2.2+(i%3),0,TPI);ctx.fillStyle=`rgba(255,244,214,${alpha})`;ctx.fill();
    }
  }
  function grade3(scene,t,pal){
    const night=['dusk','night'].includes(scene.time_of_day);
    ctx.save();ctx.globalCompositeOperation='soft-light';
    const grade=ctx.createLinearGradient(0,0,1080,1920);
    grade.addColorStop(0,night?'rgba(58,96,150,.34)':'rgba(255,196,120,.20)');
    grade.addColorStop(.55,'rgba(255,255,255,0)');
    grade.addColorStop(1,night?'rgba(20,40,70,.30)':'rgba(70,120,110,.16)');
    ctx.fillStyle=grade;ctx.fillRect(0,0,1080,1920);
    ctx.globalCompositeOperation='source-over';
    const vignette=ctx.createRadialGradient(540,1000,340,540,1000,1160);
    vignette.addColorStop(0,'rgba(0,0,0,0)');
    vignette.addColorStop(.72,'rgba(6,10,14,.10)');
    vignette.addColorStop(1,'rgba(4,7,10,.42)');
    ctx.fillStyle=vignette;ctx.fillRect(0,0,1080,1920);
    const top=ctx.createLinearGradient(0,0,0,330);
    top.addColorStop(0,'rgba(6,12,18,.34)');top.addColorStop(1,'rgba(6,12,18,0)');
    ctx.fillStyle=top;ctx.fillRect(0,0,1080,330);
    ctx.restore();
  }
  function drawer3(cam,scene,actor,bible,index,t,obj,gaze,depth=0){
    const p=actor.body_pose||{};
    const skin=SKIN, hair=HAIR;
    const shirt=(bible&&bible.shirt)||'#3e8e7a';
    const pants='#303a49';
    const ax=actor.x;
    const bob=(p.breath||0)*.6;
    const tilt=Math.max(-.13,Math.min(.13,(p.tilt||0)*Math.PI/180));
    const pelvisY=-112+bob, chestY=-196+bob, headY=-258+bob;
    const feet=p.feet||[[-25,0],[25,0]];
    const legs=[0,1].map(i=>{
      const hip={x:i?20:-20,y:pelvisY,z:i?6:-6};
      const target={x:(i?1:-1)*22+feet[i][0]*.30,y:-7-feet[i][1]*.92,z:i?8:-8};
      const solved=ik2([hip.x,hip.y],[target.x,target.y],55,49,0);
      return {hip,knee:{x:solved[0][0],y:solved[0][1],z:hip.z},ankle:{x:solved[1][0],y:solved[1][1],z:target.z}};
    });
    const speak=!!p.speaking, beat=Math.sin(t*2.6+index*1.9);
    const grip=obj&&obj.kind!=='none'&&obj.owner===actor.id;
    const gripLocal=obj?{x:obj.x-ax,y:obj.y-1230}:{x:0,y:0};
    const receive=obj&&obj.kind!=='none'&&!grip&&Math.abs(obj.x-ax)<=150;
    const arms=[0,1].map(i=>{
      const shoulder={x:i?47:-47,y:chestY+8,z:i?-7:7};
      const mine=((gripLocal.x<0)===(i===0));
      const holds=grip&&mine, takes=receive&&mine;
      let target;
      if(holds)target={x:gripLocal.x+(i?4:-4),y:gripLocal.y+6,z:i?-17:17};
      else if(takes)target={x:gripLocal.x+(i?-8:8),y:gripLocal.y+18,z:i?-12:12};
      else if(speak)target={x:(i?24:-28)+beat*(i?-8:8),y:chestY+44+beat*9,z:shoulder.z};
      else target={x:(i?47:-47)+Math.sin(t*1.3+index)*2,y:chestY+78+(i?-4:2),z:shoulder.z};
      const solved=ik2([shoulder.x,shoulder.y],[target.x,target.y],44,40,i?-.18:.18);
      return {shoulder,elbow:{x:solved[0][0],y:solved[0][1],z:shoulder.z},
              hand:{x:solved[1][0],y:solved[1][1],z:(target.z||0)},holds,takes};
    });
    const local=(point)=>({x:ax+point.x,y:1230+point.y,z:(point.z||0)+depth});
    contactShadow(cam,ax,depth,132);
    const farLeg=legs[0], nearLeg=legs[1], farArm=arms[0], nearArm=arms[1];
    const shoe=(leg,side,z)=>{
      const P=project(cam,ax+leg.ankle.x,1230+leg.ankle.y,leg.ankle.z+z);
      ctx.save();ctx.translate(P.x,P.y);ctx.rotate(side*.09);
      const shade=ctx.createLinearGradient(0,-12*P.s,0,12*P.s);
      shade.addColorStop(0,'#4d3c34');shade.addColorStop(.55,'#2e2523');shade.addColorStop(1,'#191413');
      ctx.beginPath();ctx.ellipse(side*4*P.s,0,19*P.s,10.5*P.s,0,0,TPI);ctx.fillStyle=shade;ctx.fill();
      ctx.strokeStyle='rgba(24,18,16,.85)';ctx.lineWidth=Math.max(1.5,2*P.s);ctx.stroke();
      ctx.beginPath();ctx.ellipse(side*7*P.s,-4*P.s,10*P.s,3.4*P.s,0,0,TPI);ctx.fillStyle='rgba(255,244,224,.14)';ctx.fill();
      ctx.restore();
    };
    limb3(cam,local(farLeg.hip),local(farLeg.knee),11.5,9.5,tone(pants,.10));
    sphere3(cam,local(farLeg.knee),9,tone(pants,.04));
    limb3(cam,local(farLeg.knee),local(farLeg.ankle),9.5,8,pants);
    shoe(farLeg,-1,6);
    limb3(cam,local(farArm.shoulder),local(farArm.elbow),11,9.5,tone(skin,-.10));
    sphere3(cam,local(farArm.elbow),8.5,tone(skin,-.12));
    limb3(cam,local(farArm.elbow),local(farArm.hand),9.5,8,tone(skin,-.10));
    sphere3(cam,local(farArm.hand),8.5,tone(skin,-.10));
    limb3(cam,local({x:-20,y:pelvisY+6,z:0}),local({x:20,y:pelvisY+6,z:0}),18,18,pants);
    const shL=project(cam,ax-47,1230+chestY+6,depth), shR=project(cam,ax+47,1230+chestY+6,depth);
    const waL=project(cam,ax-32,1230+pelvisY+6,depth), waR=project(cam,ax+32,1230+pelvisY+6,depth);
    const torso=ctx.createLinearGradient(shL.x-26,shL.y,waR.x+26,waR.y);
    torso.addColorStop(0,tone(shirt,.36));torso.addColorStop(.46,tone(shirt,.04));torso.addColorStop(1,tone(shirt,-.38));
    ctx.beginPath();
    ctx.moveTo(shL.x,shL.y);
    ctx.quadraticCurveTo((shL.x+shR.x)/2,shL.y-15*shL.s,shR.x,shR.y);
    ctx.quadraticCurveTo(waR.x+7*waR.s,(shR.y+waR.y)/2,waR.x,waR.y);
    ctx.quadraticCurveTo((waL.x+waR.x)/2,waR.y+15*waR.s,waL.x,waL.y);
    ctx.quadraticCurveTo(waL.x-7*waL.s,(shL.y+waL.y)/2,shL.x,shL.y);
    ctx.closePath();ctx.fillStyle=torso;ctx.fill();
    ctx.strokeStyle='rgba(40,27,22,.55)';ctx.lineWidth=Math.max(2,3*shL.s);ctx.stroke();
    ctx.beginPath();ctx.moveTo((shL.x+shR.x)/2-shL.s*17,shL.y-2);
    ctx.lineTo((shL.x+shR.x)/2,shL.y+shL.s*32);ctx.lineTo((shL.x+shR.x)/2+shL.s*17,shL.y-2);
    ctx.strokeStyle=tone(shirt,-.38);ctx.lineWidth=Math.max(2,3.2*shL.s);ctx.stroke();
    ctx.strokeStyle=tone(shirt,-.34);ctx.lineWidth=Math.max(1.5,2.4*shL.s);
    ctx.beginPath();ctx.moveTo(shL.x+18*shL.s,shL.y+30*shL.s);
    ctx.quadraticCurveTo(shL.x+10*shL.s,shL.y+72*shL.s,waL.x+12*waL.s,waL.y-14*waL.s);
    ctx.moveTo(shR.x-22*shR.s,shR.y+38*shR.s);
    ctx.quadraticCurveTo(shR.x-12*shR.s,shR.y+80*shR.s,waR.x-10*waR.s,waR.y-18*waR.s);
    ctx.stroke();
    limb3(cam,local({x:0,y:chestY-8,z:0}),local({x:0,y:headY+30,z:0}),13,12,tone(skin,-.12));
    // Head: a shaded volume with articulated mouth, gaze and brows.
    const center=project(cam,ax,1230+headY,depth), R=44*center.s;
    ctx.save();ctx.translate(center.x,center.y);ctx.rotate(tilt);
    const hairStyle=(bible&&bible.hair)||'short';
    ctx.beginPath();ctx.ellipse(0,-R*.36,R*1.1,R*.96,0,0,TPI);
    const hairBack=ctx.createLinearGradient(-R,-R,R*.7,R);
    hairBack.addColorStop(0,tone(hair,.28));hairBack.addColorStop(.6,hair);hairBack.addColorStop(1,tone(hair,-.34));
    ctx.fillStyle=hairBack;ctx.fill();
    for(const s of [-1,1]){
      ctx.beginPath();ctx.ellipse(s*R*.98,R*.05,R*.15,R*.21,0,0,TPI);
      ctx.fillStyle=tone(skin,-.16);ctx.fill();
      ctx.strokeStyle='rgba(58,40,32,.6)';ctx.lineWidth=R*.04;ctx.stroke();
    }
    const face=ctx.createRadialGradient(-R*.34,-R*.4,R*.06,0,R*.06,R*1.14);
    face.addColorStop(0,tone(skin,.30));face.addColorStop(.52,skin);face.addColorStop(1,tone(skin,-.36));
    ctx.beginPath();ctx.arc(0,0,R,0,TPI);ctx.fillStyle=face;ctx.fill();
    ctx.strokeStyle='rgba(58,40,32,.72)';ctx.lineWidth=R*.05;ctx.stroke();
    const curl=(dx,dy,rr)=>{
      ctx.beginPath();ctx.arc(dx*R,dy*R,rr*R,0,TPI);
      const g=ctx.createRadialGradient(dx*R-rr*R*.3,dy*R-rr*R*.35,rr*R*.1,dx*R,dy*R,rr*R*1.1);
      g.addColorStop(0,tone(hair,.34));g.addColorStop(.6,hair);g.addColorStop(1,tone(hair,-.28));
      ctx.fillStyle=g;ctx.fill();
    };
    if(hairStyle==='curly'){
      for(const q of [[-.78,-.42,.42],[-.42,-.72,.42],[0,-.84,.44],[.42,-.72,.4],[.78,-.42,.36],[-.9,-.06,.3],[.9,-.06,.28]])curl(...q);
    }else if(hairStyle==='wild'){
      for(let i=0;i<10;i++){
        const a=Math.PI*1.02+i*Math.PI/9, r0=R*.82;
        ctx.beginPath();ctx.moveTo(Math.cos(a-.16)*r0,Math.sin(a-.16)*r0);
        ctx.lineTo(Math.cos(a)*r0*1.34,Math.sin(a)*r0*1.34);
        ctx.lineTo(Math.cos(a+.16)*r0,Math.sin(a+.16)*r0);ctx.closePath();
        ctx.fillStyle=tone(hair,i%2?.12:-.10);ctx.fill();
      }
    }else{
      ctx.beginPath();ctx.ellipse(0,-R*.46,R*.98,R*.66,0,Math.PI,TPI);
      const fringe=ctx.createLinearGradient(-R,-R,R*.4,0);
      fringe.addColorStop(0,tone(hair,.3));fringe.addColorStop(1,tone(hair,-.14));
      ctx.fillStyle=fringe;ctx.fill();
      ctx.beginPath();ctx.ellipse(-R*.34,-R*.42,R*.44,R*.34,-.3,0,TPI);ctx.fillStyle=tone(hair,.10);ctx.fill();
    }
    const open=Math.max(0,Math.min(1,((p.blink??1)-.18)/.82));
    const ex=R*.33, ey=-R*.02, look=Math.max(-1,Math.min(1,gaze||0));
    for(const s of [-1,1]){
      const cx=s*ex+look*R*.045;
      if(open<.26){
        ctx.beginPath();ctx.moveTo(cx-R*.16,ey);ctx.quadraticCurveTo(cx,ey+R*.05,cx+R*.16,ey);
        ctx.strokeStyle='#33241f';ctx.lineWidth=R*.06;ctx.lineCap='round';ctx.stroke();
      }else{
        ctx.beginPath();ctx.ellipse(cx,ey,R*.142,R*.175*open,0,0,TPI);ctx.fillStyle='#fdf8ee';ctx.fill();
        ctx.strokeStyle='rgba(58,40,32,.55)';ctx.lineWidth=R*.028;ctx.stroke();
        ctx.beginPath();ctx.arc(cx+look*R*.05,ey+R*.012,R*.083,0,TPI);ctx.fillStyle='#2c211d';ctx.fill();
        ctx.beginPath();ctx.arc(cx+look*R*.05-R*.03,ey-R*.03,R*.026,0,TPI);ctx.fillStyle='#fff';ctx.fill();
        ctx.beginPath();ctx.moveTo(cx-R*.15,ey-R*.09*open);ctx.quadraticCurveTo(cx,ey-R*.15*open,cx+R*.15,ey-R*.09*open);
        ctx.strokeStyle='rgba(58,40,32,.65)';ctx.lineWidth=R*.026;ctx.stroke();
      }
    }
    const tension=p.tension||0;
    for(const s of [-1,1]){
      ctx.save();ctx.translate(s*R*.34,-R*.30-Math.max(0,tension)*R*.05);ctx.rotate(s*tension*.20);
      ctx.beginPath();ctx.moveTo(-R*.17,0);ctx.quadraticCurveTo(0,-R*.05,R*.17,0);
      ctx.strokeStyle=tone(hair,-.12);ctx.lineWidth=R*.068;ctx.lineCap='round';ctx.stroke();ctx.restore();
    }
    ctx.beginPath();ctx.ellipse(0,R*.12,R*.075,R*.05,0,0,TPI);ctx.fillStyle=tone(skin,-.18);ctx.fill();
    const [opening,rounding,spread]=p.mouth||[0,0,0];
    const my=R*.36;
    if(p.speaking&&opening>.10){
      const w=R*(.17+spread*.16-rounding*.08), h=R*(.03+opening*.22);
      ctx.beginPath();ctx.ellipse(0,my,w,h,0,0,TPI);ctx.fillStyle='#6d2f33';ctx.fill();
      ctx.beginPath();ctx.ellipse(0,my+h*.22,w*.68,h*.5,0,0,TPI);ctx.fillStyle='#3c1a1e';ctx.fill();
      if(opening>.5){ctx.beginPath();ctx.ellipse(0,my+h*.55,w*.44,h*.28,0,0,TPI);ctx.fillStyle='#c4777e';ctx.fill();}
      ctx.strokeStyle='rgba(70,34,32,.6)';ctx.lineWidth=R*.03;ctx.stroke();
    }else{
      const curve=(p.speaking?0:(tension<0?.16:.04))*R;
      ctx.beginPath();ctx.moveTo(-R*.16,my);ctx.quadraticCurveTo(0,my+curve,-R*.16*-1,my);
      ctx.strokeStyle='#7c4a45';ctx.lineWidth=R*.05;ctx.lineCap='round';ctx.stroke();
    }
    if(tension<.25&&!p.speaking){
      for(const s of [-1,1]){
        ctx.beginPath();ctx.ellipse(s*R*.58,R*.22,R*.16,R*.08,0,0,TPI);
        ctx.fillStyle='rgba(230,150,132,.28)';ctx.fill();
      }
    }
    if((bible&&bible.accessory)==='glasses'){
      ctx.strokeStyle='rgba(52,44,38,.8)';ctx.lineWidth=R*.035;
      for(const s of [-1,1]){ctx.beginPath();ctx.arc(s*R*.34,ey,R*.23,0,TPI);ctx.stroke();}
      ctx.beginPath();ctx.moveTo(-R*.11,ey);ctx.lineTo(R*.11,ey);ctx.stroke();
    }
    ctx.restore();
    limb3(cam,local(nearLeg.hip),local(nearLeg.knee),12,10,pants);
    sphere3(cam,local(nearLeg.knee),9.5,tone(pants,.08));
    limb3(cam,local(nearLeg.knee),local(nearLeg.ankle),10,8.5,tone(pants,.06));
    shoe(nearLeg,1,0);
    limb3(cam,local(nearArm.shoulder),local(nearArm.elbow),12,10,skin);
    sphere3(cam,local(nearArm.elbow),9,skin);
    limb3(cam,local(nearArm.elbow),local(nearArm.hand),10,8.5,skin);
    sphere3(cam,local(nearArm.hand),9.5,skin);
    const knuckle=project(cam,ax+nearArm.hand.x,1230+nearArm.hand.y,nearArm.hand.z+depth);
    ctx.strokeStyle=tone(skin,-.30,.55);ctx.lineWidth=Math.max(1,1.4*knuckle.s);
    for(let f=-1;f<=1;f++){
      ctx.beginPath();ctx.moveTo(knuckle.x+f*4*knuckle.s,knuckle.y+1*knuckle.s);
      ctx.lineTo(knuckle.x+f*4.6*knuckle.s,knuckle.y+8*knuckle.s);ctx.stroke();
    }
    ctx.beginPath();ctx.moveTo(knuckle.x+7*knuckle.s,knuckle.y+1*knuckle.s);
    ctx.quadraticCurveTo(knuckle.x+12*knuckle.s,knuckle.y+4*knuckle.s,knuckle.x+8*knuckle.s,knuckle.y+7*knuckle.s);
    ctx.stroke();
    if(nearArm.holds||farArm.holds||nearArm.takes||farArm.takes){
      const hand=nearArm.holds||nearArm.takes?nearArm.hand:farArm.hand;
      sphere3(cam,local({x:hand.x,y:hand.y,z:-19}),6,tone(skin,.06));
    }
  }
  function cinematic3DScene(scene,t,pal,data){
    const direction=scene.direction_frame, obj=scene.object, actors=scene.actors;
    const lead=actors.find(actor=>actor.id===direction.lead)||actors[0];
    const groupX=actors.reduce((sum,actor)=>sum+actor.x,0)/actors.length;
    const detail=direction.camera==='insert', close=direction.camera==='close', tracking=direction.camera==='tracking';
    const focusX=detail?obj.x:close?lead.x:tracking?groupX+(lead.x-groupX)*.32:groupX;
    const zoomBase={wide:.9,medium:1.02,close:1.52,insert:1.78,tracking:.98,low:1.06}[direction.camera]||1;
    const progress=Math.max(0,Math.min(1,direction.shot_progress||0));
    const zoom=zoomBase*(.985+.03*Math.sin(Math.PI*progress));
    const cam={x:detail?obj.x:focusX,y:detail?obj.y-30:close?1150:1210,depth:760,
               focal:1180*zoom,cx:540,cy:1000};
    cam.cx+=Math.sin(t*.31)*2.2;cam.cy+=Math.cos(t*.27)*1.6;
    const night=['dusk','night'].includes(scene.time_of_day);
    room3(cam,scene,t,pal);
    if(obj.kind!=='none'&&obj.table_y)table3(cam,obj.x,obj.table_y,168,night);
    const ordered=actors.slice().sort((a,b)=>a.x-b.x);
    for(const actor of ordered){
      const index=scene.characters.findIndex(person=>person.id===actor.id);
      const bible=scene.characters[index]||{};
      const partner=actors.find(other=>other.id!==actor.id);
      const attention=(actor.body_pose&&actor.body_pose.attention)||0;
      const objectDir=obj.kind==='none'?0:Math.sign(obj.x-actor.x);
      const partnerDir=partner?Math.sign(partner.x-actor.x):0;
      const depth=actor.id===direction.lead?-36:56;
      drawer3(cam,scene,actor,bible,index,t,obj,objectDir+(partnerDir-objectDir)*attention,depth);
    }
    if(obj.kind!=='none'){
      prop3(cam,obj.x,obj.y,-24,obj.kind,pal.accent);
      if(obj.owner){
        const holder=actors.find(actor=>actor.id===obj.owner);
        if(holder){
          const sign=Math.sign(holder.x-obj.x)||1;
          const width={book:37,box:42,phone:23,coin:30,cup:21,broom:12,sign:42,lamp:10,cards:27}[obj.kind]||18;
          const P=project(cam,obj.x+sign*width,obj.y+11,-30);
          ctx.beginPath();ctx.arc(P.x,P.y,10*P.s,0,TPI);ctx.fillStyle=tone(SKIN,.02);ctx.fill();
          ctx.strokeStyle='rgba(58,40,32,.6)';ctx.lineWidth=Math.max(1.5,2*P.s);ctx.stroke();
        }
      }
    }
    // A soft out-of-focus foreground edge sells the depth of the midground.
    ctx.save();
    const edge=ctx.createLinearGradient(0,0,170,0);
    edge.addColorStop(0,'rgba(16,11,8,.62)');edge.addColorStop(.55,'rgba(16,11,8,.20)');edge.addColorStop(1,'rgba(16,11,8,0)');
    ctx.fillStyle=edge;ctx.fillRect(0,700,180,1220);
    ctx.restore();
    grade3(scene,t,pal);
    const cue=data.captionCues.find(c=>c.start<=t&&t<c.end);
    if(cue){
      const panel=ctx.createLinearGradient(0,1515,0,1701);
      panel.addColorStop(0,'rgba(17,27,37,.90)');panel.addColorStop(1,'rgba(8,14,22,.95)');
      ctx.beginPath();ctx.roundRect(75,1515,930,186,28);ctx.fillStyle=panel;ctx.fill();
      ctx.strokeStyle='rgba(255,246,226,.10)';ctx.lineWidth=2;ctx.stroke();
      ctx.fillStyle=pal.accent;ctx.beginPath();ctx.roundRect(112,1538,46,5,3);ctx.fill();
      ctx.font=font(data.captionFontSize||46,true);ctx.textAlign='center';ctx.textBaseline='top';
      ctx.fillStyle='#FFF6E2';
      cue.text.split('\n').slice(0,2).forEach((line,i)=>ctx.fillText(line,540,1562+i*68,850));
    }
  }
  function cinematicScene(model,t,pal,data){
    // Full-frame animated scene: one large character, two reacting neighbours,
    // a night forest and a short caption band. No label cards or step panels.
    const phase=model.phase, cast=castOf(model.scene), looks=model.characters||[];
    sceneBackdrop(pal,t,phase,{...(model.visual_scene||{}),...(model.shot||{})});
    const pocong=cast[0], pak=cast[1]||cast[0], ronda=cast[2]||cast[0];
    const shake=Math.sin(t*7)*1.6;
    ctx.save();ctx.translate(540+shake,980);ctx.scale(1.06,1.06);ctx.translate(-540,-980);
    person(215,1210,t,phase<2?'curious':'calm',pak.s,.9,lookFrom(pak,looks[1],1));
    person(865,1210,t,phase<2?'hold':'help',ronda.s,.9,lookFrom(ronda,looks[2],2));
    person(540,1240,t,phase<2?'gasp':phase===2?'worried':'calm',pocong.s,1.85,lookFrom(pocong,looks[0],0));
    if(phase<2){
      bubble(840,720,'?','#d08a65');bubble(250,790,'?','#d08a65');
    }else bubble(540,650,'check',pal.accent);
    ctx.restore();
    ellipse(540,1550,215,30,'rgba(8,14,11,.35)');
    rect(70,1600,940,220,26,'rgba(10,16,24,.76)');
    const cue=data.captionCues.find(c=>c.start<=t&&t<c.end);
    if(cue){
      ctx.font=font(data.captionFontSize||46,true);ctx.textAlign='center';ctx.textBaseline='top';
      ctx.fillStyle='#FFF6E2';
      cue.text.split('\n').slice(0,2).forEach((v,i)=>ctx.fillText(v,540,1640+i*72));
    }
  }
  function personScene(model,t,pal){
    const stage=model.stage_starts||[0,4,8], phase=model.phase, scene=model.scene;
    const inCough=scene==='drink_choking'&&phase>=2&&phase<3&&t>stage[1]+(stage[2]-stage[1])*.4;
    const tense=scene==='drink_choking'&&(inCough||phase===2);
    if(scene==='pocong_ronda')nightBackdrop(t);else dramaticBackdrop(t,pal,tense);
    ctx.save();
    const zoom=scene==='pocong_ronda'?1.04:scene==='drink_choking'?(phase===1?1.18:phase===2?1.28:1.03):(phase===2?1.1:1.02);
    const shake=scene==='pocong_ronda'?Math.sin(t*9)*1.2:tense?Math.sin(t*23)*3.5:0;
    ctx.translate(540+shake,1000);ctx.scale(zoom,zoom);ctx.translate(-540,-1000);
    rect(110,930,860,26,12,'#c9b79a');rect(120,956,22,360,8,'#b5a184');rect(940,956,22,360,8,'#b5a184');
    const cast=castOf(scene), a=cast[0], b=cast[1]||cast[0];
    if(scene==='drink_choking'){
      const mood=phase===0?'curious':phase===1?'hold':inCough?'cough':phase===3?'calm':'gasp';
      person(inCough?420:360,1180,t,mood,a.s,inCough?1.5:1.2,a);
      if(inCough){
        glass(640,1050,0);
        for(let i=0;i<4;i++){const ang=t*5+i;ellipse(560+i*28,1000+Math.sin(ang)*14,5,9,'rgba(150,205,225,.8)');}
        path([[500,860],[560,900]],'rgba(255,220,160,.8)',6);
      }else if(phase<3)glass(mood==='gasp'?408:360,mood==='gasp'?1090:1030,mood==='gasp'?-.62:0);
      if(phase>=2||model.complete){
        person(790,1180,t,phase===3?'help':'worried',b.s,phase===3?1.15:1.02,b);
        if(inCough)path([[700,1120],[640,1120]],'#f0d3b0',16);
        if(phase===3){bubble(575,990,'check',pal.accent);ellipse(575,930,150,60,'rgba(255,220,150,.18)');}
      }
    }else if(scene==='then_now'||scene==='choice_ab'){
      person(320,1180,t,phase<2?'curious':'calm',a.s,1.12,a);
      person(800,1180,t,phase<2?'hold':'help',b.s,1.12,b);
      object(320,1240,scene==='then_now'?'book':'phone',pal.accent);
      object(800,1240,phase<2?'phone':'book',pal.warm);
      if(phase>=2)bubble(560,820,'check',pal.accent);
    }else if(scene==='myth_fact'||scene==='wrong_right'){
      person(340,1180,t,phase<2?'curious':phase===2?'worried':'calm',a.s,1.14,a);
      person(780,1180,t,phase<2?'hold':phase===2?'gasp':'help',b.s,1.14,b);
      bubble(340,880,phase<2?'?':'check',phase<2?'#d08a65':pal.accent);
      object(780,1240,'box',pal.warm);
    }else if(scene==='problem_solution'||scene==='three_steps'){
      const spots=[260,540,820],moods=['curious','hold',model.complete?'calm':'help'];
      spots.forEach((x,i)=>{
        const who=i===0?a:i===1?b:cast[i%cast.length];
        person(x,1180,t,moods[i],who.s,.86,who);
        ellipse(x,880,30,30,pal.accent);
        text(String(i+1),x-7,860,30,34,'#fff',true,1);
      });
      object(540,1240,'box',pal.warm);
    }else if(scene==='pocong_ronda'){
      person(300,1180,t,phase<2?'curious':'calm',a.s,1.04,a);
      person(560,1180,t,phase<2?'worried':'help',b.s,1.02,b);
      person(830,1180,t,phase<2?'hold':'calm',cast[2].s,1.0,cast[2]);
      bubble(560,860,phase>=2?'check':'?',phase>=2?pal.accent:'#d08a65');
    }else{
      person(360,1180,t,phase===0?'curious':phase===3?'calm':'help',a.s,1.18,a);
      person(790,1180,t,phase<2?'hold':'help',b.s,1.1,b);
      const prop=scene==='cooking'?'pan':scene==='honesty'||scene==='queueing'?'coin'
        :scene==='tidying'?'broom':scene==='card_game'?'cards':scene==='listening'?'book':'book';
      object(360,1240,prop,pal.accent);
      if(scene==='cooking')ellipse(790,1240,44,26,'rgba(255,220,160,.35)');
      if(phase>=2)bubble(600,830,'check',pal.accent);
    }
    ctx.restore();
    rect(60,1385,960,170,24,'rgba(255,250,238,.86)');
    const notes={drink_choking:'Minum pelan-pelan, sisipkan jeda.',sharing:'Berbagi membuat semua dapat kesempatan.',
      apology:'Mengakui kesalahan membuka jalan perbaikan.',helping:'Menolong dimulai dari satu tangan.',
      queueing:'Antre memberi giliran untuk semua.',tidying:'Merapikan membuat ruang nyaman.',
      listening:'Mendengarkan membuat jawaban lebih jelas.',gratitude:'Terima kasih membuat usaha terlihat.',
      greeting:'Sapa sederhana membuat orang merasa dikenal.',honesty:'Kejujuran menjaga kepercayaan.',
      homework:'Satu langkah kecil menyelesaikan tugas.',then_now:'Konteks berubah, tujuan tetap jelas.',
      myth_fact:'Cerita yang diulang belum tentu fakta.',wrong_right:'Urutan yang tepat membuat hasil lebih aman.',
      problem_solution:'Satu langkah kecil memulai perubahan.',three_steps:'Satu langkah demi langkah, tanpa terburu-buru.',
      choice_ab:'Pilih sesuai kebutuhan, bukan tekanan.',cooking:'Membantu di dapur dimulai dari langkah kecil.',
      card_game:'Bermain bersama lebih seru kalau bergiliran.',
      pocong_ronda:'Kaget sebentar, tertawa bareng tetangga.',everyday:'Satu kebiasaan baik cukup untuk hari ini.'};
    const night=model.scene==='pocong_ronda';
    text(notes[scene]||notes.everyday,150,640,780,36,night?'#F7F3E8':pal.ink,true,2);
    if(model.complete)text('Cerita selesai. Tidak ada janji hasil untuk semua orang.',150,700,780,23,
      night?'#C9C4DB':MUTED,false,1);
  }
  function productionScene(model,t,pal,data){
    const scene=model.production_scene, obj=scene.object;
    if(scene.direction_frame){
      if(data.localCinematic&&scene.actors.every(actor=>actor.body_pose))cinematic3DScene(scene,t,pal,data);
      else directedScene(scene,t,pal,data);
      return;
    }
    sceneBackdrop(pal,t,model.phase,scene);
    ctx.save();
    const zoom={wide:.96,medium:1.05,close:1.16,low:1.01}[scene.camera]||1;
    ctx.translate(540,1130);ctx.scale(zoom,zoom);ctx.translate(-540,-1130);
    scene.actors.forEach((actor,i)=>{
      const bible=scene.characters[i];
      const active=scene.progress>0&&scene.progress<1;
      const pose=actor.motion==='walk'&&!active?'wait':actor.motion;
      const look={...lookFrom({},bible,i),pose,hand:[obj.x-actor.x,obj.y-1230]};
      person(actor.x,1230,t,pose==='observe'?'curious':pose==='give'?'help':'calm',bible.shirt,1,look);
    });
    const _lampP=typeof scene.progress==='number'?scene.progress:0;
    const _lampOn=obj.kind!=='lamp'||(!/mati/i.test(String(scene.end_state||''))||/menyala/i.test(String(scene.end_state||'')))||((!/mati/i.test(String(scene.initial_state||''))||/menyala/i.test(String(scene.initial_state||'')))&&_lampP<.45);
    if(obj.kind!=='none')object(obj.x,obj.y,obj.kind,pal.accent,_lampOn);
    ctx.restore();
    rect(70,1600,940,220,26,'rgba(18,28,34,.74)');
    const cue=data.captionCues.find(c=>c.start<=t&&t<c.end);
    if(cue){
      ctx.font=font(data.captionFontSize||46,true);ctx.textAlign='center';ctx.textBaseline='top';ctx.fillStyle='#FFF6E2';
      cue.text.split('\n').slice(0,2).forEach((v,i)=>ctx.fillText(v,540,1640+i*72));
    }
  }
  function directedScene(scene,t,pal,data){
    const obj=scene.object;
    const direction=scene.direction_frame;
    const lead=scene.actors.find(actor=>actor.id===direction.lead);
    const detail=direction.camera==='insert', close=direction.camera==='close';
    const groupX=scene.actors.reduce((sum,actor)=>sum+actor.x,0)/scene.actors.length;
    const tracking=direction.camera==='tracking';
    const focusX=detail?obj.x:close?lead.x:tracking
      ?data.localCinematic?groupX+(lead.x-groupX)*.26:lead.x:groupX;
    const cameraX=Math.max(230,Math.min(850,focusX));
    const parallaxX=540-cameraX;
    const drift=(direction.shot_progress-.5)*(detail?14:26);
    const nominalZoom={wide:1.24,medium:1.52,close:2.58,insert:2.4,tracking:1.74,low:1.54}[direction.camera];
    const groupWidth=2*Math.max(...scene.actors.map(actor=>Math.abs(actor.x-cameraX)))+150;
    const zoom=close||detail||tracking?nominalZoom:Math.min(nominalZoom,960/groupWidth);
    const night=['dusk','night'].includes(scene.time_of_day);
    const indoors=['home','canteen','office','school'].includes(scene.setting);
    const sky=ctx.createLinearGradient(0,0,0,1920);
    sky.addColorStop(0,night?'#17253e':'#9ec4ce');
    sky.addColorStop(.60,night?'#42546a':'#efd8ae');
    sky.addColorStop(1,night?'#253a49':'#b7ad82');
    ctx.fillStyle=sky;ctx.fillRect(0,0,1080,1920);
    // Far buildings and lighting have their own depth. The picture camera
    // never transforms the title or caption canvas below.
    ctx.save();ctx.translate(parallaxX*.24+drift*.3,0);
    if(data.backgroundImage){
      const image=data.backgroundImage;
      const scale=Math.max(1260/image.width,1460/image.height);
      const width=image.width*scale, height=image.height*scale;
      ctx.drawImage(image,(1080-width)/2,(1320-height)/2,width,height);
    }else if(data.localCinematic&&indoors){
      rect(-100,535,1280,705,4,night?'#4e6263':'#ddc6a6');
      if(scene.setting==='home'){
        path([[-100,601],[160,456],[600,422],[1150,579]],night?'#313a44':'#725647',49);
        rect(77,583,24,657,5,'#876d53');
        rect(754,584,24,657,5,'#876d53');
        rect(197,646,224,273,4,night?'#a39771':'#9ab8b8','#866c55',11);
        path([[309,650],[309,916]],'#886d55',6);
        rect(853,665,169,532,6,night?'#514c45':'#91735b');
      }else if(scene.setting==='school'){
        rect(172,629,690,285,8,'#526762','#a1835e',13);
        path([[221,715],[444,715],[704,715]],'rgba(230,230,212,.27)',3);
        rect(75,986,235,20,6,'#846e55');rect(99,1004,13,137,4,'#846e55');
      }else if(scene.setting==='canteen'){
        rect(-60,584,1190,73,6,night?'#886454':'#ab7053');
        for(let i=0;i<8;i++)rect(158*i,584,74,73,0,'#dfccae');
        rect(87,868,850,45,6,'#8e7254');rect(110,910,804,326,4,'#a88c62');
        for(const x of [200,270,352])rect(x,819,32,48,7,'#d7cab1');
      }else{
        rect(177,592,484,277,9,night?'#62737a':'#96b9bf','#eee2c8',9);
        path([[420,596],[420,865]],'#e9ddc7',9);
        rect(804,809,157,89,9,'#405656');rect(866,896,25,35,5,'#405656');
        rect(725,930,318,29,6,'#94795e');rect(748,957,16,241,3,'#94795e');
      }
    }else for(let i=-1;i<5;i++){
      const x=i*285, y=660+(i%2)*45;
      rect(x,y,245,575,8,night?'#364859':indoors?'#d4b68d':'#9ba798');
      rect(x+39,y+105,160,176,9,night?'#697d8a':'#b6d6d8','#eee1c9',5);
      path([[x+119,y+105],[x+119,y+281]],'#eee1c9',6);
      if(!indoors)polygon([[x-21,y],[x+120,y-94],[x+265,y]],night?'#282f42':'#987258');
    }
    ctx.restore();
    ctx.save();
    ctx.translate(540+drift,detail?1050:close?1040:1110);
    ctx.scale(zoom,zoom);
    ctx.translate(-cameraX,detail?-obj.y:close?-1165:-1245);
    const ground=ctx.createLinearGradient(0,1190,0,1770);
    ground.addColorStop(0,night?'#52606a':indoors?'#b2a486':'#929b70');
    ground.addColorStop(1,night?'#263947':indoors?'#e0c9a5':'#b2b58c');
    ctx.fillStyle=ground;ctx.fillRect(-1650,1190,4300,1200);
    for(let i=-5;i<9;i++)path([[540+(i-2)*80,1190],[540+(i-2)*245,1820]],
      night?'#3d4b57':'rgba(80,68,53,.23)',2);
    let gripPoint=null;
    for(const actor of scene.actors){
      const index=scene.characters.findIndex(person=>person.id===actor.id);
      const bible=scene.characters[index];
      const distance=actor.to_x-actor.from_x;
      const moving=actor.motion==='walk'&&distance!==0;
      const gait=moving?Math.sin(Math.abs(actor.x-actor.from_x)*Math.PI/38)
        *Math.min(1,scene.progress*8,(1-scene.progress)*8)*Math.sign(distance):0;
      const touch=['give','pick_up','put_down','work'].includes(actor.motion)&&obj.kind!=='none';
      // A watching receiver can meet the prop only when it comes within reach.
      const reach=Math.max(0,Math.min(1,(140-Math.abs(obj.x-actor.x))/42));
      const receiving=scene.actors.some(other=>other.motion==='give')&&reach>0;
      const grip=data.localCinematic&&obj.owner===actor.id;
      const gripWidth={book:37,box:42,phone:23,coin:30,cup:21,broom:12,sign:42,lamp:10,cards:27}[obj.kind]||18;
      if(grip)gripPoint=[obj.x+Math.sign(actor.x-obj.x)*gripWidth,obj.y+11];
      const hand=data.localCinematic?(grip?[gripPoint[0]-actor.x,gripPoint[1]-1230]:null)
        :(touch||receiving?[obj.x-actor.x,obj.y-1230]:null);
      const gesture=grip?1:hand?(touch?Math.max(direction.gesture*.5,reach):reach):direction.gesture;
      const expression=actor===lead?direction.expression:bible.expression;
      const performance=data.localCinematic?actor.body_pose:undefined;
      const objectGaze=Math.sign((obj.kind==='none'?groupX:obj.x)-actor.x);
      const partnerGaze=Math.sign((scene.actors.find(other=>other.id!==actor.id)?.x??groupX)-actor.x);
      const attention=performance?.attention??0;
      const look={...lookFrom({},bible,index),pose:actor.motion,gait,hand,gesture,performance,
        gaze:(objectGaze+(partnerGaze-objectGaze)*attention)*2.2,
        expression:expression==='focused'?'curious':expression};
      person(actor.x,1230,t,expression==='worried'?'worried':'calm',bible.shirt,1,look);
    }
    if(data.localCinematic&&obj.table_y){
      rect(436,obj.table_y,164,13,5,night?'#8a735c':'#926e53');
      rect(446,obj.table_y+11,12,81,4,'#64523f');
      rect(580,obj.table_y+11,12,81,4,'#64523f');
    }
    const lampInitiallyOn=!/mati/i.test(String(scene.initial_state||''))||/menyala/i.test(String(scene.initial_state||''));
    const lampEndsOn=!/mati/i.test(String(scene.end_state||''))||/menyala/i.test(String(scene.end_state||''));
    const lampOn=obj.kind!=='lamp'||lampEndsOn||(lampInitiallyOn&&scene.progress<.45);
    if(obj.kind!=='none')object(obj.x,obj.y,obj.kind,pal.accent,lampOn);
    if(gripPoint)ellipse(gripPoint[0],gripPoint[1],10,10,SKIN);
    ctx.restore();
    ctx.save();ctx.translate(parallaxX*1.25+drift*1.4,0);
    const edge=night?'#162537':indoors?'#6f5949':'#496553';
    ctx.globalAlpha=.55;
    if(indoors){
      rect(-185,660,174,1260,12,edge);
      rect(1130,660,178,1260,12,edge);
      rect(-18,660,12,1260,2,'#d5bb94');
      rect(1118,660,12,1260,2,'#d5bb94');
    }else{
      path([[-23,1920],[-50,1480],[24,1050]],edge,36);
      path([[1123,1920],[1090,1470],[1060,1140]],edge,38);
    }
    ctx.restore();
    const light=ctx.createRadialGradient(600,650,200,540,960,1100);
    light.addColorStop(0,'rgba(255,240,204,.06)');
    light.addColorStop(1,night?'rgba(9,18,38,.38)':'rgba(39,29,31,.23)');
    ctx.fillStyle=light;ctx.fillRect(0,0,1080,1920);
    const cue=data.captionCues.find(c=>c.start<=t&&t<c.end);
    if(cue){
      rect(75,1515,930,186,28,'rgba(20,31,40,.88)');
      ctx.font=font(data.captionFontSize||46,true);ctx.textAlign='center';ctx.textBaseline='top';
      ctx.fillStyle='#FFF6E2';
      cue.text.split('\n').slice(0,2).forEach((line,i)=>ctx.fillText(line,540,1545+i*68,850));
    }
  }
  function animatedScene(model,t,pal,data){
    // Every topic is a moving cartoon scene with visible characters. The old
    // label-card/step-board layout is gone; the cast, camera and props carry
    // the story instead of decorative panels.
    if(model.production_scene)return productionScene(model,t,pal,data);
    if(model.scene==='pocong_ronda')return cinematicScene(model,t,pal,data);
    const shot=model.shot||{};
    sceneBackdrop(pal,t,model.phase,{...(model.visual_scene||{}),...shot});
    const cast=castOf(model.scene), looks=model.characters||[];
    const a=cast[0], b=cast[1]||cast[0], c=cast[2]||cast[0];
    const stage=model.stage_starts||[0,4,8];
    const reveal=Math.min(1,Math.max(.25,(t-stage[0])*.55+.45));
    const reveal2=Math.min(1,Math.max(0,(t-stage[1])*.6));
    ctx.save();
    const cameraZoom={wide:.96,medium:1.05,close:1.2,low:1.01}[shot.camera]||1.02;
    const zoom=cameraZoom+model.phase*.015+Math.sin(t*.7)*.006;
    ctx.translate(540+Math.sin(t*.4)*9,980);ctx.scale(zoom,zoom);ctx.translate(-540,-980);

    if(model.style==='tiga_langkah'||model.scene==='problem_solution'||model.scene==='three_steps'){
      [280,540,800].forEach((x,i)=>{
        const on=Math.min(1,Math.max(.25,(t-stage[Math.min(i,2)])*.7+.35));
        const who=[a,b,c][i];
        ctx.save();ctx.globalAlpha=on;ctx.translate((1-on)*70*(i%2?-1:1),0);
        const look=lookFrom(who,looks[i],i);
        person(x,1240,t,i===model.phase?'hold':i<model.phase?'calm':'curious',who.s,1.02,
          {...look,pose:i===model.phase?'point':undefined});
        ctx.restore();
      });
    }else{
      ctx.save();ctx.globalAlpha=reveal;ctx.translate((1-reveal)*90,0);
      person(390,1240,t,model.phase===0?'curious':model.phase===3?'calm':'hold',a.s,1.35,
        {...lookFrom(a,looks[0],0),pose:model.phase===2?'point':model.phase===3?'wave':undefined});
      ctx.restore();
      ctx.save();ctx.globalAlpha=reveal2;ctx.translate((1-reveal2)*-90,0);
      person(770,1240,t,model.phase<2?'hold':'help',b.s,1.25,
        {...lookFrom(b,looks[1],1.7),pose:model.phase===3?'wave':model.phase===2?'think':undefined});
      ctx.restore();
    }
    const prop=shot.prop||'none';
    if(prop!=='none')object(575,1335,prop,pal.accent);
    if(model.phase>=2){bubble(575,730,'check',pal.accent);motionMarks(575,1150,t,pal.accent);}
    else bubble(575,760,'?','#d08a65');
    ctx.restore();

    rect(70,1600,940,220,26,'rgba(18,28,34,.74)');
    const cue=data.captionCues.find(c=>c.start<=t&&t<c.end);
    if(cue){
      ctx.font=font(data.captionFontSize||46,true);ctx.textAlign='center';ctx.textBaseline='top';
      ctx.fillStyle='#FFF6E2';
      cue.text.split('\n').slice(0,2).forEach((v,i)=>ctx.fillText(v,540,1640+i*72));
    }
  }
  return (t,index)=>{
    const model=data.frames[index];
    const pal=PALETTE[model.style]||PALETTE.dulu_sekarang;
    ctx.globalAlpha=1;
    // A topic Reel is always a cartoon scene. Unknown/legacy card layouts are
    // normalised to a safe everyday scene instead of falling back to text cards.
    if(!model.scene||model.scene==='cards'||model.scene==='steps')model.scene='everyday';
    if(model.visual_scene&&model.visual_scene.simulation&&!model.production_scene?.direction_frame){
      simulationScene(model,t,pal,data);
      ctx.font=font(30,true);ctx.textAlign='left';ctx.textBaseline='top';
      let label=`SIMULASI · ${String(data.title||'').split(':').pop().trim()}`;
      if(label.length>64){label=label.slice(0,63);const cut=label.lastIndexOf(' ');if(cut>20)label=label.slice(0,cut)+'…';}
      ctx.fillStyle='#2A4A52';ctx.fillText(label,80,95);
      return;
    }
    if(model.production_scene){
      productionScene(model,t,pal,data);
      comicText('RYUUNDY  /  CERITA',80,90,920,44,'#FFFFFF','#173B45',1);
      comicText(data.title,80,152,920,40,'#FFF6E2','#173B45',2);
      const {setting,time_of_day,initial_state,end_state,object:sceneObject,progress}=model.production_scene;
      const place={home:'Teras rumah',school:'Ruang sekolah',canteen:'Kantin',office:'Kantor',street:'Lingkungan jalan'}[setting];
      const when={day:'Siang',dusk:'Sore',night:'Malam',dawn:'Pagi'}[time_of_day];
      let condition='';
      if(sceneObject&&sceneObject.kind==='lamp'){
        const initiallyOn=!/mati/i.test(String(initial_state||''))||/menyala/i.test(String(initial_state||''));
        const endsOn=!/mati/i.test(String(end_state||''))||/menyala/i.test(String(end_state||''));
        const lampOn=endsOn||(initiallyOn&&(typeof progress!=='number'||progress<.45));
        condition=' · '+(lampOn?'Lampu menyala':'Lampu mati');
      }
      if(place&&when){
        rect(80,254,620,49,14,'rgba(23,59,69,.83)');
        text(place+' · '+when+condition,96,264,590,24,'#FFF6E2',true,1);
      }
      return;
    }
    if(model.scene==='pocong_ronda'){
      cinematicScene(model,t,pal,data);
      comicText('CERITA HOROR LUCU',80,90,920,58,'#F4E04D','#141021',1);
      comicText(data.title,80,172,920,44,'#FFF6E2','#141021',2);
      return;
    }
    animatedScene(model,t,pal,data);
    comicText('RYUUNDY  /  CERITA',80,90,920,44,'#FFFFFF','#173B45',1);
    comicText(data.title,80,152,920,40,'#FFF6E2','#173B45',2);
  };
}
