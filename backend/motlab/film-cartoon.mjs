import {GROUND, color, oval, path} from './film-illustration.mjs';

// The local Studio cast shares one rig. These shapes wrap its joints directly,
// so there are no cut-out elbows, cuffs or shoes to warp when the pose changes.
const OUTLINE = '#302633';
const CAST = {
  raka: {
    shirt: '#bf654d', seam: '#874639', light: '#dd9271',
    pants: '#37455c', farPants: '#303747', skin: '#cb885f', shade: '#a56750',
    shoes: '#c99666',
  },
  nara: {
    shirt: '#477d71', seam: '#315950', light: '#76a08a',
    pants: '#574650', farPants: '#473845', skin: '#dc9d76', shade: '#b87861',
    shoes: '#c38a82',
    scarf: '#713d62', scarfLight: '#925675', scarfShade: '#532f51',
  },
};

function palette(actor) {
  return actor.portrait < 3 ? CAST.nara : CAST.raka;
}

function stroke(ctx, shape, width, fill) {
  ctx.lineWidth = width;
  ctx.strokeStyle = fill;
  ctx.stroke(shape);
}

function leg(ctx, limb, facing, paint, far) {
  const [[hx,hy], [kx,ky], [ax,ay]] = [limb.root, limb.joint, limb.end];
  const fabric = far ? paint.farPants : paint.pants;
  path(ctx, `M${hx-23} ${hy-8} Q${kx-17} ${ky-24} ${kx-18} ${ky}
    L${ax-13} ${ay-2} Q${ax} ${ay+2} ${ax+13} ${ay-2}
    L${kx+18} ${ky} Q${kx+20} ${ky-20} ${hx+23} ${hy-8}Z`, fabric, OUTLINE, 3);
  path(ctx, `M${hx-16} ${hy+13} Q${kx-12} ${ky-15} ${kx-11} ${ky-2}
    L${ax-8} ${ay-8}`, null, far ? '#ffffff0b' : '#ffffff20', 2);
  color(ctx, ()=>{
    ctx.translate(ax,ay);
    ctx.scale(facing,1);
    ctx.rotate(limb.pitch ?? 0);
    path(ctx, `M-16 -7 Q-5 -4 7 -7 L15 -2 Q28 -2 30 5 Q31 11 25 12
      H-15 Q-21 11 -20 6Z`, paint.shoes, OUTLINE, 2.6);
    path(ctx, 'M-19 6 Q5 10 29 6 L28 10 Q27 11 23 11 H-15 Q-19 10 -19 6Z', '#f2dfc0');
    path(ctx, 'M8 0 l5 3 M14 0 l5 3', null, '#f6dec4', 1.7);
  });
}

function palm(ctx, x, y, elbow, side, paint, spread, point=0, clasp=0) {
  color(ctx, ()=>{
    ctx.translate(x,y);
    ctx.rotate(Math.atan2(x-elbow[0],elbow[1]-y));
    ctx.scale(side,1);
    // A rounded palm plus a thumb, kept as one silhouette.
    const indexTip = -17 - 5*spread - 16*point + 5*clasp;
    path(ctx, `M-9 6 Q-12 0 -10 -7 L-9 ${-14-spread*3+4*point} Q-7 ${-19-spread*4+7*point} -4 -15
      L-4 ${indexTip+2} Q-1 ${indexTip-4} 2 ${indexTip} L2 -15
      Q5 ${-19-spread*6+6*point} 8 ${-13-spread*4+5*point} L10 -7 Q14 -10 16 -6
      Q16 -3 11 1 L8 7Z`, paint.skin, OUTLINE, 2.6);
    path(ctx, 'M6 -5 Q5 -1 8 1', null, paint.shade, 1.6);
  });
}

function arm(ctx, limb, paint, far) {
  const [[sx,sy], [ex,ey], [wx,wy]] = [limb.root, limb.joint, limb.end];
  // Seat the sleeve inside the shirt silhouette at the shoulder.
  const socketX = sx-limb.side*11, socketY = sy+6;
  // Anchor the curve at the elbow and smooth just the corner.
  const sleeve = new Path2D(`M${socketX} ${socketY} L${(sx+ex)/2} ${(sy+ey)/2}
    Q${ex} ${ey} ${(ex*3+wx)/4} ${(ey*3+wy)/4} L${wx} ${wy}`);
  const fabric = far ? paint.seam : paint.shirt;
  if (paint.scarf) {
    stroke(ctx, sleeve, 25, OUTLINE);
    stroke(ctx, sleeve, 20, fabric);
  } else {
    stroke(ctx, sleeve, 23, OUTLINE);
    stroke(ctx, sleeve, 18, far ? paint.shade : paint.skin);
    const cuff = new Path2D(`M${socketX} ${socketY} L${sx+(ex-sx)*.56} ${sy+(ey-sy)*.56}`);
    stroke(ctx, cuff, 33, OUTLINE);
    stroke(ctx, cuff, 28, fabric);
  }
  const spread = Math.max(0,Math.min(1,(sy-wy)/23));
  palm(ctx, wx, wy, limb.joint, limb.side, paint, spread, limb.point ?? 0, limb.handshake ?? 0);
}

