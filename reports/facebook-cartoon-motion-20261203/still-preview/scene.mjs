// Original connected 2D actors. One scene camera; no detached portrait layer.
export const ease = v => {const p=Math.max(0,Math.min(1,v));return p*p*(3-2*p);};
const lerp=(a,b,p)=>a+(b-a)*p;
export function poseFor(actor, acting, t, duration, x) {
  const p=Math.max(0,Math.min(1,t/duration)), g=ease((p-.12)/.45);
  const walk=acting.action==='walk', distance=walk?180*ease(p):0;
  const rootX=x+(walk?distance-90:0);
  const phase=(distance/90)%1;
  const foot=(offset,side)=>{
    const q=(phase+offset)%1;
    return walk?[side*19+(q<.5?22.5-q*90:lerp(-22.5,22.5,(q-.5)*2)),
                 q<.5?0:-20*Math.sin((q-.5)*Math.PI*2)]:[side*21,0];
  };
  const leftFoot=foot(0,-1),rightFoot=foot(.5,1);
  const hip=acting.seated?-176:-155;
  let right=[54,acting.seated?-213:-155],left=[-54,acting.seated?-213:-155];
  let gaze=0, tilt=0;
  if(acting.action==='raise_hand')right=[lerp(54,66,g),lerp(right[1],-328,g)];
  if(acting.action==='point')right=[lerp(54,111,g),lerp(right[1],-239,g)];
  if(acting.action==='wave')right=[lerp(54,72+12*Math.sin(t*7),g),lerp(right[1],-310,g)];
  if(acting.action==='talk')right=[54+32*g,right[1]-35*g+Math.sin(t*4)*9*g];
  if(acting.action==='reach'||acting.action==='give')right=[lerp(54,114,g),lerp(right[1],-203,g)];
  if(acting.action==='hold'&&acting.prop!=='none')right=[48,-207];
  if(walk){right=[54+Math.sin(phase*Math.PI*2)*25,-155];left=[-54-Math.sin(phase*Math.PI*2)*25,-155];}
  if(acting.action==='nod'||acting.action==='listen')tilt=Math.sin(p*Math.PI*2)*.055;
  if(acting.action==='react'){tilt=-.07*g;right=[lerp(54,70,g),lerp(right[1],-246,g)];}
  if(acting.action==='talk'||acting.action==='point'||acting.action==='give')gaze=2.3*g;
  const blinkPhase=(t+actor.seed*.73)%4.7;
  const blink=blinkPhase<.13?Math.max(.08,Math.abs(blinkPhase-.065)/.065):1;
  return {rootX,hip,leftFoot,rightFoot,right,left,gaze,tilt,blink,
    mouth:acting.action==='talk'?.45+.55*Math.abs(Math.sin(t*8)):0,
    breath:Math.sin(t*2.1+actor.seed)*1.3,progress:p};
}
export function elbow(shoulder,wrist,side) {
  let dx=wrist[0]-shoulder[0],dy=wrist[1]-shoulder[1],d=Math.hypot(dx,dy);
  if(d>110){dx*=110/d;dy*=110/d;d=110;}
  const middle=[shoulder[0]+dx/2,shoulder[1]+dy/2];
  const bend=Math.sqrt(Math.max(0,57*57-d*d/4));
  return {joint:[middle[0]-side*dy/Math.max(1,d)*bend,
                 middle[1]+side*dx/Math.max(1,d)*bend],
          wrist:[shoulder[0]+dx,shoulder[1]+dy]};
}

