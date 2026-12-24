// Torso masks and joint landmarks for the two painted body sprites.
const HEIGHT_SCALE = .328;
const LIMB_WIDTH_SCALE = .37;
const FIGURES = [
  {
    center: 405, floor: 1001, widthScale: .40, neckline: -293,
    torso: [[317, 94], [349, 75], [369, 42], [442, 42], [459, 76], [492, 92],
      [490, 164], [484, 206], [493, 257], [532, 464], [532, 517],
      [277, 517], [278, 465], [318, 245], [326, 207], [320, 151]],
    arms: [
      {joints: [[305, 111], [252, 280], [182, 405]],
        rows: [[86, 278, 331], [128, 266, 332], [187, 253, 327], [221, 234, 313],
          [271, 213, 295], [322, 188, 268], [377, 167, 228], [409, 151, 203],
          [461, 136, 195], [521, 137, 195]]},
      {joints: [[504, 111], [556, 279], [625, 405]],
        rows: [[86, 478, 548], [128, 478, 551], [187, 483, 561], [221, 488, 574],
          [271, 507, 596], [321, 536, 620], [377, 578, 649], [409, 605, 655],
          [462, 607, 668], [521, 608, 671]]},
    ],
    legs: [
      {joints: [[345, 480], [337, 704], [325, 930]],
        rows: [[456, 277, 407], [510, 277, 405], [652, 274, 399], [749, 271, 392],
          [897, 266, 386], [930, 266, 382], [1008, 264, 379]]},
      {joints: [[459, 480], [471, 704], [480, 930]],
        rows: [[456, 405, 533], [510, 407, 535], [651, 413, 537], [750, 419, 543],
          [897, 421, 548], [930, 425, 550], [1008, 427, 554]]},
    ],
  },
  {
    center: 1126, floor: 1002, widthScale: .43, neckline: -296,
    torso: [[1003, 94], [1064, 53], [1087, 20], [1164, 22], [1182, 53], [1249, 94],
      [1248, 157], [1233, 215], [1240, 274], [1264, 462], [1261, 532],
      [986, 532], [987, 449], [1009, 270], [1022, 217], [1007, 150]],
    arms: [
      {joints: [[995, 107], [946, 288], [890, 417]],
        rows: [[83, 963, 1020], [126, 948, 1020], [188, 921, 1021], [238, 927, 1019],
          [285, 902, 988], [341, 880, 958], [394, 862, 931], [420, 855, 928],
          [468, 844, 921], [526, 847, 921]]},
      {joints: [[1252, 107], [1304, 285], [1361, 417]],
        rows: [[83, 1229, 1289], [126, 1229, 1307], [188, 1229, 1331], [238, 1233, 1327],
          [285, 1250, 1347], [341, 1291, 1371], [394, 1324, 1391], [420, 1330, 1393],
          [469, 1330, 1403], [526, 1330, 1402]]},
    ],
    legs: [
      {joints: [[1060, 486], [1048, 706], [1035, 930]],
        rows: [[468, 981, 1126], [531, 980, 1123], [651, 978, 1120], [757, 973, 1115],
          [895, 969, 1104], [930, 966, 1100], [1010, 956, 1095]]},
      {joints: [[1186, 486], [1203, 706], [1214, 930]],
        rows: [[468, 1126, 1268], [531, 1128, 1270], [651, 1132, 1270], [757, 1138, 1276],
          [895, 1150, 1282], [930, 1156, 1284], [1010, 1156, 1301]]},
    ],
  },
];

const add = ([x,y], [u,v]) => [x+u,y+v];
const diff = ([x,y], [u,v]) => [x-u,y-v];
const mix = (a,b,t) => a.map((value,i)=>value+(b[i]-value)*t);
const distance = ([x,y]) => Math.hypot(x,y);
const offsetAlong = (point, direction, length) => {
  const factor = length/(distance(direction)||1);
  return add(point,direction.map(value=>value*factor));
};

function basis(from, to) {
  const direction = diff(to,from), length = distance(direction)||1;
  const x=direction[0]/length, y=direction[1]/length;
  return {x,y,length};
}

function boneMap(start, end, first, last) {
  const src=basis(start,end), dst=basis(first,last);
  return point=>{
    const [x,y]=diff(point,start);
    const along=(x*src.x+y*src.y)*dst.length/src.length;
    const across=(-x*src.y+y*src.x)*LIMB_WIDTH_SCALE;
    return [first[0]+along*dst.x-across*dst.y,first[1]+along*dst.y+across*dst.x];
  };
}

