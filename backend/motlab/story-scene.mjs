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
  function object(x,y,kind,color){
    if(kind==='book'){rect(x-40,y-30,80,60,8,color);path([[x,y-30],[x,y+30]],'#fff',4);}
    else if(kind==='box'){rect(x-45,y-35,90,70,8,color);rect(x-45,y-35,90,16,5,'#fff');}
    else if(kind==='phone'){rect(x-25,y-48,50,96,10,color);rect(x-18,y-36,36,66,6,'#eaf5f0');}
    else if(kind==='coin'){ellipse(x,y,34,34,'#efc65a',color,3);text('Rp',x-18,y-12,40,24,'#7a5b22',true,1);}
    else if(kind==='pan'){ellipse(x,y,56,28,'#4b5550');path([[x+52,y],[x+92,y]],'#4b5550',10);}
    else if(kind==='broom'){path([[x-38,y-62],[x+36,y+48]],'#a97c50',10);rect(x+22,y+30,54,16,4,'#d9c48a');}
    else if(kind==='cards'){for(let i=0;i<3;i++)rect(x-30+i*18,y-22+i*6,34,46,5,i%2?'#f6f0de':color,'#c9bda4',2);}
    else if(kind==='cup'){rect(x-24,y-20,42,48,8,'#F7F3E8');path([[x+16,y-8],[x+34,y+8]],'#F7F3E8',6);ellipse(x-3,y-20,21,7,'#C98B63');}
    else if(kind==='glass'){rect(x-22,y-34,44,68,10,'rgba(230,245,251,.85)',color,3);path([[x-22,y+6],[x+22,y+6]],color,3);}
    else if(kind==='lamp'){path([[x,y+50],[x,y-30]],'#5B6B72',8);ellipse(x,y-38,34,26,'rgba(255,235,170,.85)',color,3);}
    else if(kind==='sign'){rect(x-46,y-24,92,48,8,'#F7F3E8',color,3);text('!',x-7,y-18,36,32,color,true,1);}
    else ellipse(x,y,40,40,color);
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
      directedScene(scene,t,pal,data);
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
    if(obj.kind!=='none')object(obj.x,obj.y,obj.kind,pal.accent);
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
    if(obj.kind!=='none')object(obj.x,obj.y,obj.kind,pal.accent);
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
      if(data.localCinematic){
        const {setting,time_of_day}=model.production_scene;
        const place={home:'Teras rumah',school:'Ruang sekolah',canteen:'Kantin',office:'Kantor',street:'Lingkungan jalan'}[setting];
        const when={day:'Siang',dusk:'Sore',night:'Malam',dawn:'Pagi'}[time_of_day];
        if(place&&when){
          rect(80,254,340,49,14,'rgba(23,59,69,.83)');
          text(place+' · '+when,96,264,313,27,'#FFF6E2',true,1);
        }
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