export function makeRenderer(ctx,data,image) {
  const INK='#473d36', W=1080,H=1920;
  function ellipse(x,y,rx,ry,fill,stroke=INK,line=2){
    ctx.beginPath();ctx.ellipse(x,y,rx,ry,0,0,Math.PI*2);ctx.fillStyle=fill;ctx.fill();
    if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=line;ctx.stroke();}
  }
  function round(x,y,w,h,r,fill,stroke=INK,line=2){
    ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fillStyle=fill;ctx.fill();
    if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=line;ctx.stroke();}
  }
  function line(points,color,width=3){
    ctx.beginPath();points.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));
    ctx.strokeStyle=color;ctx.lineWidth=width;ctx.lineCap='round';ctx.lineJoin='round';ctx.stroke();
  }
  function shape(points,fill,stroke=INK,width=2){
    ctx.beginPath();points.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.closePath();
    ctx.fillStyle=fill;ctx.fill();if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke();}
  }
  const visible=data.shot.acting;
  const cast=visible.map(a=>data.cast.find(c=>c.id===a.id));
  const positions=cast.map((a,i)=>visible.length===1?540:
    visible.length===2?330+i*420:visible.length===3?245+i*295:165+i*250);
  const scales=cast.map(a=>a.adult?2.05:1.9);
  function prop(kind,x,y,scale=1){
    ctx.save();ctx.translate(x,y);ctx.scale(scale,scale);
    if(kind==='phone'){
      round(-14,-23,28,47,5,'#33434f');round(-10,-18,20,32,2,'#9eb4bc',null);ellipse(0,18,2,2,'#d4d3c7',null);
    }else if(kind==='book'||kind==='letter'){
      round(-23,-16,46,32,3,kind==='book'?'#a8604d':'#e7dcc3');line([[0,-15],[0,16]],'#6f5142',2);
      if(kind==='letter'){line([[-22,-14],[0,1],[22,-14]],'#99896f',1.5);}
    }else if(kind==='cup'){
      round(-13,-16,26,31,4,'#ded2b9');ellipse(0,-15,12,3,'#5d4b3b');ctx.beginPath();ctx.arc(15,-1,9,-1.5,1.5);ctx.strokeStyle=INK;ctx.lineWidth=3;ctx.stroke();
    }else if(kind==='flashlight'){
      round(-6,-24,12,45,3,'#4f686b');round(-9,-27,18,11,3,'#b3b5a1');
    }else if(kind==='key'){
      ellipse(-9,-6,8,8,'#c49a43');line([[-3,0],[16,19],[19,16],[14,12]],'#b98b39',5);
    }else if(kind==='bag'){
      round(-24,-12,48,48,8,'#977b57');ctx.beginPath();ctx.arc(0,-12,13,Math.PI,0);ctx.strokeStyle=INK;ctx.lineWidth=4;ctx.stroke();
    }
    ctx.restore();
  }
  function chair(x,s){
    ctx.save();ctx.translate(x,1470);ctx.scale(s,s);
    round(-48,-226,96,115,8,'#987954');line([[-40,-115],[-43,0]],'#665440',9);line([[40,-115],[43,0]],'#665440',9);
    round(-48,-119,96,12,3,'#ae8b60');ctx.restore();
  }
  function desk(x,s){
    ctx.save();ctx.translate(x,1470);ctx.scale(s,s);
    line([[-66,-202],[-72,1]],'#655740',9);line([[66,-202],[72,1]],'#655740',9);
    round(-83,-209,166,15,4,'#b99161');round(-65,-193,130,22,3,'#99754d');
    shape([[-30,-218],[14,-220],[35,-213],[-21,-211]],'#e8dec7',null);
    line([[-22,-215],[21,-216]],'#b7ab91',1);ctx.restore();
  }
  function actor(index,t){
    const a=cast[index],act=visible[index],s=scales[index];
    const pose=poseFor(a,act,t,data.durationSeconds,positions[index]);
    ctx.save();ctx.translate(pose.rootX,1470);ctx.scale(s,s);
    const shadow=ctx.createRadialGradient(0,2,3,0,2,67);
    shadow.addColorStop(0,'rgba(40,29,20,.33)');shadow.addColorStop(1,'rgba(40,29,20,0)');
    ellipse(0,4,72,12,shadow,null);
    const hipY=pose.hip;
    const legs=act.seated?[
      [[-18,hipY],[-35,-89],[-23,-6]],[[18,hipY],[35,-89],[29,-6]]
    ]:[
      [[-17,hipY],[-23+pose.leftFoot[0]*.18,-78],pose.leftFoot],
      [[17,hipY],[23+pose.rightFoot[0]*.18,-78],pose.rightFoot]
    ];
    for(const points of legs){
      line(points,INK,29);line(points,'#53616a',24);
      const foot=points[2];round(foot[0]-15,foot[1]-10,36,13,5,'#353d3d');
      line([[foot[0]-3,foot[1]-7],[foot[0]+4,foot[1]-7]],'#b7b4a4',1.4);
    }
    const y=pose.breath;
    ctx.translate(0,y);
    // A continuous neck is rendered behind the one body and one head.
    round(-13,-275,26,39,8,a.skin);
    const cloth=ctx.createLinearGradient(-40,-240,45,-143);
    cloth.addColorStop(0,a.shirt);cloth.addColorStop(1,'#424c50');
    shape([[-35,-249],[-49,-231],[-41,-146],[40,-146],[49,-231],[35,-249],
           [13,-254],[0,-240],[-13,-254]],cloth);
    if(a.stripes){for(let k=0;k<5;k++)line([[-39,-224+k*15],[40,-224+k*15]],'rgba(234,225,198,.45)',3);}
    shape([[-13,-254],[0,-241],[-15,-229],[-27,-245]],'#d5ddd5');
    shape([[13,-254],[0,-241],[15,-229],[27,-245]],'#c4d0ce');
    line([[0,-239],[0,-149]],'rgba(25,34,39,.28)',1.4);
    for(const py of [-220,-198,-175])ellipse(4,py,1.5,1.5,'#e5ded0',null);
    function arm(side,wrist){
      const shoulder=[side*39,-234],ik=elbow(shoulder,wrist,side);
      line([shoulder,ik.joint,ik.wrist],INK,22);
      line([shoulder,ik.joint],a.shirt,18);line([ik.joint,ik.wrist],a.skin,15);
      ellipse(...ik.joint,8,8,a.skin,null);
      ellipse(...ik.wrist,8,9,a.skin);
      for(let j=-1;j<2;j++)line([[ik.wrist[0]+j*3,ik.wrist[1]+2],
        [ik.wrist[0]+j*3.7,ik.wrist[1]+7]],'#997357',1);
      return ik.wrist;
    }
    arm(-1,pose.left);const wrist=arm(1,pose.right);
    // The head rotates about its neck attachment, never about a free portrait.
    ctx.save();ctx.translate(0,-255);ctx.rotate(pose.tilt);ctx.translate(0,255);
    ellipse(-37,-294,7,12,a.skin);ellipse(37,-294,7,12,a.skin);
    ellipse(-38,-294,3,7,'#b17d62',null);ellipse(38,-294,3,7,'#b17d62',null);
    const skin=ctx.createRadialGradient(-14,-309,4,4,-287,49);
    skin.addColorStop(0,'#e5bd94');skin.addColorStop(.55,a.skin);skin.addColorStop(1,'#a87455');
    ellipse(0,-295,36,44,skin);
    if(a.hairstyle==='curly'){
      for(let k=0;k<10;k++)ellipse(-29+k*6.5,-327-Math.sin(k/9*Math.PI)*11,10,10,a.hair);
    }else{
      ctx.beginPath();ctx.moveTo(-34,-292);ctx.bezierCurveTo(-45,-332,-23,-345,7,-341);
      ctx.bezierCurveTo(37,-342,45,-325,33,-298);ctx.lineTo(26,-321);
      ctx.bezierCurveTo(4,-309,-6,-331,-28,-310);ctx.closePath();ctx.fillStyle=a.hair;ctx.fill();ctx.strokeStyle=INK;ctx.lineWidth=2;ctx.stroke();
      line([[-23,-326],[-5,-333],[17,-331]],'#51413a',2);
    }
    if(a.hairstyle==='long'){round(-42,-313,12,70,6,a.hair);round(30,-313,12,70,6,a.hair);}
    const surprised=act.expression==='surprised',sad=act.expression==='sad'||act.expression==='worried';
    const eyeY=-299;
    for(const side of [-1,1]){
      ellipse(side*13,eyeY,6.2,(surprised?6:4.7)*pose.blink,'#f0e9da',INK,1);
      ellipse(side*13+pose.gaze,eyeY,2.8,Math.max(.5,3.2*pose.blink),'#392f28',null);
      if(pose.blink>.5)ellipse(side*13+pose.gaze-1,eyeY-1,1,1,'#fff7df',null);
      line([[side*13-7,-311+(sad?side*2:0)],[side*13+6,-312-(sad?side*2:0)]],a.hair,2.3);
    }
    ctx.beginPath();ctx.moveTo(0,-297);ctx.quadraticCurveTo(-3,-286,2,-286);ctx.strokeStyle='#a7785a';ctx.lineWidth=1.5;ctx.stroke();
    ellipse(-24,-281,7,3,'rgba(183,104,86,.22)',null);ellipse(24,-281,7,3,'rgba(183,104,86,.22)',null);
    if(pose.mouth||surprised){
      ellipse(0,-271,7,pose.mouth?2+5*pose.mouth:6,'#704437',INK,1);
      if(pose.mouth>.6)line([[-4,-274],[4,-274]],'#e9dccc',2);
    }else{
      ctx.beginPath();ctx.moveTo(-7,-273);ctx.quadraticCurveTo(0,sad?-277:-269,7,-273);
      ctx.strokeStyle='#714c3b';ctx.lineWidth=1.8;ctx.stroke();
    }
    if(a.glasses){ellipse(-13,-299,11,9,'rgba(225,231,214,.12)',INK,1.5);
      ellipse(13,-299,11,9,'rgba(225,231,214,.12)',INK,1.5);line([[-2,-299],[2,-299]],INK,1.5);}
    ctx.restore();
    if(act.prop!=='none'&&!(act.action==='give'&&pose.progress>.70))prop(act.prop,...wrist);
    ctx.restore();
    if(act.seated)desk(pose.rootX,s);
    return pose;
  }
  return function render(t){
    ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,data.width,data.height);
    // One camera covers the whole set. Actors retain their physical proportion.
    const bgScale=Math.max(data.width/image.width,data.height/image.height);
    ctx.drawImage(image,(data.width-image.width*bgScale)/2,(data.height-image.height*bgScale)/2,image.width*bgScale,image.height*bgScale);
    const scale=Math.min(data.width/W,data.height/H);
    ctx.save();ctx.translate((data.width-W*scale)/2,(data.height-H*scale)/2);ctx.scale(scale,scale);
    const shot=data.shot, close=shot.framing==='close'||shot.framing==='insert';
    const z=close?1.45:shot.framing==='medium'?1.1:1;
    // Head/shoulders remain in the same scene; the camera never pastes a bust.
    const focusX=close?positions[0]:540,focusY=close?1080:1200;
    const drift=shot.camera==='pan_left'?-12*t/data.durationSeconds:
      shot.camera==='pan_right'?12*t/data.durationSeconds:0;
    ctx.translate(540+drift,focusY);ctx.scale(z,z);ctx.translate(-focusX,-focusY);
    ctx.drawImage(image,0,0,W,H);
    visible.forEach((a,i)=>{if(a.seated)chair(positions[i],scales[i]);});
    const poses=visible.map((a,i)=>actor(i,t));
    const giver=visible.findIndex(a=>a.action==='give');
    if(giver>=0&&poses[giver].progress>.70){
      const recipient=giver===0?1:0, s=scales[recipient], p=poses[recipient];
      prop(visible[giver].prop,p.rootX+p.right[0]*s,1470+p.right[1]*s,s);
    }
    ctx.restore();ctx.restore();
    if(data.night){ctx.fillStyle='rgba(11,22,44,.22)';ctx.fillRect(0,0,data.width,data.height);}
    return poses;
  };
}

if(typeof window!=='undefined'){
  const canvas=document.getElementById('c'),ctx=canvas.getContext('2d');
  let draw;
  window.ready=(async()=>{
    const response=await fetch('./film.json');if(!response.ok)throw Error('Cartoon timeline unavailable');
    const data=await response.json();
    const background=new Image();
    await new Promise((resolve,reject)=>{background.onload=resolve;background.onerror=()=>reject(Error('Cartoon set unavailable'));background.src=data.background;});
    draw=makeRenderer(ctx,data,background);
  })();
  window.renderAt=async(t)=>{await window.ready;return draw(t);};
  await window.renderAt(Number(new URLSearchParams(location.search).get('t'))||0);
}
