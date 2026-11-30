"""Blender subprocess. Authored subdivision meshes, armature rigs and real lighting.

Run only with Blender's Python. It does not import application credentials or jobs.
Asset profiles are original, versioned source assets, not debug primitives.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector, Quaternion

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from motion3d import sample_action, smooth, mix  # noqa: E402

BIBLE = json.loads((HERE / 'assets/studio.json').read_text())


def material(name, color, cloth=False):
    mat = bpy.data.materials.new(name)
    rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
    mat.diffuse_color = (*linear,1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    shader = nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = mat.diffuse_color
    shader.inputs['Roughness'].default_value = .78
    if cloth:
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 95
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = .12
        bump.inputs['Distance'].default_value = .015
        mat.node_tree.links.new(noise.outputs['Fac'], bump.inputs['Height'])
        mat.node_tree.links.new(bump.outputs['Normal'], shader.inputs['Normal'])
    return mat


def mesh(name, verts, faces, mat, parent=None, subdiv=1):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.parent = parent
    for polygon in data.polygons:
        polygon.use_smooth = True
    if subdiv:
        modifier = obj.modifiers.new('Authored surface smoothing', 'SUBSURF')
        modifier.levels = subdiv
    return obj


def surface(name, profile, mat, *, center=(0, 0, 0), parent=None, segments=24, subdiv=1):
    verts = []
    for z, rx, ry in profile:
        for n in range(segments):
            angle = n * math.tau / segments
            verts.append((center[0] + rx * math.cos(angle), center[1] + ry * math.sin(angle), center[2] + z))
    faces = []
    for row in range(len(profile) - 1):
        for n in range(segments):
            a, b = row * segments + n, row * segments + (n + 1) % segments
            faces.append((a, b, b + segments, a + segments))
    faces.extend([tuple(reversed(range(segments))), tuple((len(profile) - 1) * segments + n for n in range(segments))])
    return mesh(name, verts, faces, mat, parent, subdiv)


def curve(name, coords, mat, radius=.025, parent=None):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    data.bevel_depth = radius
    data.bevel_resolution = 3
    spline = data.splines.new('BEZIER')
    spline.bezier_points.add(len(coords) - 1)
    for point, value in zip(spline.bezier_points, coords):
        point.co = value
        point.handle_left_type = point.handle_right_type = 'AUTO'
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.parent = parent
    return obj


def panel(name, center, size, mat, bevel=.08):
    x, y, z = center
    a, b, c = [value / 2 for value in size]
    verts = [(x + i * a, y + j * b, z + k * c) for i, j, k in
             [(-1,-1,-1),(-1,-1,1),(-1,1,-1),(-1,1,1),(1,-1,-1),(1,-1,1),(1,1,-1),(1,1,1)]]
    obj = mesh(name, verts, [(0,4,6,2),(1,3,7,5),(0,1,5,4),(2,6,7,3),(0,2,3,1),(4,5,7,6)], mat, subdiv=0)
    if bevel:
        mod = obj.modifiers.new('Soft architectural edges', 'BEVEL')
        mod.width = bevel
        mod.segments = 3
        obj.modifiers.new('Weighted normals', 'WEIGHTED_NORMAL')
    return obj


class Character:
    def __init__(self, name, spec, helper=False):
        self.name = name
        self.scale = 1.15 if helper else 1.
        skin = material(name + ' warm skin', spec['colors'][0])
        shirt = material(name + ' cotton', spec['colors'][1], True)
        pants = material(name + ' indigo twill', spec['colors'][2], True)
        hair = material(name + ' espresso hair', '#302738')
        white = material(name + ' ivory', '#fff3df')
        sole = material(name + ' rubber', '#e9d6b9')
        iris = material(name + ' iris', '#604c3c')
        self.ink = material(name + ' expression', '#342b39')
        blush = material(name + ' cheek', '#e7a080')
        s = self.scale
        rest = sample_action('idle', 0)['actors']['c1']['joints']
        rest = {key: tuple(value * s for value in point) for key, point in rest.items()}
        bone_pairs = {'spine': ('pelvis','chest'), 'neck': ('chest','neck'), 'head': ('neck','head')}
        for side in ('L','R'):
            bone_pairs.update({f'upper_arm{side}': (f'shoulder{side}', f'elbow{side}'),
                               f'forearm{side}': (f'elbow{side}',f'hand{side}'),
                               f'thigh{side}': (f'hip{side}',f'knee{side}'),
                               f'shin{side}': (f'knee{side}',f'foot{side}'),
                               f'foot{side}': (f'foot{side}',f'toe{side}')})
        data = bpy.data.armatures.new(name + ' skeleton')
        self.rig = bpy.data.objects.new(name + ' rig', data)
        bpy.context.collection.objects.link(self.rig)
        bpy.context.view_layer.objects.active = self.rig
        self.rig.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        for bone_name, (a,b) in bone_pairs.items():
            bone = data.edit_bones.new(bone_name)
            bone.head, bone.tail = rest[a], rest[b]
        bpy.ops.object.mode_set(mode='OBJECT')
        self.rig.select_set(False)
        self.pairs = bone_pairs
        self.rest = rest
        self.bound = []

        def bind(obj, bone):
            group = obj.vertex_groups.new(name=bone)
            group.add(list(range(len(obj.data.vertices))), 1., 'REPLACE')
            mod = obj.modifiers.new('Character armature', 'ARMATURE')
            mod.object = self.rig
            # Deform before subdivision so joints remain smoothly covered.
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_move_up(modifier=mod.name)
            obj['asset_bible'] = BIBLE['id']
            self.bound.append(obj)
            return obj
        self.bind = bind
        root_z = rest['pelvis'][2]
        profile = [(0,.18,.15),(.05,.23,.17),(.20,.26,.18),(.42,.30,.18),(.53,.26,.16),(.56,.19,.13)]
        torso = surface(name + ' tailored shirt', [(root_z+z*s,rx*s,ry*s) for z,rx,ry in profile], shirt)
        bind(torso, 'spine')
        neck_z = rest['neck'][2]
        bind(surface(name + ' neck', [(neck_z-.17*s,.12*s,.11*s),(neck_z+.10*s,.12*s,.11*s)],skin), 'head')
        head_center = rest['head']
        kind = 'helper' if helper else 'child'
        head_profile = BIBLE['characters'][kind]['head']
        bind(surface(name + ' sculpted face', [(z*s,rx*s,ry*s) for z,rx,ry in head_profile],skin,center=head_center,subdiv=2), 'head')
        hx,hy,hz = head_center
        # Sculpted hair cap and three swept locks, consistent across every shot.
        cap = [(0.10,.38,.30),(.25,.35,.30),(.39,.24,.23),(.48,.06,.07),(.49,.01,.01)]
        bind(surface(name + ' hair cap', [(hz+z*s,rx*s,ry*s) for z,rx,ry in cap],hair), 'head')
        for index in range(3):
            xx = hx + (-.23 + index*.15)*s
            profile = [(-.18,.015,.02),(-.06,.065,.04),(.12,.10,.07),(.24,.025,.025)]
            bind(surface(name + f' swept fringe {index}', [(z*s,rx*s,ry*s) for z,rx,ry in profile],hair,
                         center=(xx,-.26*s,hz+.14*s),subdiv=2), 'head')
        # Eye whites, irises and highlights are small detailed mesh surfaces.
        self.eye_objects = []
        for sign in (-1,1):
            ex = hx + sign*.145*s
            ey = -.285*s
            for label,rx,ry,rz,yy,zz,mat in [('sclera',.089,.035,.108,ey,hz+.015*s,white),
                    ('iris',.045,.020,.066,ey-.030*s,hz+.006*s,iris),
                    ('pupil',.023,.013,.044,ey-.047*s,hz+.006*s,self.ink),
                    ('glint',.013,.009,.018,ey-.059*s,hz+.034*s,white)]:
                obj = surface(name+f' {sign} {label}',[(-rz,.001,.001),(-rz*.7,rx*.7,ry*.7),(0,rx,ry),(rz*.7,rx*.7,ry*.7),(rz,.001,.001)],mat,center=(ex,yy,zz),subdiv=1)
                bind(obj,'head')
                self.eye_objects.append(obj)
            bind(surface(name+' cheek', [(-.045,.01,.01),(0,.066,.012),(.045,.01,.01)],blush,
                         center=(hx+sign*.25*s,-.263*s,hz-.12*s)), 'head')
            bind(surface(name+' ear',[(-.09,.03,.04),(0,.065,.055),(.09,.03,.04)],skin,
                         center=(hx+sign*.37*s,0,hz-.025*s)), 'head')
        bind(surface(name+' nose',[(-.065,.02,.025),(0,.055,.06),(.045,.025,.025)],skin,
                     center=(hx,-.31*s,hz-.07*s)), 'head')
        for side in ('L','R'):
            for bone_name, mat, start, middle, end in [
                (f'upper_arm{side}',shirt,.135,.125,.10),
                (f'forearm{side}',skin,.105,.09,.066),
                (f'thigh{side}',pants,.145,.14,.11),
                (f'shin{side}',pants,.108,.09,.071)]:
                a,b = (Vector(rest[key]) for key in bone_pairs[bone_name])
                dist = (b-a).length
                obj = surface(name+' '+bone_name,[(-.055*s,start*s,start*s),(.07*s,start*s,start*s),
                        (dist*.55,middle*s,middle*s),(dist+.04*s,end*s,end*s)], mat)
                direction = b-a
                rotation = Vector((0,0,1)).rotation_difference(direction)
                for v in obj.data.vertices:
                    v.co = rotation @ v.co + a
                bind(obj,bone_name)
            hand = rest[f'hand{side}']
            bind(surface(name+' palm '+side,[(-.10,.035,.04),(0,.07,.055),(.09,.055,.035),(.12,.01,.01)],skin,center=hand),f'forearm{side}')
            foot = rest[f'foot{side}']
            shoe = surface(name+' stitched canvas shoe '+side,[(-.065,.09,.16),(-.04,.115,.205),(.035,.11,.20),(.10,.075,.11)],shirt,center=(foot[0],foot[1]-.055,foot[2]))
            bind(shoe,f'foot{side}')
            bind(surface(name+' cream outsole '+side,[(-.08,.10,.185),(-.065,.12,.21),(-.035,.12,.21)],sole,center=(foot[0],foot[1]-.055,foot[2])),f'foot{side}')
        self.face_curves = []
        self.skin, self.shirt = skin,shirt
        self.visible = True

    def update(self, state):
        joints = state['joints']
        for bone_name,(a,b) in self.pairs.items():
            pose = self.rig.pose.bones[bone_name]
            head,tail = Vector(joints[a]),Vector(joints[b])
            # Rest bones have authored orientation; map their local Y to target.
            direction = tail-head
            rotation = Vector((0,1,0)).rotation_difference(direction)
            if bone_name in {'spine','neck','head'}:
                rotation = Quaternion(direction.normalized(), state.get('face',0.)) @ rotation
            from mathutils import Matrix
            transform = rotation.to_matrix().to_4x4()
            ratio=direction.length/self.rig.data.bones[bone_name].length
            for row in range(3):transform[row][1]*=ratio
            transform.translation = head
            pose.matrix = transform
        bpy.context.view_layer.update()
        state['rig_endpoint_error']=max(max((self.rig.pose.bones[name].head-Vector(joints[a])).length,(self.rig.pose.bones[name].tail-Vector(joints[b])).length) for name,(a,b) in self.pairs.items())
        state['rig_foot_directions']={side:list(self.rig.pose.bones[f'foot{side}'].tail-self.rig.pose.bones[f'foot{side}'].head) for side in ('L','R')}
        for obj in self.face_curves:
            bpy.data.objects.remove(obj,do_unlink=True)
        self.face_curves.clear()
        hx,hy,hz = joints['head']
        s = state['scale']
        emotion = state['emotion']
        # Continuous brows and mouth shape, same controller for all identities.
        for sign in (-1,1):
            ex = hx+sign*.145*s
            points=[(ex-.075*s,hy-.31*s,hz+.17*s+sign*emotion*.035*s),
                    (ex,hy-.33*s,hz+.19*s+abs(emotion)*.02*s),
                    (ex+.075*s,hy-.31*s,hz+.17*s-sign*emotion*.035*s)]
            self.face_curves.append(curve(self.name+' expressive brow',self.face_points(points,joints['head'],state.get('face',0.)),self.ink,.018*s))
        smile = -.07*emotion
        points=[(hx-.13*s,hy-.29*s,hz-.20*s+smile*s),
                (hx,hy-.32*s,hz-.21*s-smile*s),
                (hx+.13*s,hy-.29*s,hz-.20*s+smile*s)]
        self.face_curves.append(curve(self.name+' expressive mouth',self.face_points(points,joints['head'],state.get('face',0.)),self.ink,.018*s))
        blink = max(0.,1-abs((state['time']%3.7)-3.45)/.09)
        # Eye meshes are deformed with head; eyelids are controlled in local mesh space.
        for obj in self.eye_objects:
            obj.hide_render = blink > .8

    @staticmethod
    def face_points(points,center,yaw):
        result=[]
        for x,y,z in points:
            dx,dy=x-center[0],y-center[1]
            result.append((center[0]+dx*math.cos(yaw)-dy*math.sin(yaw),center[1]+dx*math.sin(yaw)+dy*math.cos(yaw),z))
        return result

    def show(self, value):
        for obj in self.bound + self.face_curves:
            obj.hide_render = not value
        self.visible = value


class Bicycle:
    def __init__(self):
        self.root = bpy.data.objects.new('Persistent bicycle',None)
        bpy.context.collection.objects.link(self.root)
        self.red = material('Bicycle vermilion enamel','#c75b49')
        metal = material('Bicycle brushed steel','#cbd4ce')
        rubber = material('Bicycle charcoal rubber','#313947')
        cream = material('Bicycle cream tires','#eadcc3')
        self.wheels=[]
        for x in (-.76,.76):
            hub = bpy.data.objects.new('Wheel axle',None)
            bpy.context.collection.objects.link(hub)
            hub.parent=self.root
            hub.location=(x,0,.46)
            self.wheels.append(hub)
            for r,mat,thick in ((.422,rubber,.038),(.399,cream,.020),(.37,metal,.013)):
                coords=[(r*math.cos(n*math.tau/64),0,r*math.sin(n*math.tau/64)) for n in range(65)]
                curve('Wheel rim',coords,mat,thick,hub)
            for n in range(16):
                a=n*math.tau/16
                curve('Steel spoke',[(0,0,0),(.37*math.cos(a),0,.37*math.sin(a))],metal,.007,hub)
        back=(-.76,0,.46); front=(.76,0,.46); crank=(0,0,.62); seat=(-.18,0,1.20); handle=(.61,0,1.48)
        for a,b in ((back,crank),(crank,seat),(seat,back),(seat,handle),(handle,crank),(handle,front)):
            curve('Enamel frame tube',[a,b],self.red,.039,self.root)
        saddle=surface('Leather saddle',[(-.04,.12,.13),(0,.19,.15),(.035,.16,.14)],rubber,center=seat,parent=self.root)
        curve('Handlebar',[handle,(.61,-.20,1.48)],metal,.026,self.root)
        curve('Handlebar',[handle,(.61,.20,1.48)],metal,.026,self.root)
        self.crank = bpy.data.objects.new('Pedal crank',None)
        bpy.context.collection.objects.link(self.crank)
        self.crank.parent=self.root
        self.crank.location=crank
        curve('Crank arms',[(-.15,.18,0),(0,0,0),(.15,-.18,0)],metal,.022,self.crank)
        for sign in (-1,1):
            curve('Pedal platform',[(sign*.15,sign*-.18-.065,0),(sign*.15,sign*-.18+.065,0)],rubber,.028,self.crank)
    def update(self,state):
        self.root.location=(state['x'],state['y'],0)
        self.root.rotation_euler[0]=state['tilt']*1.25
        # Ground-safe lean about wheel contact; supports the fallen prop on its side.
        self.root.location.z=.038*(1-math.cos(state['tilt']*1.25))
        for obj in self.wheels: obj.rotation_euler[1]=state['wheel_angle']
        self.crank.rotation_euler[1]=-state['crank_angle']


def environment(kind="street"):
    palette=BIBLE['palette']
    ground=material('Sandstone path',palette['road'],True)
    plaster=material('Warm limewash',palette['plaster'],True)
    roof=material('Terracotta',palette['roof'],True)
    leaves=material('Jade canopy',palette['foliage'])
    darkleaves=material('Canopy shadow','#2e625d')
    wood=material('Oiled teak','#80624b',True)
    window=material('Blue green shutters','#517b7b')
    curb=material('Garden stone','#dcd3b4')
    panel('Continuous road',(0,0,-.09),(80,6,.16),ground)
    panel('Garden strip',(0,4,-.08),(80,3,.15),leaves)
    for x in range(-22,25,2):
        panel('Curb stone',(x,2.7,.06),(1.94,.30,.20),curb,.045)
    for x in range(-16,22,5):
        if kind != 'park':
            panel('Village cottage',(x,6,1.65),(3.9,2.5,3.3),plaster,.12)
            # Pitched roof, timber porch, shutters, sill, lintel, doorstep.
            mesh('Pitched clay roof',[(x-2.2,4.5,3.25),(x+2.2,4.5,3.25),(x,4.5,4.35),
                  (x-2.2,7.5,3.25),(x+2.2,7.5,3.25),(x,7.5,4.35)],
                 [(0,1,2),(3,5,4),(0,3,4,1),(0,2,5,3),(1,4,5,2)],roof,subdiv=0)
            for wx in (x-1.05,x+1.05):
                panel('Window recess',(wx,4.72,1.95),(.72,.12,1.05),wood,.02)
                panel('Shutter',(wx,4.63,1.95),(.61,.08,.92),window,.02)
                for z in (1.65,1.85,2.05,2.25):
                    panel('Shutter louvre',(wx,4.57,z),(.59,.06,.035),curb,.008)
                panel('Stone window sill',(wx,4.52,1.39),(.89,.34,.11),curb,.025)
            panel('Front door',(x,4.70,1.12),(.70,.16,2.15),wood,.03)
            panel('Front doorstep',(x,4.35,.10),(1.2,.8,.20),curb,.04)
        for tx in (x-2.4,):
            surface('Tapered tree trunk',[(0,.20,.19),(1.5,.14,.13),(2.8,.07,.06)],wood,center=(tx,3.7,0))
            for n in range(4):
                angle=n*2.4
                cx,cy=tx+.38*math.sin(angle),3.7+.35*math.cos(angle)
                surface('Authored leafy canopy',[(-.8,.05,.05),(-.55,.68,.60),(-.1,.92,.74),(.4,.70,.65),(.85,.05,.05)],
                        leaves if n%2 else darkleaves,center=(cx,cy,2.9+n*.28),subdiv=2)
    if kind=='park':
        for x in (-4,2,8):
            panel('Park bench seat',(x,3.5,.65),(1.7,.55,.12),wood,.05)
            panel('Park bench back',(x,3.8,1.0),(1.7,.10,.65),wood,.04)
            for side in (-.6,.6):
                panel('Bench support',(x+side,3.5,.30),(.14,.42,.60),wood,.02)
    # Foreground flowers and leaves provide a separate depth layer.
    for n in range(42):
        x=-20+n*.95
        curve('Meadow blade',[(x,-3.1,0),(x+.08,-3.1,.26),(x+.2,-3.1,.39)],leaves,.025)
    world=bpy.data.worlds.new('Afternoon atmosphere')
    bpy.context.scene.world=world
    world.use_nodes=True
    world.node_tree.nodes['Background'].inputs[0].default_value=(.57,.74,.80,1)
    world.node_tree.nodes['Background'].inputs[1].default_value=.45
    for name,location,power,size,color in [('Warm afternoon key',(-4,-5,9),1500,7,(1,.83,.64)),
                                           ('Soft sky fill',(4,-1,6),500,6,(.67,.84,1))]:
        data=bpy.data.lights.new(name,'AREA'); data.energy=power;data.shape='DISK';data.size=size;data.color=color
        light=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(light);light.location=location
        light.rotation_euler=(Vector((0,0,1))-light.location).to_track_quat('-Z','Y').to_euler()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--job');parser.add_argument('--check',action='store_true')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if args.check:
        assert BIBLE['policy']['visual_review_required']
        print('CLIPFORGE_BLENDER_READY '+bpy.app.version_string)
        return
    job=json.loads(Path(args.job).read_text())
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    scene=bpy.context.scene
    scene.render.engine=job.get('engine','CYCLES')
    if scene.render.engine=='CYCLES':
        scene.cycles.samples=job.get('samples',12)
        scene.cycles.use_denoising=job.get('denoise',True)
        scene.render.use_persistent_data=True
        scene.cycles.device='CPU'
        if job.get('device','AUTO') != 'CPU':
            prefs=bpy.context.preferences.addons['cycles'].preferences
            try:
                prefs.compute_device_type='CUDA'
                prefs.get_devices()
                gpu=[d for d in prefs.devices if d.type=='CUDA']
                if gpu:
                    for device in prefs.devices:device.use=device.type=='CUDA'
                    scene.cycles.device='GPU'
                    scene.cycles.denoiser='OPTIX'
                    scene.cycles.denoising_use_gpu=True
            except (TypeError,RuntimeError):
                pass
        print('CLIPFORGE_CYCLES_DEVICE '+scene.cycles.device,flush=True)
        scene.cycles.max_bounces=3
        scene.cycles.diffuse_bounces=2
    scene.render.resolution_x=job.get('width',540);scene.render.resolution_y=job.get('height',960)
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.render.film_transparent=False
    scene.render.threads_mode='FIXED';scene.render.threads=job.get('threads',4)
    scene.view_settings.view_transform='AgX'
    environment(job['shots'][0].get('environment','street'))
    chars={spec['id']:Character(spec['id'],spec,index>0) for index,spec in enumerate(job['characters'])}
    bike=Bicycle()
    camera_data=bpy.data.cameras.new('Cinematic camera')
    camera=bpy.data.objects.new('Cinematic camera',camera_data);bpy.context.collection.objects.link(camera)
    scene.camera=camera
    camera_data.lens=52
    camera_data.dof.use_dof=True;camera_data.dof.aperture_fstop=7.1
    focus=bpy.data.objects.new('Focus plane',None);bpy.context.collection.objects.link(focus);camera_data.dof.focus_object=focus
    output=Path(job['frames']);output.mkdir(parents=True,exist_ok=True)
    telemetry=[]
    frame_no=0
    for shot in job['shots']:
        total=len(shot['sample_times']) if 'sample_times' in shot else round(shot['duration']*job['fps'])
        for frame in range(total):
            t=shot['sample_times'][frame] if 'sample_times' in shot else frame/job['fps']
            emotion_text=shot.get('emotion','').casefold()
            emotion=.65 if any(word in emotion_text for word in ('sakit','sedih','takut','kaget')) else -.5 if any(word in emotion_text for word in ('hangat','senang','gembira','bahagia')) else 0.
            state=sample_action(shot['action'],t,shot['duration'],shot.get('origin',0.),emotion=emotion)
            if state['bike'] and shot['action'] in {'fall','land'} and shot.get('persist_bike'):
                state['bike']['x']=shot['persist_bike']['x']
                state['bike']['y']=shot['persist_bike']['y']
            if shot.get('persist_bike') and state['bike'] is None: state['bike']=shot['persist_bike']
            # Once introduced, companions remain visible in following shots.
            for actor_id,actor_state in shot.get('companions',{}).items():
                state['actors'].setdefault(actor_id,actor_state)
            mapped={}
            for alias,actor_state in state['actors'].items():
                actual=shot['actor'] if alias=='c1' else shot.get('partner')
                if actual: mapped[actual]=actor_state
            for char_id,char in chars.items():
                if char_id in mapped:
                    char.update(mapped[char_id]);char.show(True)
                else: char.show(False)
            for obj in bpy.data.objects:
                if obj==bike.root or obj.parent==bike.root or (obj.parent and obj.parent.parent==bike.root):
                    obj.hide_render=state['bike'] is None
            if state['bike']:bike.update(state['bike'])
            root=state['actors']['c1']['joints']['pelvis']
            target=Vector((root[0],0,1.35))
            shot_type=shot.get('camera','wide')
            distance={'wide':9.,'medium':7.,'close':4.5,'extreme_close':3.4,'over_shoulder':6.}[shot_type]
            if shot['action']=='help_stand':target.x-=.3;distance=max(distance,8.)
            if shot_type in {'close','extreme_close'}:target.z=state['actors']['c1']['joints']['head'][2]-.05
            angle=shot.get('azimuth',.19)
            movement=shot.get('movement','tracking')
            weight=smooth(t/shot['duration'])
            dolly=1.-.08*weight if movement=='dolly_in' else 1.+.10*weight if movement=='dolly_out' else 1.
            if movement=='pan':angle+=.20*(weight-.5)
            if movement=='tilt':target.z+=.20*(weight-.5)
            if movement=='static':
                first=sample_action(shot['action'],0.,shot['duration'],shot.get('origin',0.))['actors']['c1']['joints']['pelvis']
                last=sample_action(shot['action'],shot['duration'],shot['duration'],shot.get('origin',0.))['actors']['c1']['joints']['pelvis']
                target.x=(first[0]+last[0])/2
            camera.location=target+Vector((distance*angle,-distance*dolly,distance*.28))
            if shot_type=='over_shoulder' and 'c2' in state['actors']:
                partner=state['actors']['c2']['joints']['head']
                camera.location=Vector((partner[0]-.75,partner[1]+1.4,partner[2]+.25))
                target=Vector(state['actors']['c1']['joints']['head'])
            camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
            focus.location=target
            scene.render.filepath=str(output/f'{frame_no:06d}.png')
            bpy.ops.render.render(write_still=True)
            from bpy_extras.object_utils import world_to_camera_view
            near=world_to_camera_view(scene,camera,Vector((0,-2,.2)))
            far=world_to_camera_view(scene,camera,Vector((0,5,2.)))
            telemetry.append({'frame':frame_no,'shot':shot.get('scene_id',1),'time':t,
                              'camera_position':list(camera.location),'layer_projection':{'near':near.x,'far':far.x},**state})
            frame_no+=1
    Path(job['telemetry']).write_text(json.dumps(telemetry))
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(job['frames']).parent/'scene.blend'))
    print(f'CLIPFORGE_RENDER_COMPLETE {frame_no}',flush=True)


if __name__=='__main__': main()
