"""Render the requested original pocong film with actual animated 3D geometry."""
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
from mathutils import Vector
from mathutils.noise import noise_vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from blender_worker import material, mesh, surface, curve, panel


def smooth(value):
    value = max(0., min(1., value))
    return value * value * (3 - 2 * value)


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


def father_head(mat, parent):
    """Use the CC0 authored human topology, not assembled facial primitives."""
    assets=HERE/'assets/makehuman'
    for record in json.loads((assets/'provenance.json').read_text())['assets']:
        if hashlib.sha256((assets/record['url'].rsplit('/',1)[1]).read_bytes()).hexdigest()!=record['sha256']:
            raise RuntimeError('Authored face asset changed after provenance verification.')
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
    background.inputs['Strength'].default_value=.22
    cloth=material('Ivory linen','#d6d4c3',True);cloth.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.88
    rope=material('Twisted burial cloth','#b9b9aa',True)
    skin=material('Quiet grey skin','#77796b',True);dark=material('Deep eye shadows','#11171a')
    skin.node_tree.nodes.get('Principled BSDF').inputs['Subsurface Weight'].default_value=.07
    eye=material('Wet charcoal eyes','#13171a');eye.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.14
    soil=material('Fresh damp earth','#322b22',True);grass=material('Moonlit grass','#263c32',True)
    stone=material('Weathered limestone','#69716c',True);bark=material('Rough old wood','#322e28',True)
    red=material('Faded red wool','#7f2f2d',True);ink=material('Carved dark lettering','#202927')
    paper_mat=material('Old cream paper','#d8caa0',True)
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
    for index in range(85):
        x=rng.uniform(-.9,.9);y=rng.uniform(-1.48,1.48)
        if abs(x)<.5 and abs(y)<1.1:continue
        radius=rng.uniform(.015,.055)
        sphere('Scattered grave stones',(x,y,.035),(radius,radius*.8,radius*.65),stone)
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
    # The warm porch light is a physical object seen in the final shot.
    house=material('Distant plaster','#656355');panel('House in distance',(-1,12,1.1),(3.4,1,2.2),house,.05)
    roof=material('Aged clay roof','#52372d',True)
    mesh('Village house pitched roof',[(-3,11.25,2.2),(1,11.25,2.2),(-1,11.25,3.1),(-3,12.8,2.2),(1,12.8,2.2),(-1,12.8,3.1)],[(0,2,5,3),(2,1,4,5),(0,1,2),(3,5,4)],roof,subdiv=0)
    for x in (-2.7,.7):panel('Porch wooden post',(x,11.0,1.0),(.11,.11,2.0),bark,.02)
    panel('Porch beam',(-1,11.0,2.03),(3.7,.14,.16),bark,.02)
    emissive=material('Warm lamp glass','#ffbd63');shader=emissive.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Emission Color'].default_value=(1,.38,.08,1);shader.inputs['Emission Strength'].default_value=3
    panel('Porch window',(-.9,11.45,1.2),(.42,.05,.65),emissive,.02)
    practical=light('Porch lamp','POINT',(-.9,11.1,1.5),(1,.48,.16),45)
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
    thread=curve('Red thread clue',[(-.055,-.08,2.13),(-.08,-.11,2.05),(-.11,-.1,1.95)],red,.008,root)
    head=bpy.data.objects.new('Subtle head acting',None);bpy.context.collection.objects.link(head);head.parent=root;head.location=(0,0,1.5)
    for obj in list(bpy.data.objects):
        if obj.parent==root and obj not in (head,body) and 'binding' not in obj.name:
            obj.parent=head;obj.location.z-=1.5
    face_rest=[v.co.copy() for v in face.data.vertices]
    # A camera-side letter keeps the story in Mira's point of view.
    bpy.ops.object.camera_add(location=(3,-5,2.2));camera=bpy.context.object;camera.name='Story camera';scene.camera=camera
    camera.data.lens=48;camera.data.clip_start=.05
    focus=bpy.data.objects.new('Camera focus',None);bpy.context.collection.objects.link(focus);focus.location=(0,0,1.4)
    camera.data.dof.use_dof=True;camera.data.dof.focus_object=focus;camera.data.dof.aperture_fstop=4.5
    letter=panel('Mira letter',(0,0,0),(.30,.20,.003),paper_mat,.003);letter.parent=camera
    letter_text=text('Father letter','Kalau kamu pulang,\nlampu teras tetap\nBapak nyalakan.',(0,-.17,-1.094),.019,ink,rotation=(0,0,0),parent=camera)
    letter_text.data.align_y='CENTER'
    letter_text.data.extrude=0;letter_text.data.bevel_depth=0;letter_text.visible_shadow=False
    moon=light('Cool moon key','AREA',(-3,1,6),(.43,.62,1),450,4)
    fill=light('Readable face fill','AREA',(1,-4,3),(.42,.65,.7),50,4)
    rim_light=light('Warm cloth edge','AREA',(3,1.5,3),(1,.54,.26),160,3)
    # A gentle low-density volume supplies atmospheric depth.
    fogmat=bpy.data.materials.new('Cemetery atmosphere');fogmat.use_nodes=True
    nodes=fogmat.node_tree.nodes;nodes.clear();out=nodes.new('ShaderNodeOutputMaterial');volume=nodes.new('ShaderNodeVolumePrincipled')
    volume.inputs['Density'].default_value=.004;volume.inputs['Color'].default_value=(.28,.39,.43,1)
    fogmat.node_tree.links.new(volume.outputs['Volume'],out.inputs['Volume'])
    fog=panel('Bounded atmospheric volume',(0,3,3),(18,22,7),fogmat,0)
    return dict(scene=scene,root=root,body=body,cloth_rest=cloth_rest,tiles=tiles,tails=tails,thread=thread,
        head=head,face=face,face_rest=face_rest,
        camera=camera,focus=focus,letter=letter,letter_text=letter_text,lantern=lantern,lamp=lamp,
        blades=blades,background=background,moon=moon,fill=fill,rim_light=rim_light)