function torso(ctx, pose, paint) {
  const width = 1-.53*pose.torso_turn;
  const lean = pose.torso_lean/width;
  const hem = pose.hem*.28;
  const waist = Math.round(pose.weight);
  const top = waist+lean;
  const hip = waist+hem;
  color(ctx, ()=>{
    ctx.translate(waist, GROUND+pose.offset);
    ctx.scale(width,1);
    ctx.translate(-waist,0);
    path(ctx, `M${waist-49} -187 H${waist+49} L${waist+48} -158
      Q${waist} -160 ${waist-48} -158Z`, paint.pants);
    path(ctx, `M${top-55} -298 Q${top-34} -311 ${top-15} -311 H${top+15}
      Q${top+36} -311 ${top+55} -298 Q${top+52} -282 ${top+43} -263
      Q${hip+37} -233 ${hip+50} -176 Q${hip} -161 ${hip-50} -176
      Q${hip-36} -233 ${top-43} -263 Q${top-52} -283 ${top-55} -298Z`,
    paint.shirt, OUTLINE, 3);
    path(ctx, `M${top-45} -283 Q${top-42} -263 ${hip-26} -247 Q${hip-25} -217 ${hip-36} -195
      L${hip-47} -186 Q${hip-37} -228 ${top-43} -263Z`, paint.seam);
    path(ctx, `M${hip-36} -183 Q${hip-5} -173 ${hip+35} -183`, null, paint.seam, 2.2);
    if (paint.scarf) {
      path(ctx, `M${top-23} -310 Q${top} -300 ${top+21} -314 Q${top+39} -296 ${top+41} -279
        Q${top+15} -265 ${top-4} -244 Q${top-18} -268 ${top-37} -280Z`,
      paint.scarf, paint.scarfShade, 2.5);
      path(ctx, `M${top-29} -282 Q${top-8} -280 ${top+23} -296`, null, paint.scarfLight, 2.3);
    } else {
      path(ctx, `M${top-15} -326 L${top-15} -304 Q${top} -290 ${top+15} -305
        L${top+15} -326Z`, paint.skin, OUTLINE, 2.6);
      path(ctx, `M${top-15} -311 L${top} -298 L${top-12} -286 L${top-25} -306Z
        M${top+15} -311 L${top} -298 L${top+12} -286 L${top+25} -306Z`,
      paint.light, paint.seam, 1.8);
      path(ctx, `M${top} -296 Q${hip-2} -237 ${hip} -171`, null, paint.seam, 2.2);
      for (const y of [-277,-250,-224,-198]) oval(ctx, hip+3,y,2,2,'#f4c6a1');
    }
  });
}

function expression(ctx, pose, paint) {
  const focus = pose.attention;
  const eyeY = 2;
  const smile = pose.stress < 0 ? 7 : 3;
  for (const x of [-15,16]) {
    path(ctx, `M${x-10} ${-14+pose.stress*4} Q${x} -20 ${x+9} -14`, null, OUTLINE, 3);
    const lid = Math.max(.25, 6.1*pose.blink);
    if (lid < .6) {
      path(ctx, `M${x-8} ${eyeY} q8 5 16 0`, null, OUTLINE, 2.6);
    } else {
      color(ctx, ()=>{
        ctx.beginPath();
        ctx.ellipse(x,eyeY,8.4,lid,0,0,Math.PI*2);
        ctx.clip();
        oval(ctx, x,eyeY,8.4,lid,'#ffe9d2');
        oval(ctx, x+focus*2.9,eyeY,3.5,5.2,OUTLINE);
        oval(ctx, x+focus*2.9+.9,eyeY-2,1.15,1.2,'#fff1dc');
      });
    }
  }
  path(ctx, 'M4 4 Q11 11 10 15 Q8 18 3 16', null, paint.shade, 2.3);
  if (pose.speaking && pose.mouth[0] > .06) {
    const [open, round, spread] = pose.mouth;
    const half = 8+spread*4-round*4;
    const depth = 1+open*15;
    path(ctx, `M${3-half} 25 Q3 ${25-open*8} ${3+half} 23
      Q3 ${25+depth*1.5} ${3-half} 25Z`, '#552f39');
    const teeth = Math.max(0,Math.min(1,(open-.25)*5))*(1-round);
    if (teeth) {
      color(ctx, ()=>{
        ctx.globalAlpha=teeth;
        path(ctx, `M${4-half} 25 Q3 ${25-open*7} ${2+half} 23
          Q3 28 ${4-half} 25Z`, '#fff1dc');
      });
    }
  } else {
    path(ctx, `M-6 25 Q3 ${25+smile} 15 22`, null, '#704344', 2.5);
  }
}

