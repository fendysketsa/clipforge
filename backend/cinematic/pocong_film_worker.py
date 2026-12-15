"""Render the requested original pocong film with actual animated 3D geometry.

Eight scripted scenes are covered by eighteen motivated shots: the opening
knocks, the establishing wide, over-the-shoulder at the headstone, Mira's
lantern and letter, the breaking mound, the slow rise, the father's face, the
red thread, Mira's decision, the letter insert, the bowed head, the return,
and the dawn callback where Mira knocks the headstone three times.
"""
import argparse
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import time

import bpy
from mathutils import Matrix, Vector
from mathutils.noise import noise_vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from blender_worker import material, mesh, surface, curve, panel


def smooth(value):
    value = max(0., min(1., value))
    return value * value * (3 - 2 * value)


def lerp(a, b, u):
    return a + (b - a) * u


def keys(table, t):
    """Piecewise smooth interpolation over (time, value) keys."""
    if t <= table[0][0]:
        return table[0][1]
    for (ta, va), (tb, vb) in zip(table, table[1:]):
        if t <= tb:
            return lerp(va, vb, smooth((t - ta) / (tb - ta)))
    return table[-1][1]


def render_still(scene, target):
    """Keep task logs bounded; Blender errors remain visible on stderr."""
    scene.render.filepath=str(target)
    sys.stdout.flush();original=os.dup(1)
    try:
        with open(os.devnull,'w') as quiet:
            os.dup2(quiet.fileno(),1)
            bpy.ops.render.render(write_still=True)
            ctypes.CDLL(None).fflush(None)
    finally:
        os.dup2(original,1);os.close(original)


def sphere(name, location, scale, mat, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, location=location)
    obj=bpy.context.object;obj.name=name;obj.scale=scale;obj.parent=parent
    obj.data.materials.append(mat)
    for face in obj.data.polygons:face.use_smooth=True
    return obj


def text(name, body, location, size, mat, rotation=(math.pi/2,0,0), parent=None):
    data=bpy.data.curves.new(name,'FONT');data.body=body;data.align_x='CENTER'
    data.size=size;data.extrude=.0015;data.bevel_depth=.0007
    obj=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(obj)
    obj.location=location;obj.rotation_euler=rotation;obj.parent=parent;obj.data.materials.append(mat)
    return obj