def animate(state, t, spans):
    scene_index=next((i for i,span in enumerate(spans) if span['start']<=t<span['end']),7)
    span=spans[scene_index];u=(t-span['start'])/(span['end']-span['start']);ease=smooth(u)
    # Reveal and return follow the measured spoken story rather than wall-clock guesses.
    reveal_start=spans[2]['start']+1;reveal_end=spans[2]['end']
    lift=smooth((t-reveal_start)/(reveal_end-reveal_start))
    retreat=smooth((t-spans[6]['start'])/(spans[6]['end']-spans[6]['start']))
    height=-2.45+2.48*lift-2.65*retreat
    root=state['root'];root.location=(.012*math.sin(t*.8),.014*math.cos(t*.7),height)
    root.rotation_euler=(.018*math.sin(t*.7),.02*math.sin(t*.45),.035*math.sin(t*.32))
    root.scale=(1+.004*math.sin(t*1.8),1+.006*math.sin(t*1.8),1)
    mouth=0
    for turn in state.get('utterances',[]):
        if turn.get('mouth_envelope') and turn['start']<=t<turn['end']:
            values=turn['mouth_envelope'];mouth=values[min(len(values)-1,int((t-turn['start'])*24))]
    bow=.08*smooth((t-spans[5]['end']+4)/3)
    state['head'].rotation_euler=(.018*math.sin(t*.9)+mouth*.009+bow,.014*math.sin(t*.6),.022*math.sin(t*.4))
    for vertex,rest in zip(state['face'].data.vertices,state['face_rest']):
        weight=max(0,min(1,(1.67-rest.z)/.12))
        vertex.co=(rest.x,rest.y,rest.z-.009*mouth*weight)
    for vertex,rest in zip(state['body'].data.vertices,state['cloth_rest']):
        a=math.atan2(rest.y,rest.x);wind=.004*math.sin(t*1.1+a*3+rest.z*5)
        vertex.co=(rest.x+math.cos(a)*wind,rest.y+math.sin(a)*wind,rest.z)
    release=smooth((t-state.get('knot_release_time',spans[5]['start']+11))/3)
    for obj,side,verts in state['tails']:
        for vertex,rest in zip(obj.data.vertices,verts):
            factor=max(0,min(1,(rest.x*side-.018)/.07))
            vertex.co=(rest.x+side*factor*.06*release,rest.y+.018*factor*math.sin(t*2+side),rest.z-.11*factor*release)
    # Curve control points are already in body space. Rotating their origin
    # at the feet would swing the entire clue away from the head knot.
    state['thread'].rotation_euler.x=0
    state['thread'].location.z=-1.5-.5*release
    rupture=smooth((t-reveal_start)/(reveal_end-reveal_start))
    settle=1-retreat
    for obj,direction in state['tiles']:
        knock=sum(.025*math.exp(-max(0,t-a)*22) for a in (.1,.49,.88) if t>=a)
        obj.location=(direction*.6*rupture*settle,0,.025*math.sin(t*3)*math.sin(math.pi*rupture)*settle+knock)
        obj.rotation_euler.y=.10*direction*rupture*settle
    for blade,h,phase in state['blades']:
        blade.rotation_euler.y=.04*math.sin(t*1.8+phase)
        blade.rotation_euler.x=.025*math.cos(t*1.3+phase)
    # Motivated shot changes cover the location, grave movement, reveal, letter and resolution.
    positions=[((2.6,-5.2,2.2),(1.8,-4.4,1.7),(0,0,.3),42),
               ((1.35,-3.7,1.5),(.85,-3.05,1.3),(0,.65,.5),48),
               ((1.9,-3.1,1.2),(1.2,-2.6,1.6),(0,0,1.0),42),
               ((.75,-2.0,1.85),(.4,-1.7,1.88),(0,0,1.78),58),
               ((.65,-2.4,1.7),(.5,-2.2,1.72),(0,0,1.45),48),
               ((.7,-1.75,2.1),(.4,-1.5,2.0),(0,0,1.95),58),
               ((1.7,-3.0,1.8),(2.1,-3.7,1.9),(0,0,.75),45),
               ((1.1,-2.5,1.35),(.2,-3.2,1.75),(-.15,3.8,1.0),43)]
    start,end,target,lens=positions[scene_index]
    camera=state['camera'];camera.location=Vector(start).lerp(Vector(end),ease)
    if scene_index==2:target=(0,0,max(.15,min(1.3,height+1.65)))
    if scene_index==3:target=(0,0,height+1.8)
    camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.lens=lens;state['focus'].location=target
    camera.data.dof.aperture_fstop=14 if scene_index in (4,5) else 4.5
    show_letter=scene_index in (4,5)
    state['letter'].hide_render=not show_letter;state['letter_text'].hide_render=not show_letter
    reach=smooth((t-spans[5]['start']-3)/5)*(1-smooth((t-spans[5]['end']+2)/2)) if scene_index==5 else 0
    state['letter'].rotation_euler.z=.025*math.sin(t*1.3)*(1-reach)
    state['letter_text'].rotation_euler.z=state['letter'].rotation_euler.z
    bpy.context.view_layer.update()
    # Place one physical paper corner at the knot. Moving the entire sheet
    # straight toward the camera target would intersect the father's forehead.
    knot_world=state['head'].matrix_world @ Vector((-.055,-.08,.63))
    corner_local=camera.matrix_world.inverted() @ knot_world
    target_center=corner_local-Vector((.15,-.10,0))
    center=Vector((0,-.18,-1.1)).lerp(target_center,reach)
    state['letter'].location=center
    state['letter_text'].location=center+Vector((0,.01,.006))
    state['lamp'].data.energy=105+8*math.sin(t*8)+4*math.cos(t*13)
    dawn=smooth((t-spans[7]['start'])/(spans[7]['end']-spans[7]['start']))
    state['background'].inputs['Strength'].default_value=.22+.28*dawn
    state['moon'].data.energy=450-100*dawn
    state['fill'].data.energy=50+80*dawn


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--folder',required=True)
    parser.add_argument('--width',type=int,default=1080);parser.add_argument('--height',type=int,default=1920)
    parser.add_argument('--fps',type=int,default=24);parser.add_argument('--preview',type=float)
    parser.add_argument('--previews',type=float,nargs='+')
    parser.add_argument('--start-chunk',type=int,default=0);parser.add_argument('--end-chunk',type=int,default=24)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    folder=Path(args.folder).resolve();timing=json.loads((folder/'timing.json').read_text());spans=timing['scenes']
    state=build_scene(args.width,args.height,args.fps)
    state['utterances']=timing.get('utterances',[])
    state['knot_release_time']=next((c['start'] for c in timing.get('captions',[]) if c['text'].startswith('Simpul di')),spans[5]['start']+11)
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