function head(ctx, pose, paint) {
  color(ctx, ()=>{
    const facing = pose.facing;
    const turn = pose.head_turn;
    ctx.translate(pose.weight+pose.torso_lean+facing*turn*4,GROUND+pose.offset-349);
    ctx.rotate(pose.tilt*.019);
    ctx.scale(facing*(1-turn*.28),1);
    if (paint.scarf) {
      path(ctx, `M-43 -12 Q-43 -53 -3 -56 Q32 -57 43 -30 Q54 -9 41 22
        Q36 42 21 49 Q-19 57 -40 38 Q-54 25 -43 -12Z`, paint.scarf, OUTLINE, 3);
      path(ctx, `M-38 -15 Q-34 -47 -3 -50 Q22 -50 37 -28 Q30 -35 11 -39
        Q-20 -40 -38 -15Z`, paint.scarfLight);
      path(ctx, `M-29 -11 Q-26 -30 -6 -37 Q21 -38 34 -15 L33 8
        Q31 29 11 37 Q-2 41 -16 30 Q-31 17 -29 -11Z`, paint.skin, paint.scarfShade, 2.5);
      path(ctx, 'M-37 16 Q-29 42 4 43 Q-16 52 -35 37Z', paint.scarfShade);
    } else {
      oval(ctx,-34,7,9,13,paint.skin,OUTLINE,2.6);
      path(ctx, `M-32 -25 Q-25 -46 3 -44 Q33 -43 36 -17 L35 9
        Q34 31 14 40 Q3 45 -13 39 Q-30 29 -33 13Z`, paint.skin, OUTLINE, 3);
      path(ctx, `M-37 -10 Q-45 -37 -28 -49 Q-13 -63 14 -56 Q41 -48 41 -35
        Q44 -24 34 -14 Q28 -35 18 -32 Q-6 -24 -22 -34 Q-29 -23 -29 -6Z`,
      '#302a34', OUTLINE, 2.6);
      path(ctx, 'M-30 -43 Q-9 -57 13 -50 Q22 -48 29 -41 Q8 -51 -13 -42Z', '#56404a');
    }
    oval(ctx,-20,16,8,4,'#e28d783f');
    oval(ctx,24,14,6,4,'#e28d783f');
    ctx.translate(turn*17,0);
    ctx.scale(1-turn*.40,1);
    expression(ctx,pose,paint);
    if (!paint.scarf) {
      oval(ctx,-15,2,12.6,10.8,'#ffe2aa0a',OUTLINE,2.6);
      oval(ctx,16,2,12.6,10.8,'#ffe2aa0a',OUTLINE,2.6);
      path(ctx, 'M-3 1 Q1 -3 4 1 M-27 1 L-36 -2', null, OUTLINE, 2.4);
    }
  });
}

export function drawCartoonActor(ctx, actor) {
  const pose = actor.body_pose;
  const paint = palette(actor);
  const facing = pose.facing;
  const near = facing > 0 ? 1 : 0;
  const far = 1-near;
  color(ctx, ()=>{
    ctx.lineJoin='round';
    ctx.lineCap='round';
    oval(ctx,actor.x,GROUND+1,59,10,'#47344825');
    for (const foot of pose.legs) {
      if (foot.planted) oval(ctx,foot.end[0]+5*facing,GROUND+1,26,4,'#46303c44');
    }
    leg(ctx,pose.legs[far],facing,paint,true);
    leg(ctx,pose.legs[near],facing,paint,false);
    arm(ctx,pose.arms[far],paint,true);
    arm(ctx,pose.arms[near],paint,false);
    color(ctx,()=>{
      ctx.translate(actor.x,0);
      torso(ctx,pose,paint);
      head(ctx,pose,paint);
    });
  });
}

export function drawCartoonShoulder(ctx, actor, edge, side) {
  const paint = palette(actor);
  color(ctx, ()=>{
    ctx.translate(edge,514+actor.body_pose.offset);
    ctx.scale(-side,1);
    path(ctx, 'M-45 -113 Q24 -100 60 -57 Q88 -22 97 100 H-45Z',paint.seam,OUTLINE,3);
    oval(ctx,-12,-112,41,51,paint.scarf ?? '#302a34',OUTLINE,3);
  });
}