def light(name, kind, location, color, energy, size=3):
    data=bpy.data.lights.new(name,kind);data.energy=energy;data.color=color
    if kind=='AREA':data.shape='DISK';data.size=size
    obj=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(obj);obj.location=location
    obj.rotation_euler=(Vector((0,0,1))-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


def verify_assets():
    assets=HERE/'assets/makehuman'
    for record in json.loads((assets/'provenance.json').read_text())['assets']:
        if hashlib.sha256((assets/record['url'].rsplit('/',1)[1]).read_bytes()).hexdigest()!=record['sha256']:
            raise RuntimeError('Authored face asset changed after provenance verification.')
    return assets


def father_head(mat, parent):
    """Use the CC0 authored human topology, not assembled facial primitives."""
    assets=verify_assets()
    vertices=[];faces=[];group=''
    for line in (assets/'base.obj').read_text().splitlines():
        if line.startswith('v '):vertices.append([float(x) for x in line.split()[1:4]])
    for line in (assets/'asian-male-old.target').read_text().splitlines():
        if not line.strip() or line.startswith('#'):continue
        row=line.split();index=int(row[0])
        vertices[index]=[a+float(b) for a,b in zip(vertices[index],row[1:4])]
    eyes={}
    for line in (assets/'base.obj').read_text().splitlines():
        if line.startswith('g '):group=line[2:]
        elif line.startswith('f '):
            indices=[int(t.split('/')[0])-1 for t in line.split()[1:]]
            if group in ('joint-l-eye','joint-r-eye'):eyes.setdefault(group,set()).update(indices)
            if group=='body' and all(vertices[i][1]>5.0 and abs(vertices[i][0])<1.15 for i in indices):faces.append(indices)
    def position(v):return (v[0]*.22,-(v[2]-.6)*.22-.04,1.79+(v[1]-6.65365)*.22)
    selected=sorted(set(i for face in faces for i in face));mapping={v:i for i,v in enumerate(selected)}
    obj=mesh('Sudaryo authored human face',[position(vertices[i]) for i in selected],
        [tuple(mapping[i] for i in f) for f in faces],mat,parent,subdiv=2)
    centers=[position([sum(vertices[i][axis] for i in indices)/len(indices) for axis in range(3)]) for indices in eyes.values()]
    return obj,centers


MIRA_SCALE=1.64/14.94
MIRA_FOOT_OFFSET=8.16
# Skeleton authored from the CC0 MakeHuman joint markers. Order is hierarchical,
# because a pose matrix must be applied after its parent's.
MIRA_BONES=[
    ('pelvis','joint-pelvis','joint-spine-3'),
    ('spine','joint-spine-3','joint-spine-1'),
    ('chest','joint-spine-1','joint-neck'),
    ('neck','joint-neck','joint-head'),
    ('head','joint-head','joint-head-2'),
    ('clavicleL','joint-l-clavicle','joint-l-shoulder'),
    ('upper_armL','joint-l-shoulder','joint-l-elbow'),
    ('forearmL','joint-l-elbow','joint-l-hand'),
    ('clavicleR','joint-r-clavicle','joint-r-shoulder'),
    ('upper_armR','joint-r-shoulder','joint-r-elbow'),
    ('forearmR','joint-r-elbow','joint-r-hand'),
    ('thighL','joint-l-upper-leg','joint-l-knee'),
    ('shinL','joint-l-knee','joint-l-ankle'),
    ('footL','joint-l-ankle','joint-l-foot-1'),
    ('thighR','joint-r-upper-leg','joint-r-knee'),
    ('shinR','joint-r-knee','joint-r-ankle'),
    ('footR','joint-r-ankle','joint-r-foot-1'),
]
MIRA_ORDER=[name for name,_a,_b in MIRA_BONES]


def mira_point(vertex):
    """MakeHuman centimetres (y up, z forward) to metres (z up, -y forward)."""
    return Vector((vertex[0]*MIRA_SCALE,-vertex[2]*MIRA_SCALE,(vertex[1]+MIRA_FOOT_OFFSET)*MIRA_SCALE))


def authored(assets,target):
    """Load the CC0 MakeHuman topology once and apply one macro target."""
    vertices=[]
    lines=(assets/'base.obj').read_text().splitlines()
    for line in lines:
        if line.startswith('v '):vertices.append([float(x) for x in line.split()[1:4]])
    for line in (assets/target).read_text().splitlines():
        if not line.strip() or line.startswith('#'):continue
        row=line.split();index=int(row[0])
        vertices[index]=[a+float(b) for a,b in zip(vertices[index],row[1:4])]
    groups={};group=''
    for line in lines:
        if line.startswith('g '):group=line[2:].strip()
        elif line.startswith('f '):groups.setdefault(group,[]).append([int(token.split('/')[0])-1 for token in line.split()[1:]])
    return vertices,groups


def joint_centres(vertices,groups):
    centres={}
    for name,faces in groups.items():
        if not name.startswith('joint-'):continue
        indices={i for face in faces for i in face}
        centres[name]=mira_point([sum(vertices[i][k] for i in indices)/len(indices) for k in range(3)])
    return centres


def mira_joints(spot,yaw,hands,feet,*,lean=0.,root_z=.95):
    """Connected adult anatomy with the authored MakeHuman proportions."""
    front=(math.sin(yaw),-math.cos(yaw),0.)
    right=(-math.cos(yaw),-math.sin(yaw),0.)
    def add(a,b):return tuple(x+y for x,y in zip(a,b))
    def mul(a,k):return tuple(x*k for x in a)
    def sub(a,b):return tuple(x-y for x,y in zip(a,b))
    def length(a):return math.sqrt(sum(x*x for x in a))
    def ik(root,target,upper,lower,pole):
        delta=sub(target,root);distance=max(1.e-8,length(delta));direction=mul(delta,1/distance)
        projected=sub(pole,mul(direction,sum(x*y for x,y in zip(pole,direction))))
        if length(projected)<1.e-6:projected=(1.,0.,0.)
        projected=mul(projected,1/length(projected))
        reach=min(upper+lower-1.e-6,max(abs(upper-lower)+1.e-6,distance))
        along=(upper*upper-lower*lower+reach*reach)/(2*reach)
        height=math.sqrt(max(0.,upper*upper-along*along))
        joint=add(root,add(mul(direction,along),mul(projected,height)))
        end=add(root,mul(direction,reach))
        return joint,end,length(sub(end,target))
    pelvis=(spot[0],spot[1],root_z)
    chest=add(add(pelvis,(0.,0.,.44)),mul(front,lean*.18))
    neck=add(chest,(0.,0.,.126))
    head=add(neck,(0.,0.,.119))
    result=dict(pelvis=pelvis,chest=chest,neck=neck,head=head)
    errors={}
    for side,sign in (('L',-1),('R',1)):
        shoulder=add(chest,add(mul(right,sign*.165),(0.,0.,-.03)))
        hip=add(pelvis,mul(right,sign*.105))
        pole_arm=add(add(mul(front,-.55+lean*1.2),mul(right,sign*.55)),(0.,0.,-.15))
        elbow,hand,herror=ik(shoulder,hands[side],.25,.248,pole_arm)
        pole_leg=add(mul(front,1.),(0.,0.,.2))
        knee,foot,ferror=ik(hip,feet[side],.462,.418,pole_leg)
        result.update({f'shoulder{side}':shoulder,f'elbow{side}':elbow,f'hand{side}':hand,
            f'hip{side}':hip,f'knee{side}':knee,f'foot{side}':foot})
        errors[f'hand{side}']=herror;errors[f'foot{side}']=ferror
    return result,errors


def pose_character(rig,targets):
    """Drive every bone to an absolute world segment, keeping its rest length."""
    for name in MIRA_ORDER:
        if name not in targets:continue
        a,b=targets[name];bone=rig.pose.bones[name]
        direction=Vector(b)-Vector(a)
        if direction.length<1e-6:continue
        rotation=Vector((0,1,0)).rotation_difference(direction.normalized())
        matrix=rotation.to_matrix().to_4x4()
        ratio=direction.length/rig.data.bones[name].length
        for row in range(3):matrix[row][1]*=ratio
        matrix.translation=Vector(a)
        bone.matrix=matrix
    bpy.context.view_layer.update()


def build_mira(state):
    """Mira: the CC0 authored female body, skinned to a real armature."""
    assets=verify_assets()
    vertices,groups=authored(assets,'asian-female-young.target')
    centres=joint_centres(vertices,groups)
    skin=material('Mira warm skin','#a58068')
    skin.node_tree.nodes.get('Principled BSDF').inputs['Subsurface Weight'].default_value=.06
    hair=material('Mira dark hair','#221a1a');hair.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.5
    knit=material('Mira deep teal knit','#2b3b3f',True)
    skirt=material('Mira dark skirt','#20232a',True)
    scarf=material('Mira red knitted scarf','#8d332c',True)
    shoes=material('Mira dark shoes','#1c1c20',True)
    white=material('Mira eye whites','#a8a69a');iris=material('Mira iris','#241c18')
    def part(name,faces,mat,subdiv=1):
        used=sorted({i for face in faces for i in face});mapping={v:i for i,v in enumerate(used)}
        return mesh(name,[mira_point(vertices[i]) for i in used],
            [tuple(mapping[i] for i in face) for face in faces],mat,subdiv=subdiv)
    # The helper meshes are authored garments: knit top, skirt and hair. Hair that
    # covers the face is dropped, the rest is kept as a real hair shell.
    parts=[part('Mira body',groups['body'],skin),
           part('Mira knit top',[f for f in groups['helper-tights']
                if sum(vertices[i][1] for i in f)/len(f)>.30],knit),
           part('Mira skirt',groups['helper-skirt'],skirt),
           part('Mira hair',[f for f in groups['helper-hair']
                if not (sum(vertices[i][2] for i in f)/len(f)>.75
                        and abs(sum(vertices[i][0] for i in f)/len(f))<.90
                        and sum(vertices[i][1] for i in f)/len(f)>4.9)],hair)]
    # Red knitted scarf: the story's thread colour, a real torus at the neck.
    neck=centres['joint-neck'];scarf_verts=[];scarf_faces=[];ring,tube=28,8
    for i in range(ring):
        a=i*math.tau/ring;radius=.098+.014*math.sin(a*3)
        for j in range(tube):
            b=j*math.tau/tube
            scarf_verts.append((neck.x+radius*math.cos(a)+.024*math.cos(b)*math.cos(a),
                                neck.y+radius*math.sin(a)+.024*math.cos(b)*math.sin(a),
                                neck.z-.03+.030*math.sin(b)))
    for i in range(ring):
        for j in range(tube):
            a=i*tube+j;b=i*tube+(j+1)%tube;c=((i+1)%ring)*tube+(j+1)%tube;d=((i+1)%ring)*tube+j
            scarf_faces.append((a,b,c,d))
    parts.append(mesh('Mira scarf',scarf_verts,scarf_faces,scarf,subdiv=1))
    rig_data=bpy.data.armatures.new('Mira skeleton')
    rig=bpy.data.objects.new('Mira rig',rig_data)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active=rig;rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for name,head,tail in MIRA_BONES:
        bone=rig_data.edit_bones.new(name)
        bone.head=centres[head];bone.tail=centres[tail]
    bpy.ops.object.mode_set(mode='OBJECT')
    for obj in parts:obj.select_set(True)
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    rig.select_set(False)
    # Eyes and shoes are rigid: one vertex group each, no heat weighting.
    def bind(obj,bone_name):
        group=obj.vertex_groups.new(name=bone_name)
        group.add(list(range(len(obj.data.vertices))),1.,'REPLACE')
        modifier=obj.modifiers.new('Mira armature','ARMATURE');modifier.object=rig
        parts.append(obj)
    for eye in ('joint-l-eye','joint-r-eye'):
        centre=centres[eye]
        bind(sphere('Mira eyeball',(centre.x,centre.y-.006,centre.z),(.0125,.010,.0135),white),'head')
        bind(sphere('Mira iris',(centre.x,centre.y-.013,centre.z),(.0065,.003,.0075),iris),'head')
    for side,sign in (('L',1),('R',-1)):
        ankle=centres[f'joint-{"l" if sign>0 else "r"}-ankle']
        bind(panel(f'Mira shoe {side}',(ankle.x,ankle.y-.035,.05),(.095,.235,.075),shoes,.02),f'foot{side}')
    lengths={name:(centres[tail]-centres[head]).length for name,head,tail in MIRA_BONES}
    # The letter is a physical prop held by the hands, not a camera overlay.
    paper_mat=material('Mira letter paper','#d9cda6',True)
    ink=material('Mira letter ink','#243029')
    paper=bpy.data.objects.new('Mira letter',None);bpy.context.collection.objects.link(paper)
    left=panel('Letter left half',(-.0525,0,0),(.105,.30,.002),paper_mat,.002);left.parent=paper
    right_verts=[];right_faces=[]
    x0,x1,y0,y1,t=0.,.105,-.15,.15,.0011
    for zz in (-t,t):
        right_verts.extend([(x0,y0,zz),(x1,y0,zz),(x1,y1,zz),(x0,y1,zz)])
    right_faces=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(2,3,7,6),(1,2,6,5),(3,0,4,7)]
    right=mesh('Letter right half',right_verts,right_faces,paper_mat,paper,subdiv=0)
    letter=text('Father letter','Kalau kamu pulang,\nlampu teras tetap\nBapak nyalakan.',
        (-.0525,0,.0022),.0122,ink,rotation=(0,0,0),parent=paper)
    letter.data.align_y='CENTER';letter.data.extrude=0;letter.data.bevel_depth=0;letter.visible_shadow=False
    state['mira']=dict(rig=rig,lengths=lengths,centres=centres,
        parts=dict(paper=paper,paper_right=right))
    return state['mira']