function triangle(ctx, image, src, dst) {
  const [[x0,y0],[x1,y1],[x2,y2]]=src, [[u0,v0],[u1,v1],[u2,v2]]=dst;
  const a=x1-x0,b=x2-x0,c=y1-y0,d=y2-y0,det=a*d-b*c;
  const A=((u1-u0)*d-(u2-u0)*c)/det, C=((u2-u0)*a-(u1-u0)*b)/det;
  const B=((v1-v0)*d-(v2-v0)*c)/det, D=((v2-v0)*a-(v1-v0)*b)/det;
  const center=[(u0+u1+u2)/3,(v0+v1+v2)/3];
  const left=Math.min(x0,x1,x2)-2, top=Math.min(y0,y1,y2)-2;
  const w=Math.max(x0,x1,x2)+2-left, h=Math.max(y0,y1,y2)+2-top;
  ctx.save();
  ctx.beginPath();
  dst.forEach((point,index)=>{
    // A subpixel overlap hides the antialiased seam between adjacent triangles.
    const [x,y]=offsetAlong(point,diff(point,center),.36);
    if(index===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
  });
  ctx.closePath();
  ctx.clip();
  ctx.transform(A,B,C,D,u0-A*x0-C*y0,v0-B*x0-D*y0);
  ctx.drawImage(image,left,top,w,h,left,top,w,h);
  ctx.restore();
}

function strip(ctx,image,{rows,joints},targets,{start=0,stop=rows.length-1,plantedSole=false,socket}={}) {
  const [a,b,c]=joints, [p,q,r]=targets;
  const upper=boneMap(a,b,p,q), lower=boneMap(b,c,q,r);
  const shape = ([x,y]) => {
    const bent=mix(upper([x,y]),lower([x,y]),Math.min(1,Math.max(0,(y-b[1]+33)/66)));
    if(socket && y<socket.until) {
      const t=Math.min(1,Math.max(0,(y-rows[0][0])/(socket.until-rows[0][0])));
      return mix(socket.map([x,y]),bent,t*t);
    }
    if(!plantedSole || y<c[1]-48) return bent;
    // Undo the shin rotation gradually at the ankle so the entire shoe
    // follows the foot contact without exposing a cut across its upper.
    const shoe=add(r,[(x-c[0])*LIMB_WIDTH_SCALE,(y-c[1])*HEIGHT_SCALE]);
    return mix(bent,shoe,Math.min(1,(y-c[1]+48)/48));
  };
  let last, mappedLast;
  for (const [y,left,right] of rows.slice(start,stop+1)) {
    const row=[[left,y],[right,y]], mapped=row.map(shape);
    if(last){
      triangle(ctx,image,[last[0],last[1],row[0]],[mappedLast[0],mappedLast[1],mapped[0]]);
      triangle(ctx,image,[last[1],row[1],row[0]],[mappedLast[1],mapped[1],mapped[0]]);
    }
    last=row; mappedLast=mapped;
  }
}

export function figureFor(portrait) {
  return FIGURES[portrait < 3 ? 0 : 1];
}

export function torsoShift(y, lean) {
  return (-y-142)*lean/146;
}

function projection(figure,weight,offset,lean=0) {
  return ([x,y])=>{
    const height=(y-figure.floor)*HEIGHT_SCALE;
    return [weight+(x-figure.center)*figure.widthScale+torsoShift(height,lean),offset+height];
  };
}

export function paintTorso(ctx,image,figure,weight=0,offset=0,lean=0,pose={}) {
  const map=projection(figure,weight,offset,lean);
  const hem=pose.hem || 0, roll=pose.shoulder_roll || 0;
  const shape=([x,y])=>{
    const [u,v]=map([x,y]);
    const side=(x-figure.center)/138;
    const loose=Math.max(0,Math.min(1,(y-230)/270));
    const shoulder=Math.max(0,1-(y-70)/220);
    return [u+hem*loose*loose, v+roll*side*shoulder+hem*side*loose*.43];
  };
  // Warp the shirt and its painted folds together, leaving the neck fixed.
  const rows=[...new Set(figure.torso.map(point=>point[1]))].sort((a,b)=>a-b);
  let previous;
  for(const y of rows){
    const edges=[];
    for(let i=0;i<figure.torso.length;i++){
      const [x1,y1]=figure.torso[i], [x2,y2]=figure.torso[(i+1)%figure.torso.length];
      if(y1===y2 || y<Math.min(y1,y2) || y>Math.max(y1,y2)) continue;
      edges.push(x1+(x2-x1)*(y-y1)/(y2-y1));
    }
    const left=Math.min(...edges), right=Math.max(...edges);
    const row=[[left,y],[figure.center,y],[right,y]];
    if(previous){
      for(let i=0;i<2;i++){
        const a=previous[i],b=previous[i+1],c=row[i],d=row[i+1];
        triangle(ctx,image,[a,b,c],[shape(a),shape(b),shape(c)]);
        triangle(ctx,image,[b,d,c],[shape(b),shape(d),shape(c)]);
      }
    }
    previous=row;
  }
}

export function paintLeg(ctx,image,figure,leg,index,pose,here,walking) {
  const part=figure.legs[index], map=projection(figure,pose.weight,pose.offset);
  const root=map(part.joints[0]), ankle=add(here(leg.end),[0,-11]);
  const knee=walking?here(leg.joint):mix(map(part.joints[1]),mix(root,ankle,.5),.56);
  strip(ctx,image,part,[root,knee,ankle],{plantedSole:true,socket:{map,until:598}});
}

export function paintArm(ctx,image,figure,arm,index,pose,here,gripOnly = false) {
  const part=figure.arms[index], map=projection(figure,pose.weight,pose.offset,pose.torso_lean);
  const [shoulder,elbow,wrist]=part.joints, root=map(shoulder);
  root[1]+=(index?1:-1)*(pose.shoulder_roll||0)*.8;
  const upper=diff(arm.joint,arm.root), lower=diff(arm.end,arm.joint);
  const bending=offsetAlong(root,upper,distance(diff(elbow,shoulder))*HEIGHT_SCALE);
  const free=offsetAlong(bending,lower,distance(diff(wrist,elbow))*HEIGHT_SCALE);
  const end=arm.attached?here(arm.end):free;
  const joint=arm.attached?mix(bending,here(arm.joint),.62):bending;
  const wristRow=part.rows.length-3;
  const segment=gripOnly?{start:wristRow}:arm.attached?{stop:wristRow}:{};
  strip(ctx,image,part,[root,joint,end],{...segment,socket:{map,until:232}});
}