def build_shots(spans):
    s=[p['start'] for p in spans];e=[p['end'] for p in spans]
    return [
        dict(name='knocks',start=0.0,end=4.6,cam=((1.62,-3.05,.72),(1.44,-2.78,.66)),
             look=((-.05,.85,.38),(0,.75,.46)),lens=32,fstop=5.6,focus=(0,1.0,.55)),
        dict(name='establish',start=4.6,end=e[0],cam=((5.0,-3.2,2.35),(4.45,-2.55,2.12)),
             look=((-.12,1.10,.55),(-.05,1.15,.62)),lens=40,fstop=8.0,focus=(0,.4,.8)),
        dict(name='ots_headstone',start=e[0],end=16.5,cam=((2.42,-2.20,1.64),(2.18,-1.86,1.57)),
             look=((0,1.45,.84),(0,1.42,.92)),lens=50,fstop=4.0,focus=(0,1.45,.9)),
        dict(name='hands_letter',start=16.5,end=e[1],cam=((2.05,-1.05,1.30),(1.92,-.96,1.26)),
             look=((1.30,.34,1.10),(1.26,.30,1.08)),lens=50,fstop=3.2,focus=(1.3,.35,1.08)),
        dict(name='mound_break',start=e[1],end=32.7,cam=((1.06,-2.88,.48),(.78,-2.06,.42)),
             look=((0,.15,.30),(0,.10,.64)),lens=30,fstop=5.6,focus=(0,.10,.7)),
        dict(name='rise',start=32.7,end=e[2],cam=((1.56,-3.26,.62),(1.40,-2.90,.66)),
             look=((0,.15,1.00),(0,.05,1.35)),lens=34,fstop=5.6,focus=(0,.05,1.5)),
        dict(name='face',start=e[2],end=51.0,cam=((.62,-1.62,1.92),(.56,-1.45,1.88)),
             look=((0,0,1.80),(0,0,1.79)),lens=65,fstop=2.2,focus=(0,0,1.79)),
        dict(name='red_thread',start=51.0,end=e[3],cam=((.40,-.95,2.06),(.36,-.82,2.02)),
             look=((-.02,-.02,1.97),(-.02,-.02,1.95)),lens=85,fstop=1.8,focus=(-.04,-.02,1.99)),
        dict(name='resolve',start=e[3],end=64.5,cam=((.74,-1.66,1.36),(.66,-1.55,1.33)),
             look=((1.46,-2.55,1.26),(1.45,-2.52,1.28)),lens=55,fstop=2.8,focus=(1.46,-2.55,1.3)),
        dict(name='letter_insert',start=64.5,end=71.9,cam=((1.82,-2.06,1.74),(1.77,-2.01,1.69)),
             look=((1.42,-2.44,1.12),(1.42,-2.42,1.12)),lens=55,fstop=3.2,focus=(1.42,-2.42,1.12)),
        dict(name='remember',start=71.9,end=e[4],cam=((.88,-1.98,1.40),(.80,-1.86,1.37)),
             look=((1.46,-2.55,1.36),(1.46,-2.55,1.34)),lens=60,fstop=2.4,focus=(1.46,-2.55,1.36)),
        dict(name='approach',start=e[4],end=84.0,cam=((2.60,-3.30,1.52),(2.42,-3.05,1.48)),
             look=((.25,.20,1.25),(.15,.10,1.38)),lens=38,fstop=4.0,focus=(.3,.2,1.4)),
        dict(name='reach',start=84.0,end=88.0,cam=((1.96,-1.56,1.62),(1.84,-1.42,1.60)),
             look=((.15,.10,1.70),(.10,.05,1.80)),lens=50,fstop=3.2,focus=(.15,.05,1.8)),
        dict(name='knot_release',start=88.0,end=93.2,cam=((.72,-1.10,1.98),(.66,-.98,1.94)),
             look=((-.02,-.02,1.90),(-.02,-.02,1.86)),lens=70,fstop=2.2,focus=(0,0,1.88)),
        dict(name='head_bow',start=93.2,end=e[5],cam=((.74,-1.42,1.86),(.68,-1.28,1.82)),
             look=((0,-.02,1.78),(0,-.02,1.72)),lens=55,fstop=2.4,focus=(0,-.02,1.78)),
        dict(name='return',start=e[5],end=104.4,cam=((1.56,-3.32,.70),(1.48,-3.05,.72)),
             look=((0,.20,.95),(0,.25,.45)),lens=36,fstop=6.3,focus=(0,.3,.7)),
        dict(name='aftermath',start=104.4,end=e[6],cam=((2.32,-2.36,1.42),(2.18,-2.15,1.40)),
             look=((.30,.75,.70),(.30,.80,.75)),lens=50,fstop=4.0,focus=(.2,.9,.6)),
        dict(name='dawn',start=e[6],end=120.0,cam=((2.30,-2.35,1.10),(2.05,-2.12,1.04)),
             look=((.45,1.30,.70),(.40,1.32,.76)),lens=32,fstop=5.6,focus=(.5,1.3,.7)),
    ]


def pick_shot(shots, t):
    for shot in shots:
        if shot['start']<=t<shot['end']:
            return shot
    return shots[-1]


def build_scene(width, height, fps):
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    rng=random.Random(1842)
    scene=bpy.context.scene;scene.render.engine='BLENDER_EEVEE_NEXT'
    if os.environ.get('POCONG_RENDER_ENGINE')=='CYCLES':
        scene.render.engine='CYCLES';scene.cycles.device='GPU';scene.cycles.samples=16
        prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
        found=False
        for device in prefs.devices:
            device.use=device.type=='OPTIX';found=found or device.use
            print('CYCLES_DEVICE',device.name,device.type,device.use,flush=True)
        if not found:raise RuntimeError('No OptiX GPU; the demo never silently falls back to CPU rendering.')
        scene.cycles.use_denoising=True;scene.cycles.denoiser='OPTIX'
        scene.render.use_persistent_data=True
    scene.render.resolution_x=width;scene.render.resolution_y=height;scene.render.resolution_percentage=100
    scene.render.fps=fps;scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGB'
    scene.render.image_settings.compression=15
    if hasattr(scene,'eevee'):
        scene.eevee.taa_render_samples=24
        scene.eevee.volumetric_samples=16
        scene.eevee.volumetric_tile_size='16'
    scene.view_settings.view_transform='AgX';scene.view_settings.look='AgX - Medium High Contrast'
    scene.world.use_nodes=True
    background=scene.world.node_tree.nodes.get('Background');background.inputs['Color'].default_value=(.045,.075,.12,1)
    background.inputs['Strength'].default_value=.30
    cloth=material('Ivory linen','#d6d4c3',True);cloth.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.88
    rope=material('Twisted burial cloth','#b9b9aa',True)
    skin=material('Quiet grey skin','#77796b',True);dark=material('Deep eye shadows','#11171a')
    skin.node_tree.nodes.get('Principled BSDF').inputs['Subsurface Weight'].default_value=.07
    eye=material('Wet charcoal eyes','#13171a');eye.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.14
    soil=material('Fresh damp earth','#322b22',True);grass=material('Moonlit grass','#263c32',True)
    stone=material('Weathered limestone','#69716c',True);bark=material('Rough old wood','#322e28',True)
    red=material('Faded red wool','#7f2f2d',True);ink=material('Carved dark lettering','#202927')
    # Multiscale earth and woven linen retain detail in foreground shots.
    for mat,colors,scale,strength,distance in (
        (soil,((.008,.006,.004,1),(.075,.042,.018,1)),13,.7,.055),
        (cloth,((.48,.46,.39,1),(.67,.65,.58,1)),280,.24,.0008)):
        nodes=mat.node_tree.nodes;links=mat.node_tree.links;shader=nodes.get('Principled BSDF')
        texture=nodes.new('ShaderNodeTexNoise');texture.inputs['Scale'].default_value=scale;texture.inputs['Detail'].default_value=5
        coordinates=nodes.new('ShaderNodeTexCoord');links.new(coordinates.outputs['Object'],texture.inputs['Vector'])
        ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=colors[0];ramp.color_ramp.elements[1].color=colors[1]
        links.new(texture.outputs['Fac'],ramp.inputs[0]);links.new(ramp.outputs['Color'],shader.inputs['Base Color'])
        bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=strength;bump.inputs['Distance'].default_value=distance
        links.new(texture.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    # The cemetery ground has a real opening, with soil walls and a bottom.
    verts=[];faces=[];steps=48
    for j in range(steps+1):
        y=-9+j*24/steps
        for i in range(steps+1):
            x=-10+i*20/steps;z=-.05+.016*math.sin(x*2.1)*math.cos(y*1.7)
            verts.append((x,y,z))
    for j in range(steps):
        for i in range(steps):
            x=-10+(i+.5)*20/steps;y=-9+(j+.5)*24/steps
            if abs(x)<.65 and abs(y)<1.25:continue
            a=j*(steps+1)+i;faces.append((a,a+1,a+steps+2,a+steps+1))
    mesh('Cemetery ground',verts,faces,soil,subdiv=0)
    for x in (-.68,.68):panel('Grave soil wall',(x,0,-1),(.15,2.6,2.1),soil,.02)
    for y in (-1.32,1.32):panel('Grave soil wall',(0,y,-1),(1.45,.15,2.1),soil,.02)
    panel('Dark grave bottom',(0,0,-2.02),(1.4,2.6,.1),soil,.01)
    tiles=[]
    for side in (-1,1):
        vertices=[];faces=[];nx,ny=22,58
        for j in range(ny+1):
            y=-1.32+j*2.64/ny
            for i in range(nx+1):
                x=side*(i*.87/nx)
                edge=min(1,(1.34-abs(y))*8)
                h=.035+.17*max(0,1-(x/.8)**2)*edge
                vertices.append((x,y,h+.035*noise_vector(Vector((x*12,y*12,.5))).z))
        for j in range(ny):
            for i in range(nx):
                a=j*(nx+1)+i;faces.append((a,a+1,a+nx+2,a+nx+1) if side>0 else (a+nx+1,a+nx+2,a+1,a))
        earth=mesh('Breaking continuous grave mound',vertices,faces,soil,subdiv=1)
        tiles.append((earth,side))
    pebbles=[]
    for index in range(85):
        x=rng.uniform(-.9,.9);y=rng.uniform(-1.48,1.48)
        if abs(x)<.5 and abs(y)<1.1:continue
        radius=rng.uniform(.015,.055)
        stone_obj=sphere('Scattered grave stones',(x,y,.035),(radius,radius*.8,radius*.65),stone)
        if abs(x)<.8 and abs(y)<1.35 and len(pebbles)<10:
            pebbles.append((stone_obj,x,y,rng.uniform(0,.18)))
    # An arched marker, with legible lettering placed in the 3D scene.
    marker=panel('Father headstone',(0,1.45,.48),(.8,.16,.96),stone,.1)
    sphere('Rounded headstone crown',(0,1.45,.94),(.4,.085,.2),stone)
    text('Name','SUDARYO',(0,1.354,.66),.115,ink)
    text('Dates','1962 - 2026',(0,1.352,.45),.065,ink)
    for n in range(13):
        x=rng.choice((-1,1))*rng.uniform(1.8,7.5);y=rng.uniform(1.4,12)
        panel('Distant grave',(x,y,.35),(.5,.12,.7),stone,.08)
    blades=[]
    for n in range(1100):
        x=rng.uniform(-7,7);y=rng.uniform(-5,13)
        if abs(x)<.85 and abs(y)<1.6:continue
        h=rng.uniform(.08,.25)
        verts=[];faces=[]
        for k in range(4):
            a=rng.random()*math.tau;dx,dy=math.cos(a)*.012,math.sin(a)*.012;bend=rng.uniform(-.09,.09)
            offset=len(verts);verts.extend([(x-dx,y-dy,0),(x+dx,y+dy,0),(x+dx+bend*.5,y+dy+.02,h*.6),(x-dx+bend*.5,y-dy+.02,h*.6),(x+bend,y+.04,h)])
            faces.extend([(offset,offset+1,offset+2,offset+3),(offset+3,offset+2,offset+4)])
        obj=mesh('Grass tuft',verts,faces,grass,subdiv=0)
        obj.location=(x,y,0)
        for vertex in obj.data.vertices:
            vertex.co.x-=x;vertex.co.y-=y
        phase=rng.random()*math.tau
        if x*x+y*y<10:blades.append((obj,h,phase))
    for n in range(22):
        x=rng.choice((-1,1))*rng.uniform(3.4,10);y=rng.uniform(3,14);h=rng.uniform(3,6)
        trunk=surface('Old tree',[(0,.18,.17),(h*.3,.14,.14),(h*.7,.09,.1),(h,.035,.035)],bark,center=(x,y,0),segments=10,subdiv=1)
        for side in (-1,1):
            curve('Tree branch',[(x,y,h*.5),(x+side*.5,y+.2,h*.7),(x+side*.9,y+.4,h*.85)],bark,.045)
        for cluster in range(4):
            ox=rng.uniform(-.65,.65);oy=rng.uniform(-.5,.5);oz=rng.uniform(-.3,.5)
            canopy=sphere('Leafy tree crown',(x+ox,y+oy,h+oz),(.65,.7,.6),grass)
            for vertex in canopy.data.vertices:
                vertex.co+=noise_vector(vertex.co*9)*.18
    # The warm porch light is a physical object seen in the closing shot.
    house=material('Distant plaster','#656355');panel('House in distance',(-1,12,1.1),(3.4,1,2.2),house,.05)
    roof=material('Aged clay roof','#52372d',True)
    mesh('Village house pitched roof',[(-3,11.25,2.2),(1,11.25,2.2),(-1,11.25,3.1),(-3,12.8,2.2),(1,12.8,2.2),(-1,12.8,3.1)],[(0,2,5,3),(2,1,4,5),(0,1,2),(3,5,4)],roof,subdiv=0)
    for x in (-2.7,.7):panel('Porch wooden post',(x,11.0,1.0),(.11,.11,2.0),bark,.02)
    panel('Porch beam',(-1,11.0,2.03),(3.7,.14,.16),bark,.02)
    emissive=material('Warm lamp glass','#ffbd63');shader=emissive.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Emission Color'].default_value=(1,.38,.08,1);shader.inputs['Emission Strength'].default_value=3
    panel('Porch window',(-.9,11.45,1.2),(.42,.05,.65),emissive,.02)
    practical=light('Porch lamp','POINT',(-.9,11.1,1.5),(1,.48,.16),45)
    # A spade and a small wreath make the grave read as freshly closed.
    spade_wood=material('Spade worn ash','#6a5238',True);spade_metal=material('Spade dark iron','#4a4e4f')
    curve('Spade shaft',[(1.28,2.12,.86),(1.18,1.98,.45),(1.08,1.84,.10)],spade_wood,.022)
    curve('Spade grip',[(1.20,2.06,.92),(1.32,2.16,.96),(1.40,2.24,.92)],spade_wood,.018)
    blade=panel('Spade blade',(1.06,1.80,.02),(.20,.04,.30),spade_metal,.02);blade.rotation_euler.x=.22
    wreath_mat=material('Wreath leaves','#33432f',True)
    wreath=curve('Grave wreath ring',[(.06+.17*math.cos(i*math.tau/32),1.30+.045*math.sin(i*math.tau/32),.18+.14*math.sin(i*math.tau/32))
        for i in range(33)],wreath_mat,.032)
    for n in range(9):
        a=n*math.tau/9
        sphere('Wreath bloom',(.06+.16*math.cos(a),1.285,.18+.13*math.sin(a)),(.035,.03,.035),
               material(f'Wreath flower {n}','#c8c0a4'))
    # Lantern and gate establish Mira's camera-side position.
    metal=material('Aged lantern iron','#343332');glass=material('Lantern warm panes','#d59b4d')
    lantern=bpy.data.objects.new('Mira lantern',None);bpy.context.collection.objects.link(lantern);lantern.location=(1,-1.7,.32)
    panel('Lantern base',(0,0,-.12),(.25,.25,.08),metal,.025).parent=lantern
    panel('Lantern glass',(0,0,.05),(.17,.17,.29),glass,.018).parent=lantern
    panel('Lantern lid',(0,0,.22),(.27,.27,.06),metal,.02).parent=lantern
    flame=material('Lantern flame','#ffbf66');flame_shader=flame.node_tree.nodes.get('Principled BSDF')
    flame_shader.inputs['Emission Color'].default_value=(1,.4,.07,1);flame_shader.inputs['Emission Strength'].default_value=4
    pane=glass.node_tree.nodes.get('Principled BSDF');pane.inputs['Transmission Weight'].default_value=.9;pane.inputs['Roughness'].default_value=.1
    sphere('Lantern flame',(0,0,.045),(.035,.035,.1),flame,lantern)
    for x in (-.1,.1):
        for y in (-.1,.1):panel('Lantern corner',(x,y,.05),(.018,.018,.31),metal,.006).parent=lantern
    curve('Lantern handle',[(-.09,0,.23),(-.12,0,.4),(0,0,.46),(.12,0,.4),(.09,0,.23)],metal,.012,lantern)
    lamp=light('Lantern practical','POINT',(1,-1.7,.55),(1,.4,.12),110);lamp.data.shadow_soft_size=.28
    for x in (-2,-1.5,-1,-.5,0,.5,1,1.5,2):panel('Cemetery gate bar',(x,-3.6,.7),(.045,.05,1.4),metal,.012)
    for z in (.2,1.1):panel('Gate rail',(0,-3.6,z),(4.3,.06,.06),metal,.012)
    root=bpy.data.objects.new('Pocong articulated body',None);bpy.context.collection.objects.link(root)
    profile=[(0,.16,.15),(.08,.23,.19),(.3,.27,.2),(.65,.29,.21),(.95,.28,.22),(1.16,.35,.24),(1.39,.38,.21),(1.55,.24,.17)]
    body=surface('Continuous shroud body',profile,cloth,parent=root,segments=64,subdiv=2)
    original=[v.co.copy() for v in body.data.vertices]
    for vertex in body.data.vertices:
        theta=math.atan2(vertex.co.y,vertex.co.x);z=vertex.co.z
        fold=.009*math.sin(theta*17+z*7)+.005*math.sin(theta*29-z*5)
        vertex.co.x+=math.cos(theta)*fold;vertex.co.y+=math.sin(theta)*fold
    cloth_rest=[v.co.copy() for v in body.data.vertices]
    face,eyes=father_head(skin,root)
    white=material('Muted eye whites','#96978a')
    for center in eyes:
        x,y,z=center
        sphere('Natural eyeball',center,(.033,.033,.033),white,root)
        sphere('Natural dark iris',(x,y-.031,z),(.014,.004,.014),eye,root)
    # Elliptical cloth hood leaves an actual opening around the face.
    hv=[];hf=[];around=72;rows=12
    for j in range(rows):
        t=j/(rows-1);rx=.168+.035*math.sin(t*math.pi);rz=.245-.01*t
        for i in range(around):
            a=i*math.tau/around;w=.004*math.sin(a*15+t*8)
            hv.append(((rx+w)*math.cos(a),-.175+.34*t,1.79+(rz+w)*math.sin(a)))
    for j in range(rows-1):
        for i in range(around):
            a=j*around+i;b=j*around+(i+1)%around;hf.append((a,b,b+around,a+around))
    hf.append(tuple((rows-1)*around+i for i in range(around)))
    mesh('Folded hood with face opening',hv,hf,cloth,root,subdiv=2)
    rim=[(.169*math.cos(i*math.tau/72),-.176,1.79+.246*math.sin(i*math.tau/72)) for i in range(73)]
    curve('Soft hood opening',rim,cloth,.005,root)
    knot=sphere('Top cloth knot',(0,.02,2.09),(.075,.06,.045),rope,root)
    tails=[]
    for side in (-1,1):
        verts=[];faces=[]
        for row in range(9):
            t=row/8
            for column in range(5):
                across=column/4-.5
                verts.append((side*(.018+.07*t),across*.09*(1-.35*t)+.01,
                    2.09+(.15 if side<0 else .05)*math.sin(t*math.pi)-(.015 if side<0 else .10)*t
                    +.012*math.cos(across*math.pi*4+t*2)))
        for row in range(8):
            for column in range(4):
                a=row*5+column;faces.append((a,a+1,a+6,a+5))
        tail=mesh('Upper shroud tie',verts,faces,cloth,root,subdiv=2)
        solid=tail.modifiers.new('Linen thickness','SOLIDIFY');solid.thickness=.004
        tails.append((tail,side,[v.co.copy() for v in tail.data.vertices]))
    for z,r in ((.75,.294),(.065,.188)):
        curve('Cloth binding',[(r*math.cos(i*math.tau/64),r*.7*math.sin(i*math.tau/64),z+.006*math.sin(i*.5)) for i in range(65)],rope,.018,root)
    thread=curve('Red thread clue',[(-.055,-.08,2.13),(-.08,-.11,2.05),(-.11,-.10,1.95)],red,.008,root)
    head=bpy.data.objects.new('Subtle head acting',None);bpy.context.collection.objects.link(head);head.parent=root;head.location=(0,0,1.5)
    for obj in list(bpy.data.objects):
        if obj.parent==root and obj not in (head,body) and 'binding' not in obj.name:
            obj.parent=head;obj.location.z-=1.5
    face_rest=[v.co.copy() for v in face.data.vertices]
    bpy.ops.object.camera_add(location=(3,-5,2.2));camera=bpy.context.object;camera.name='Story camera';scene.camera=camera
    camera.data.lens=48;camera.data.clip_start=.05
    focus=bpy.data.objects.new('Camera focus',None);bpy.context.collection.objects.link(focus);focus.location=(0,0,1.4)
    camera.data.dof.use_dof=True;camera.data.dof.focus_object=focus;camera.data.dof.aperture_fstop=4.5
    moon=light('Cool moon key','AREA',(-3,1,6),(.43,.62,1),640,4)
    fill=light('Readable face fill','AREA',(1,-4,3),(.42,.65,.7),85,4)
    rim_light=light('Warm cloth edge','AREA',(3,1.5,3),(1,.54,.26),215,3)
    # A gentle low-density volume supplies atmospheric depth.
    fogmat=bpy.data.materials.new('Cemetery atmosphere');fogmat.use_nodes=True
    nodes=fogmat.node_tree.nodes;nodes.clear();out=nodes.new('ShaderNodeOutputMaterial');volume=nodes.new('ShaderNodeVolumePrincipled')
    volume.inputs['Density'].default_value=.004;volume.inputs['Color'].default_value=(.28,.39,.43,1)
    fogmat.node_tree.links.new(volume.outputs['Volume'],out.inputs['Volume'])
    fog=panel('Bounded atmospheric volume',(0,3,3),(18,22,7),fogmat,0)
    state=dict(scene=scene,root=root,body=body,cloth_rest=cloth_rest,tiles=tiles,tails=tails,thread=thread,
        head=head,face=face,face_rest=face_rest,
        camera=camera,focus=focus,lantern=lantern,lamp=lamp,
        blades=blades,background=background,moon=moon,fill=fill,rim_light=rim_light,
        practical=practical,emissive=emissive,pebbles=pebbles,shots=None,knot=Vector((0,.02,2.09)))
    build_mira(state)
    return state


def animate_pocong(state, t, spans):
    scene_index=next((i for i,span in enumerate(spans) if span['start']<=t<span['end']),7)
    reveal_start=spans[2]['start']+1;reveal_end=spans[2]['end']
    lift=smooth((t-reveal_start)/(reveal_end-reveal_start))
    sink=smooth((t-99.6)/(106.4-99.6))
    height=-2.45+2.50*lift-2.55*sink
    bow=smooth((t-92.5)/3.5)*.34
    root=state['root'];root.location=(.012*math.sin(t*.8),.014*math.cos(t*.7),height-bow*.10)
    root.rotation_euler=(.018*math.sin(t*.7),.02*math.sin(t*.45),.035*math.sin(t*.32))
    root.scale=(1+.004*math.sin(t*1.8),1+.006*math.sin(t*1.8),1)
    mouth=0
    for turn in state.get('utterances',[]):
        if turn.get('mouth_envelope') and turn['start']<=t<turn['end']:
            values=turn['mouth_envelope'];mouth=values[min(len(values)-1,int((t-turn['start'])*24))]
    state['head'].rotation_euler=(.018*math.sin(t*.9)+mouth*.009+bow,.014*math.sin(t*.6),.022*math.sin(t*.4))
    for vertex,rest in zip(state['face'].data.vertices,state['face_rest']):
        weight=max(0,min(1,(1.67-rest.z)/.12))
        vertex.co=(rest.x,rest.y,rest.z-.009*mouth*weight)
    for vertex,rest in zip(state['body'].data.vertices,state['cloth_rest']):
        a=math.atan2(rest.y,rest.x);wind=.004*math.sin(t*1.1+a*3+rest.z*5)
        vertex.co=(rest.x+math.cos(a)*wind,rest.y+math.sin(a)*wind,rest.z)
    release=smooth((t-89.2)/2.8)
    for obj,side,verts in state['tails']:
        for vertex,rest in zip(obj.data.vertices,verts):
            factor=max(0,min(1,(rest.x*side-.018)/.07))
            vertex.co=(rest.x+side*factor*.06*release,rest.y+.018*factor*math.sin(t*2+side),rest.z-.11*factor*release)
    # Curve control points are already in body space. Rotating their origin
    # at the feet would swing the entire clue away from the head knot.
    state['thread'].rotation_euler.x=0
    state['thread'].location.z=-1.5-.5*release
    rupture=smooth((t-reveal_start)/(reveal_end-reveal_start))
    settle=1-smooth((t-106.4)/1.7)
    for index,(obj,direction) in enumerate(state['tiles']):
        knock=sum(.022*math.exp(-max(0,t-a)*22) for a in (.10,.49,.88) if t>=a)
        obj.location=(direction*.6*rupture*settle,0,.025*math.sin(t*3)*math.sin(math.pi*rupture)*settle+knock)
        obj.rotation_euler.y=.10*direction*rupture*settle
    for obj,x,y,delay in state['pebbles']:
        hop=0.
        for a in (.10,.49,.88):
            dt=t-a-delay
            if 0<dt<.40:hop=max(hop,.11*.40*dt-dt*dt*1.6+.032*math.sin(dt*26))
        obj.location.z=.035+hop
        obj.location.x=x+hop*.18*math.copysign(1,x or 1)
    for blade,h,phase in state['blades']:
        blade.rotation_euler.y=.04*math.sin(t*1.8+phase)
        blade.rotation_euler.x=.025*math.cos(t*1.3+phase)
    return height


def animate_mira(state, t, spans):
    """Mira walks, retreats, reads, reaches for the thread, kneels and knocks."""
    parts=state['mira']['parts']
    path=[(0.0,3.05,-6.4),(2.0,2.85,-5.3),(4.4,2.55,-3.3),(7.4,1.95,-1.45),
          (9.9,1.42,-.05),(11.2,1.24,.30),(24.9,1.24,.30),(30.4,1.40,-1.02),
          (38.2,1.48,-2.72),(58.7,1.48,-2.72),(62.2,1.46,-2.55),(77.6,1.46,-2.55),
          (82.6,1.30,-.45),(84.4,.95,.34),(86.4,.58,.62),(97.6,.58,.62),
          (104.2,1.06,.50),(110.8,1.00,.60),(112.4,.82,1.02),(113.9,.60,.96),(120.,.60,.96)]
    def path_at(time):
        if time<=path[0][0]:return path[0][1],path[0][2]
        for (ta,xa,ya),(tb,xb,yb) in zip(path,path[1:]):
            if time<=tb:
                u=smooth((time-ta)/(tb-ta))
                return lerp(xa,xb,u),lerp(ya,yb,u)
        return path[-1][1],path[-1][2]
    x,y=path_at(t);dt=.08
    px,py=path_at(t-dt);nx,ny=path_at(t+dt)
    vx,vy=(nx-px)/(2*dt),(ny-py)/(2*dt)
    speed=math.hypot(vx,vy)
    walking=smooth((speed-.08)/.35)
    # Facing: toward travel while walking, otherwise toward the grave or the stone.
    grave_yaw=math.atan2(0.-x,-(0.20-y))
    stone_yaw=math.atan2(0.-x,-(1.45-y))
    walk_yaw=math.atan2(vx,-vy) if speed>.05 else grave_yaw
    def blend_yaw(a,b,u):
        d=(b-a+math.pi)%math.tau-math.pi
        return a+d*u
    base_yaw=grave_yaw
    if t<114.5:base_yaw=blend_yaw(grave_yaw,walk_yaw,walking)
    base_yaw=blend_yaw(base_yaw,stone_yaw,smooth((t-111.6)/1.6))
    kneel=smooth((t-113.2)/1.5)*(1-smooth((t-119.4)/.6))
    tiptoe=smooth((t-85.2)/1.2)*(1-smooth((t-88.4)/1.4))*.045
    lean=.04+ .05*walking + .26*smooth((t-85.2)/1.4)*(1-smooth((t-89.0)/1.5)) + .18*kneel
    root_z=.92+tiptoe-.47*kneel
    front=(math.sin(base_yaw),-math.cos(base_yaw))
    right=(-math.cos(base_yaw),-math.sin(base_yaw))
    def local(dx,dy,dz):
        return (x+right[0]*dx+front[0]*dy,y+right[1]*dx+front[1]*dy,dz)
    # Feet: planted with a step cycle while walking, folded behind when kneeling.
    phase=t*math.tau*1.55
    def foot(side,sign):
        fx0,fy0=x+right[0]*sign*.095,y+right[1]*sign*.095
        if walking>.02:
            dirx,diry=(vx/max(speed,.05),vy/max(speed,.05))
            stride=.15*math.sin(phase+(0. if side=='L' else math.pi))
            lift=.055*max(0.,math.sin(phase+(0. if side=='L' else math.pi)))*walking
            fx0+=dirx*stride*walking;fy0+=diry*stride*walking;fz=.085+lift
        else:fz=.085
        if kneel>0:
            kx=x-front[0]*.34+right[0]*sign*.11;ky=y-front[1]*.34+right[1]*sign*.11
            fx0=lerp(fx0,kx,kneel);fy0=lerp(fy0,ky,kneel);fz=lerp(fz,.075,kneel)
        return (fx0,fy0,fz)
    # Hands: right carries the lantern; left carries the letter and reaches.
    lantern_swing=math.sin(phase)*.045*walking
    right_hand=local(.255+.05*walking, .02+lantern_swing, .97+.015*math.sin(phase*2)*walking)
    left_hand=local(-.15,.16,1.06+.012*math.sin(t*1.4))
    # Letter insert and reading: both hands hold the sheet.
    read=smooth((t-63.4)/1.2)*(1-smooth((t-72.4)/1.2))
    if read>0:
        hold_r=local(.11,.20,1.17);hold_l=local(-.11,.20,1.17)
        right_hand=tuple(lerp(a,b,read) for a,b in zip(right_hand,hold_r))
        left_hand=tuple(lerp(a,b,read) for a,b in zip(left_hand,hold_l))
    # Reach: left hand lifts the letter's edge to the red thread.
    reach=smooth((t-85.4)/1.6)*(1-smooth((t-88.8)/1.2))
    head_world=state['head'].matrix_world
    thread_tip=head_world @ Vector((-.11,-.10,.45))
    if reach>0:
        target=thread_tip+Vector((.16,-.10,-.14))
        left_hand=tuple(lerp(a,b,reach) for a,b in zip(left_hand,target))
    # Dawn: right hand taps the headstone at the three measured knocks.
    knock_times=[max(spans[7]['start'],116.0)+i*.46 for i in range(3)]
    tap=0.
    for k in knock_times:
        d=(t-k)
        if -.10<d<.24:tap=max(tap,math.exp(-((d-.02)/.075)**2))
    dawn_pose=smooth((t-113.4)/1.4)
    if dawn_pose>0:
        stone_hand=(.10,1.29-tap*.07,.80+tap*.03)
        right_hand=tuple(lerp(a,b,dawn_pose) for a,b in zip(right_hand,stone_hand))
        fold_hand=local(-.06,.16,1.10)
        left_hand=tuple(lerp(a,b,dawn_pose) for a,b in zip(left_hand,fold_hand))
    joints,errors=mira_joints((x,y),base_yaw,{'L':left_hand,'R':right_hand},
        {'L':foot('L',-1),'R':foot('R',1)},lean=lean,root_z=root_z)
    nod=.16*smooth((t-64.6)/.9)*(1-smooth((t-72.0)/1.2))+.22*dawn_pose+.05*smooth((t-85.0)/1.5)*(1-smooth((t-89.0)/1.5))
    glance=.06*math.sin(t*.8)+.28*smooth((t-73.2)/1.0)*(1-smooth((t-77.2)/.9))
    head_yaw=base_yaw+glance
    head_dir=Vector((math.sin(head_yaw)*math.sin(nod),-math.cos(head_yaw)*math.sin(nod),math.cos(nod)))
    down=Vector(joints['neck'])-Vector(joints['pelvis'])
    axis=down.normalized() if down.length>1e-4 else Vector((0,0,1))
    pelvis=Vector(joints['pelvis'])
    targets={'pelvis':(pelvis,pelvis+axis*.125),
             'spine':(pelvis+axis*.125,pelvis+axis*.395),
             'chest':(pelvis+axis*.395,Vector(joints['neck'])),
             'neck':(Vector(joints['neck']),Vector(joints['neck'])+head_dir*.119)}
    head_base=Vector(joints['neck'])+head_dir*.119
    targets['head']=(head_base,head_base+head_dir*state['mira']['lengths']['head'])
    forward=Vector((front[0],front[1],0.))
    for side in ('L','R'):
        targets[f'clavicle{side}']=(Vector(joints['chest']),Vector(joints[f'shoulder{side}']))
        targets[f'upper_arm{side}']=(Vector(joints[f'shoulder{side}']),Vector(joints[f'elbow{side}']))
        targets[f'forearm{side}']=(Vector(joints[f'elbow{side}']),Vector(joints[f'hand{side}']))
        targets[f'thigh{side}']=(Vector(joints[f'hip{side}']),Vector(joints[f'knee{side}']))
        targets[f'shin{side}']=(Vector(joints[f'knee{side}']),Vector(joints[f'foot{side}']))
        targets[f'foot{side}']=(Vector(joints[f'foot{side}']),
            Vector(joints[f'foot{side}'])+forward*state['mira']['lengths'][f'foot{side}'])
    pose_character(state['mira']['rig'],targets)
    # Lantern hangs from the right hand; the point light travels with it.
    hand_r=Vector(joints['handR'])
    swing=.05*math.sin(phase)*walking
    lantern_pos=hand_r+Vector((swing*.3,swing*.2,-.40))
    lantern=state['lantern']
    lantern.matrix_world=Matrix.Translation(lantern_pos) @ Matrix.Rotation(swing+.03*math.sin(t*1.1),4,'X')
    state['lamp'].location=lantern_pos+Vector((0,0,.23))
    state['lamp'].data.energy=100+8*math.sin(t*8)+4*math.cos(t*13)
    # Paper orientation: held in the left hand, lifted to camera for the insert.
    paper=parts['paper']
    hand_l=Vector(joints['handL'])
    camera=state['camera']
    center=hand_l+Vector((front[0]*.02,front[1]*.02,.07)) if read<.5 else hand_l+Vector((0,0,.015))
    reach_dir=Vector(thread_tip)-hand_l
    if reach>0:
        center=hand_l+reach_dir*.45
    if read>0:
        look_dir=Vector(state['camera'].matrix_world.translation)
        # Place the held sheet in front of the camera-facing reading angle.
        n_hold=Vector((front[0]*.34,front[1]*.34,.94)).normalized()
        n_read=(look_dir-center).normalized()
        normal=n_hold.lerp(n_read,read).normalized()
    elif reach>0:
        n_hold=Vector((front[0]*.34,front[1]*.34,.94)).normalized()
        to_camera=Vector(state['camera'].matrix_world.translation)-hand_l
        n_reach=to_camera.cross(Vector((0,0,1)))
        n_reach=n_reach.normalized() if n_reach.length>1e-4 else n_hold
        normal=n_hold.lerp(n_reach,reach).normalized()
    else:
        normal=Vector((front[0]*.34,front[1]*.34,.94)).normalized()
    up=Vector((0,0,1.)); up=(up-normal*up.dot(normal))
    if up.length<1e-4:up=Vector((0,1,0))
    up.normalize()
    if read>.5:
        # Keep the letter's top pointing away from the reading camera so the lines read upright.
        to_target=(center-Vector(state['camera'].matrix_world.translation))
        to_target=(to_target-normal*to_target.dot(normal))
        if to_target.length>1e-4:up=to_target.normalized()
    xaxis=up.cross(normal).normalized();yaxis=normal.cross(xaxis)
    basis=Matrix((xaxis,yaxis,normal)).transposed().to_4x4();basis.translation=center
    paper.matrix_world=basis
    fold=smooth((t-114.4)/1.2)
    parts['paper_right'].rotation_euler.y=-math.pi*fold
    return errors


def animate(state, t, spans):
    shots=state['shots'];shot=pick_shot(shots,t)
    spans_scene=next((i for i,span in enumerate(spans) if span['start']<=t<span['end']),7)
    u=max(0.,min(1.,(t-shot['start'])/(shot['end']-shot['start'])))
    ue=smooth(u)
    camera=state['camera']
    camera.location=Vector(shot['cam'][0]).lerp(Vector(shot['cam'][1]),ue)
    look=Vector(shot['look'][0]).lerp(Vector(shot['look'][1]),ue)
    camera.rotation_euler=(look-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.lens=shot['lens']
    state['scene'].view_settings.exposure={'knocks':1.35,'approach':.55,'reach':.35,
        'letter_insert':.35,'aftermath':.25,'thread':.30,'knot_release':.30}.get(shot['name'],0.)
    state['focus'].location=shot['focus']
    camera.data.dof.aperture_fstop=shot['fstop']
    dawn=smooth((t-spans[7]['start'])/(spans[7]['end']-spans[7]['start']))
    # Per-shot motivated light balance; the practical lantern is animated by Mira.
    state['moon'].data.energy=(640-160*dawn)*({'face':.72,'red_thread':.62,'letter_insert':.55,
        'remember':.78,'resolve':.65,'dawn':1.0}.get(shot['name'],1.0))
    state['fill'].data.energy=85+90*dawn+({'face':22,'resolve':26,'remember':24,'letter_insert':30,
        'aftermath':10,'dawn':60}.get(shot['name'],0))
    state['rim_light'].data.energy=215+({'face':90,'red_thread':70,'knot_release':60,'head_bow':50,
        'hands_letter':40,'dawn':30}.get(shot['name'],0))
    state['background'].inputs['Strength'].default_value=.30+.28*dawn
    colour=Vector((.045,.075,.12)).lerp(Vector((.105,.145,.20)),dawn)
    state['background'].inputs['Color'].default_value=(*colour,1)
    animate_pocong(state,t,spans)
    bpy.context.view_layer.update()
    animate_mira(state,t,spans)
    # The porch lamp answers the three dawn knocks on the headstone.
    knock_pulse=0.
    for k in [max(spans[7]['start'],116.0)+i*.46 for i in range(3)]:
        d=t-k
        if -.05<d<.5:knock_pulse=max(knock_pulse,math.exp(-max(0,d)*10)* (1 if d>0 else 1))
    state['practical'].data.energy=45+dawn*55+knock_pulse*45
    state['emissive'].node_tree.nodes.get('Principled BSDF').inputs['Emission Strength'].default_value=3+knock_pulse*2.2
    bpy.context.view_layer.update()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--folder',required=True)
    parser.add_argument('--width',type=int,default=1080);parser.add_argument('--height',type=int,default=1920)
    parser.add_argument('--fps',type=int,default=24);parser.add_argument('--preview',type=float)
    parser.add_argument('--previews',type=float,nargs='+')
    parser.add_argument('--start-chunk',type=int,default=0);parser.add_argument('--end-chunk',type=int,default=24)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    folder=Path(args.folder).resolve();timing=json.loads((folder/'timing.json').read_text());spans=timing['scenes']
    state=build_scene(args.width,args.height,args.fps)
    state['shots']=build_shots(spans)
    state['utterances']=timing.get('utterances',[])
    if args.preview is not None or args.previews:
        for moment in (args.previews or [args.preview]):
            animate(state,moment,spans)
            render_still(state['scene'],folder/f'preview-{moment:05.1f}.png')
        return
    chunks=folder/'render_chunks';frames=folder/'render_frames';chunks.mkdir(exist_ok=True);frames.mkdir(exist_ok=True)
    source=hashlib.sha256(Path(__file__).read_bytes()+(HERE/'blender_worker.py').read_bytes()+(folder/'timing.json').read_bytes()).hexdigest()
    manifest=folder/'render-source.json'
    identity=dict(source=source,width=args.width,height=args.height,fps=args.fps,duration_seconds=120,engine=state['scene'].render.engine,
        assets=json.loads((HERE/'assets/makehuman/provenance.json').read_text()))
    if manifest.exists() and json.loads(manifest.read_text())!=identity:raise RuntimeError('Render source changed; use a new film workspace.')
    manifest.write_text(json.dumps(identity,indent=2))
    per_chunk=args.fps*5
    for chunk in range(args.start_chunk,min(24,args.end_chunk)):
        target=chunks/f'{chunk:03}.mp4'
        if target.exists():
            count=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_entries','stream=nb_read_frames','-of','json',str(target)]))['streams'][0]['nb_read_frames']
            if int(count)==per_chunk:continue
            raise RuntimeError('A cached 3D chunk has an invalid frame count.')
        for index in range(per_chunk):
            global_frame=chunk*per_chunk+index;t=global_frame/args.fps
            path=frames/f'{index:06}.png'
            animate(state,t,spans);render_still(state['scene'],path)
            if index%24==0:print('RENDER',round(t,3),'seconds',flush=True)
        temporary=target.with_suffix('.part.mp4')
        subprocess.run(['ffmpeg','-v','error','-y','-framerate',str(args.fps),'-i',str(frames/'%06d.png'),
            '-frames:v',str(per_chunk),'-c:v','libx264','-crf','16','-preset','fast','-threads','2','-pix_fmt','yuv420p',str(temporary)],check=True)
        temporary.replace(target)
        # Only these task-owned transient PNGs are reclaimed after encoding.
        for index in range(per_chunk):(frames/f'{index:06}.png').unlink()
        (folder/'render-progress.json').write_text(json.dumps(dict(completed_chunks=chunk+1,total_chunks=24,seconds=(chunk+1)*5)))
        print('CHUNK_COMPLETE',chunk+1,'/24',flush=True)


if __name__=='__main__':main()
