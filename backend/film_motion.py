"""Solve the 2D screenplay stage on a 60 Hz clock before framing or drawing."""
from __future__ import annotations

from collections import Counter
import hashlib
from math import cos, hypot, pi, sin, sqrt
import re

import facebook_motion_library as motion_library
import facebook_object_interaction as interaction
import facebook_timeline as scene_tracks
from local_character_motion import ANIMATION_FPS, ease, walking_pose
from story_performance import REACTIONS
try:
    from animation_rig import PropertyMetadata
except Exception:  # pragma: no cover
    PropertyMetadata = None

WIDTH, HEIGHT, GROUND = 1600, 900, 742
TABLE_TOP = 558
# Bounds match the authored vector silhouettes, including the carried book's cover.
PROP_BOUNDS = {
    'none': (0, 0), 'book': (47, 12), 'cards': (47, 12), 'phone': (29, 12),
    'coin': (14, 9), 'cup': (41, 24), 'box': (39, 22), 'broom': (22, 44),
    'sign': (30, 33), 'lamp': (32, 29),
}
ACTOR_GAP = 169
ARM, FOREARM = 66., 66.
THIGH, SHIN = 82., 81.
# The palm rests forward and near the waist so the shoulder-to-palm distance
# stays close to the arm's natural working length; a too-close target forces
# the two-bone IK to fold the elbow sideways into an ugly crooked elbow.
REST_DROP = 232
REST_SPREAD = 96
IDENTITY_FIELDS = ('id', 'speaker', 'shirt', 'portrait')
TENSION = {'worried': .86, 'focused': .45, 'curious': .18, 'calm': 0., 'relieved': -.49}
# A delivery chooses a gesture when the screenplay does not name one. Calm
# lines keep the small conversational beat instead of a full sweep.
TURN_GESTURE = {'firm': 'explain', 'tense': 'explain', 'soft': 'explain', 'relieved': 'nod'}
# Bounded micro-motion sourced from the shared motion library. Each gain maps a
# library channel onto a channel the 2D renderer already understands, so the
# performance gains life without touching the talking/lip-sync path.
BREATHE_OFFSET_GAIN = 150.
IDLE_OFFSET_GAIN = 3.0
IDLE_TILT_GAIN = 1.0
LISTEN_TILT_GAIN = .9
WALK_HIP_GAIN = .5
WALK_SHOULDER_GAIN = .5
MOTION_LIMITS = {'weight': 1.6, 'tilt': 6., 'offset': 5.}


def motion_channels(t, *, walking=False, hearing=False):
    """Sample the motion library and map it onto renderer body channels.

    Only non-dialogue motion is taken: breathing is always present, a listener
    tilts their head, an idle actor settles the torso and a walk adds hip and
    shoulder counter-rotation. Every value is clamped to a small limit so the
    authored pose stays visually intact.
    """
    channels = {'weight': 0., 'tilt': 0., 'offset': 0.}
    breathe = motion_library.sample('breathe', t).get('torso_scale', 1.)
    channels['offset'] += (breathe-1.)*BREATHE_OFFSET_GAIN
    if walking:
        step = motion_library.sample('walk', t)
        channels['weight'] += step.get('hip_offset', 0.)*WALK_HIP_GAIN
        channels['tilt'] += step.get('shoulder_counter', 0.)*WALK_SHOULDER_GAIN
    elif hearing:
        listen = motion_library.sample('listen', t)
        channels['tilt'] += listen.get('head_tilt', 0.)*LISTEN_TILT_GAIN
    else:
        idle = motion_library.sample('idle', t)
        channels['offset'] += idle.get('torso_y', 0.)*IDLE_OFFSET_GAIN
        channels['tilt'] += idle.get('head_tilt', 0.)*IDLE_TILT_GAIN
    return {key: max(-MOTION_LIMITS[key], min(MOTION_LIMITS[key], value))
            for key, value in channels.items()}


def blend(a, b, weight):
    return a+(b-a)*weight


def interval(at, start, end):
    return ease((at-start)/max(.001, end-start))


def place_actors(actors, previous):
    """Keep familiar blocking, fill vacant positions and never stack sprites."""
    count = len(actors)
    spacing = min(276, 1120/max(1, count-1))
    default_slots = [800+(i-(count-1)/2)*spacing for i in range(count)]
    taken = {actor['id']: actor['to_x'] for actor in previous
             if any(candidate['id']==actor['id'] for candidate in actors)}
    for actor, ideal in zip(actors, default_slots, strict=True):
        x = taken.get(actor['id'])
        if x is None:
            choices = sorted(range(178, WIDTH-177, 2), key=lambda value: abs(value-ideal))
            x = next((value for value in choices if all(abs(value-y)>=ACTOR_GAP for y in taken.values())), None)
            if x is None:
                raise ValueError('Panggung terlalu rapat untuk semua tokoh dalam satu adegan.')
            taken[actor['id']] = x
        actor.update(from_x=x, to_x=x, motion='observe')


def direct_step(lead, actors):
    start = lead['from_x']
    direction = -1 if start <= 800 else 1
    target = max(135, min(WIDTH-135, start+direction*82))
    for actor in actors:
        if actor['id'] == lead['id']:
            continue
        other = actor['from_x']
        if direction*(other-start) > 0 and abs(other-target)<ACTOR_GAP:
            target = other-direction*ACTOR_GAP
    lead.update(motion='walk', to_x=target)


def prop_on_table(kind, x, object_id):
    radius, bottom = PROP_BOUNDS[kind]
    metadata = None
    if PropertyMetadata is not None:
        metadata = PropertyMetadata(
            position=(float(x), float(TABLE_TOP - bottom), 0.0),
            mass=1.0 if kind not in ('box',) else 2.0,
            collision='box',
            physics='static' if kind in ('sign', 'lamp') else 'dynamic',
        )
    row = dict(id=object_id if kind!='none' else '', kind=kind, x=x, y=TABLE_TOP-bottom,
               table_x=x, table_y=TABLE_TOP, owner='', contact=[], state='supported',
               rotation=0., scale=1., radius=radius)
    if metadata is not None:
        row['property_metadata'] = {
            'position': metadata.position, 'rotation': metadata.rotation,
            'scale': metadata.scale, 'mass': metadata.mass, 'pivot': metadata.pivot,
            'grip': metadata.grip, 'contact': metadata.contact,
            'collision': metadata.collision, 'attached': metadata.attached,
            'occlusion_layer': metadata.occlusion_layer, 'physics': metadata.physics,
            'deformable': metadata.deformable,
        }
    return row


def _transfer(stage, bodies, at, duration):
    """A prop has one body and one position even when two hands take its weight."""
    initial = stage['object']
    prop = dict(initial, contact=[])
    action, lead = stage['action'], stage['lead']
    partner = stage['partner']['id'] if stage['partner'] else ''
    owner = initial['owner']
    if prop['kind']=='none':
        return prop
    if action in ('pick_up','give','put_down') and duration < .3:
        raise ValueError('Beat aksi terlalu pendek untuk membuat kontak tangan dan properti.')
    tempo = max(.22, min(1., duration/2.8))
    side = stage['hand_side']
    # A carried object follows the declared owner, even during a walk.
    if owner:
        original_x = next(actor['from_x'] for actor in stage['actors'] if actor['id']==owner)
        prop['x'] += bodies[owner]-original_x

    def hand(actor, arm, weight=1.):
        prop['contact'].append(dict(actor=actor, side=arm, weight=weight))

    if action in ('pick_up','give') and owner in ('', lead):
        reach = interval(at, .10*tempo, .59*tempo)
        lift = interval(at, .60*tempo, 1.55*tempo)
        if not owner:
            hand(lead, side, reach)
            target_x = bodies[lead]+side*max(119, prop['radius']+70)
            prop['x'] = blend(initial['x'], target_x, lift)
            prop['y'] = blend(initial['y'], 544, lift)
            owner = lead if at >= .59*tempo else ''
        else:
            hand(lead, side)
        if action=='give' and owner and partner:
            free_side = -side
            share = interval(at, 1.61*tempo, 2.20*tempo)
            slide = interval(at, 1.63*tempo, 2.52*tempo)
            release = interval(at, 2.37*tempo, 2.72*tempo)
            target = bodies[partner]-side*max(119, prop['radius']+70)
            prop['x'] = blend(prop['x'], target, slide)
            prop['y'] -= 12*sin(pi*slide)
            if share > 0:
                hand(partner, free_side, share)
            if share >= 1:
                owner = partner
            prop['contact'][0]['weight'] *= 1-release
        prop['rotation'] = -.06*lift if initial['state']=='supported' else initial['rotation']
    elif action=='put_down' and owner:
        start = initial
        down = interval(at,.28*tempo,1.23*tempo)
        release = interval(at,1.25*tempo,1.70*tempo)
        slot = prop_on_table(prop['kind'], start['table_x'], prop['id'])
        prop.update(x=blend(prop['x'],slot['x'],down),y=blend(start['y'],slot['y'],down),
                    rotation=blend(start['rotation'],0.,down))
        grip_side = 1 if start['x'] > bodies[owner] else -1
        hand(owner,grip_side,1-release)
        if down>=1:
            owner=''
    elif owner:
        arm = 1 if prop['x']>bodies[owner] else -1
        hand(owner,arm)

    prop['contact'] = [contact for contact in prop['contact'] if contact['weight']>.001]
    prop['owner'] = owner
    locked = sum(contact['weight']>=.999 for contact in prop['contact'])
    prop['state'] = 'handoff' if owner and locked>1 else 'held' if owner else 'supported'
    return prop


def _ik(root, desired, first, second, bend, extension=1.):
    """Find a two-bone turn with a joint angle limit and a stable elbow side."""
    dx,dy = desired[0]-root[0], desired[1]-root[1]
    length = max(.001, hypot(dx,dy))
    vx,vy = dx/length, dy/length
    reach = max(abs(first-second)+4, min(length, (first+second)*extension))
    along = (first*first-second*second+reach*reach)/(2*reach)
    across = sqrt(max(0., first*first-along*along))*bend
    joint = (root[0]+vx*along-vy*across,root[1]+vy*along+vx*across)
    end = (root[0]+vx*reach,root[1]+vy*reach)
    return joint,end


def follow_hand(prop, draw):
    """Snap a singly-held prop onto the IK end effector that grips it.

    ``_transfer`` authors where the prop should go, and ``_pose`` solves each
    arm toward it. The last step is physical: the object's grip point is the
    hand's actual end effector. The interaction engine resolves that position,
    so a prop never lags behind or floats away from the hand that holds it.
    Two-handed handoffs keep their authored midpoint until one hand wins.
    """
    if prop.get('kind', 'none') == 'none' or not prop.get('owner'):
        return prop
    contacts = [contact for contact in prop.get('contact') or [] if contact.get('weight', 0.) >= .999]
    if len(contacts) != 1:
        return prop
    owner = next((row for row in draw if row['id'] == prop['owner']), None)
    if owner is None:
        return prop
    contact = contacts[0]
    hand = 'left' if contact['side'] < 0 else 'right'
    arm = next((item for item in owner['body_pose']['arms'] if item['side'] == contact['side']), None)
    if arm is None or not arm.get('attached'):
        return prop
    radius, bottom = PROP_BOUNDS.get(prop['kind'], (12, 12))
    sign = 1 if hand == 'right' else -1
    state = interaction.create(
        prop.get('id') or prop['kind'], kind=prop['kind'], position=(prop['x'], prop['y']),
        rotation=prop.get('rotation', 0.), boundary=(max(2., radius), max(2., bottom / 2)),
        grip=(-sign * radius * .8, -2.), owner=prop['owner'], hand=hand, attachment='palm')
    ends = {prop['owner']: {'left' if item['side'] < 0 else 'right': tuple(item['end'])
                            for item in owner['body_pose']['arms']}}
    resolved = interaction.resolve(state, ends)
    prop = dict(prop, x=resolved['position'][0], y=resolved['position'][1])
    arm['target'] = interaction.grip_point(resolved)
    return prop


def _blink(seed, at):
    offset = seed*.94+.13
    elapsed = at+offset
    cycle = int(elapsed / 3.7)
    phase = elapsed-cycle*3.7
    pulse = 1.16+(seed*16.341+cycle*.618)%1.97
    return .10+.90*ease(abs(phase-pulse)/.105)


def _pose(actor, x, partner, prop, at, film_time, movement, speech, expression, beat, memory, seed,
          gesture='still'):
    speaker, opening, rounding, spread = speech
    talking = actor['speaker']==speaker
    hearing = speaker not in (0,actor['speaker'])
    target = prop['x'] if partner is None and prop['kind']!='none' else partner
    direction = 0 if target is None else (1 if target>x else -1)
    gaze_target = .96 if talking or hearing else .38
    attention = blend(memory.get('attention', gaze_target),gaze_target,.085)
    tension = blend(memory.setdefault('tension',0.), TENSION.get(expression,.18), .062)
    speech_drive = blend(memory.setdefault('talk',0.), float(talking), .14)
    reaction = blend(memory.setdefault('react',0.), float(hearing), .076)
    memory.update(attention=attention,tension=tension,talk=speech_drive,react=reaction)
    # Expressive face: smile/frown, brow tension and head nod follow the scene
    # emotion and the stressed words instead of holding one static portrait.
    stress = max(-1., min(1., tension*1.35 + (reaction*.45 if expression in ('worried','tense','focused') else 0.)))
    breathing = sin(film_time*2.01+seed*2*pi)
    body = breathing*.9 + reaction*.8
    weight = direction*(reaction*-3.4 + speech_drive*2.6)
    tilt = direction*(reaction*2.0-speech_drive*1.21)+sin(film_time*1.39+seed*13)*.47
    torso_lean = direction*(speech_drive*4-reaction*2)
    walking = actor['motion']=='walk' and actor['from_x']!=actor['to_x']
    # Add deterministic micro-motion from the motion library on top of the
    # authored performance. Feet and speech stay untouched.
    micro = motion_channels(film_time, walking=walking, hearing=hearing)
    weight += micro['weight']
    tilt += micro['tilt']
    body += micro['offset']
    # Gesture clock: prepare, hold and release inside every turn. The hand is
    # driven by the measured mouth emphasis, so it follows the spoken line
    # instead of a generic sine wave.
    beat = max(0., min(1., beat))
    envelope = interval(beat, .08, .30)*(1-interval(beat, .60, .92))
    emphasis = min(1., opening*.95 + spread*.65 + rounding*.25)
    if hearing:
        accent = envelope*(.45+.55*emphasis)
        body += 2.2*accent  # a listener nods on the speaker's stressed words
    else:
        accent = envelope*(.32+.68*emphasis) if talking else 0.
    if talking and gesture=='nod':
        body += 2.8*accent
    # Keep a conversational pulse alive after the big emphasis envelope fades,
    # so a long line never settles into a frozen pose between words.
    speech_pulse = sin(film_time*5.4 + seed*11) if talking else 0.
    if talking:
        body += (1.6 + 1.8*emphasis)*speech_pulse + 1.8*accent
        tilt += sin(film_time*4.1 + seed*7)*1.8*speech_drive
    elif hearing:
        body += sin(film_time*2.3 + seed*5)*1.2*reaction
    contacts = {item['side']: item for item in prop['contact'] if item['actor']==actor['id']}
    grip_side = max(contacts, key=lambda side: contacts[side]['weight']) if contacts else None
    lead_arm = direction or (1 if seed>=.5 else -1)
    gesture_arm = lead_arm if grip_side!=lead_arm else -lead_arm
    if gesture_arm in contacts:
        gesture_arm = None
    point = None
    if gesture=='indicate_prop' and prop['kind']!='none':
        gesture_arm = -grip_side if grip_side else lead_arm
        point = (prop['x'], prop['y']-28)
    elif gesture=='indicate_prop' and partner is not None:
        gesture_arm = lead_arm
        point = (partner, GROUND+body-224)
    action = gesture if talking else 'listen'
    feet = walking_pose(actor['from_x'],actor['to_x'],movement) if walking else [[-25,0],[25,0]]
    arms, legs = [], []
    for arm,(step_x,step_y) in zip((-1,1),feet,strict=True):
        root = (x+arm*48+weight+torso_lean,GROUND+body-292)
        # Rest pose: softly bent elbow, palm at waist height. Each character
        # settles a little differently and a step counterbalances the foot
        # without ever straightening the arm into a passive dangle.
        hand_x = x+arm*REST_SPREAD+weight*.5+(seed-.5)*9-(step_x-arm*25)*.26
        hand_y = GROUND+body-REST_DROP-step_y*.20+(seed-.5)*10
        if arm==gesture_arm and accent:
            if action=='explain':
                hand_x += arm*(20+22*emphasis)*accent
                hand_y -= (22+24*emphasis)*accent
            elif action=='indicate_prop' and point is not None:
                hand_x = blend(hand_x, point[0]-arm*8, accent)
                hand_y = blend(hand_y, point[1], accent)
            elif action=='nod':
                hand_x += arm*6*accent
                hand_y += 9*accent
            elif action=='listen':
                hand_x += direction*7*accent
                hand_y -= 8*accent
            else:
                hand_x += arm*(15+17*emphasis)*accent
                hand_y -= (17+19*emphasis)*accent
        if arm==gesture_arm and talking:
            hand_x += arm*(3.2+5.2*emphasis)*speech_pulse
            hand_y -= (2.4+4.2*emphasis)*cos(film_time*5.4 + seed*11)
        contact = contacts.get(arm)
        touched = contact is not None and contact['weight']>=.999
        radius = -arm*prop['radius']*.80
        # A held object rises with the stressed word. follow_hand() then snaps
        # the prop to this end effector, so palm and object move together.
        lift = ((6. if talking else 2.)*accent*contact['weight']) if contact else 0.
        grip = (prop['x']+radius*cos(prop['rotation']),
                prop['y']+radius*sin(prop['rotation'])-2.-lift)
        hand = (hand_x, hand_y)
        if contact:
            hand = tuple(blend(a,b,contact['weight']) for a,b in zip(hand,grip))
        elbow, hand = _ik(root,hand,ARM,FOREARM,-arm,.99)
        # Natural elbow: keep the joint within an anatomical bend range and
        # never let it pop outward past the shoulder or across the torso.
        # Only clamp a free arm; a hand gripping a prop keeps its solved IK.
        if not touched:
            ex,ey = elbow[0]-root[0], elbow[1]-root[1]
            if ex < ARM*.48:
                ex = ARM*.48
                ey = max(-ARM*.55, min(ARM*.55, ey))
                scale = ARM/max(.001, hypot(ex,ey))
                ex,ey = ex*scale, ey*scale
                elbow = (root[0]+ex, root[1]+ey)
                hx,hy = hand[0]-elbow[0], hand[1]-elbow[1]
                hlen = max(.001, hypot(hx,hy))
                hand = (elbow[0]+hx*FOREARM*.82/hlen, elbow[1]+hy*FOREARM*.82/hlen)
        arms.append(dict(side=arm,root=root,joint=elbow,end=hand,attached=touched,
                         target=grip if touched else None))
    for arm,(dx,dy) in zip((-1,1),feet,strict=True):
        # The plant is a world coordinate. IK never moves it to compensate for a hip shift.
        foot = (x+dx,GROUND-12-dy)
        hip = (x+arm*27+weight, GROUND-173+body)
        knee,_ = _ik(hip,foot,THIGH,SHIN,-(direction or 1))
        legs.append(dict(side=arm,root=hip,joint=knee,end=foot,planted=dy<=.05))
    return dict(feet=feet, arms=arms, legs=legs, mouth=[opening,rounding,spread] if talking else [0,0,0],
                speaking=talking, jaw=opening if talking else 0, attention=attention, gaze=direction,
                blink=_blink(seed,film_time), tension=tension, stress=stress, tilt=tilt, offset=body, weight=weight, torso_lean=torso_lean,
                anticipation=ease(min(at*3.4,1.)), reacting=reaction, breathing=breathing)


def scene_timeline(stage, speech, timings, shots, *, index=1):
    """Build the editable multi-track timeline for one baked scene.

    The timeline is derived from the same authored stage, measured turns and
    planned shots the frame solver consumes. Resolving it therefore reproduces
    the existing performance exactly, while every layer (camera, dialogue,
    each character, props, environment) stays independently editable in the
    project manifest.
    """
    fps = ANIMATION_FPS
    duration = max(0., len(speech)/fps)
    actors = [actor['id'] for actor in stage['actors']]
    prop = stage['object']
    objects = [prop['id']] if prop.get('id') else []
    plan = scene_tracks.create(fps=fps, duration=duration, actors=actors, objects=objects)
    if duration <= 0:
        return scene_tracks.validate(plan)

    camera = scene_tracks.add_track(plan, 'camera')
    for position, shot in enumerate(shots):
        start = min(duration, max(0., shot['frame']/fps))
        end = duration if position+1 >= len(shots) else min(duration, shots[position+1]['frame']/fps)
        if end <= start:
            continue
        scene_tracks.add_event(
            plan, camera['id'], start, end, shot.get('camera') or 'hold',
            payload=dict(shot_id=position, lead=shot.get('lead'), start_frame=shot['frame'],
                         end_frame=round(end*fps)))

    dialogue = scene_tracks.add_track(plan, 'dialogue')
    speakers = {actor['speaker']: actor['id'] for actor in stage['actors']}
    turns = {}
    for turn in timings:
        turns[turn['start']] = turn
    ordered = sorted(turns.values(), key=lambda turn: turn['start'])
    if not ordered or ordered[0]['start'] > 0:
        end = duration if not ordered else min(duration, ordered[0]['start']/fps)
        if end > 0:
            scene_tracks.add_event(
                plan, dialogue['id'], 0, end, 'idle',
                payload=dict(speaker=None, delivery='natural', gesture='still',
                             turn_start=0, turn_end=0))
    for position, turn in enumerate(ordered):
        start = min(duration, max(0., turn['start']/fps))
        end = duration if position+1 >= len(ordered) else min(
            duration, ordered[position+1]['start']/fps)
        if end <= start:
            continue
        delivery = turn['delivery']
        speaker = speakers.get(turn['speaker'])
        scene_tracks.add_event(
            plan, dialogue['id'], start, end, 'speak' if speaker else 'narrate',
            payload=dict(speaker=speaker, delivery=delivery,
                         gesture=turn.get('gesture') or TURN_GESTURE.get(delivery, 'still'),
                         turn_start=turn['start'], turn_end=turn['end']))

    for actor in stage['actors']:
        row = scene_tracks.add_track(plan, 'character', actor=actor['id'])
        motion = actor.get('motion') or 'observe'
        scene_tracks.add_event(
            plan, row['id'], 0, duration, motion,
            payload=dict(from_x=actor.get('from_x'), to_x=actor.get('to_x'), motion=motion))

    if prop.get('kind') != 'none' or prop.get('id'):
        row = scene_tracks.add_track(plan, 'props')
        partner = stage.get('partner')
        payload = dict(kind=prop.get('kind'), action=stage.get('action') or '',
                       hand_side=stage.get('hand_side', 1), lead=stage.get('lead'),
                       partner=partner['id'] if partner else None)
        if prop.get('id'):
            payload['object'] = prop['id']
        scene_tracks.add_event(plan, row['id'], 0, duration, 'prop', payload=payload)

    environment = scene_tracks.add_track(plan, 'environment')
    scene_tracks.add_event(
        plan, environment['id'], 0, duration, stage.get('setting') or 'stage',
        payload=dict(setting=stage.get('setting'), time_of_day=stage.get('time_of_day')))
    return scene_tracks.validate(plan)


def bake_scene(stage, speech, timings, shots, *, index, time_offset=0., timeline=None):
    actors = stage['actors']
    speakers = {actor['speaker']:actor['id'] for actor in actors}
    memory = {actor['id']:{} for actor in actors}
    seeds = {actor['id']:int.from_bytes(hashlib.blake2s(actor['id'].encode(),digest_size=2).digest(),'little')/65535
             for actor in actors}
    plan = timeline if timeline is not None else scene_timeline(stage, speech, timings, shots, index=index)
    shot_index=0
    duration = len(speech)/ANIMATION_FPS
    delivery, speaker, gesture = 'natural', None, 'still'
    turn_end, turn_start = 0, 0
    frames=[]
    for frame_index, row in enumerate(speech):
        at=frame_index/ANIMATION_FPS
        state=scene_tracks.resolve(plan, at)
        camera=state.get('camera') or {}
        if camera.get('active'):
            shot_index=int(camera['state'].get('shot_id', shot_index))
        turn=state.get('dialogue') or {}
        if turn.get('active'):
            values=turn['state']
            delivery=values.get('delivery') or 'natural'
            speaker=values.get('speaker')
            gesture=values.get('gesture') or TURN_GESTURE.get(delivery, 'still')
            turn_start,turn_end=values.get('turn_start',0),values.get('turn_end',0)
        beat=min(1,(frame_index-turn_start)/max(1,turn_end-turn_start))
        shot=shots[shot_index]
        shot_end=shots[shot_index+1]['frame'] if shot_index+1<len(shots) else len(speech)
        shot_start=camera.get('state',{}).get('start_frame',shot['frame']) if camera.get('active') else shot['frame']
        shot_stop=camera.get('state',{}).get('end_frame',shot_end) if camera.get('active') else shot_end
        phase=(frame_index-shot_start)/max(shot_stop-shot_start-1,1)
        movement=interval(at, .27, max(.56,min(2.22,duration-.27)))
        resolved_actors=[]
        for actor in actors:
            track_state=state.get(f'character:{actor["id"]}') or {}
            values=track_state.get('state') if track_state.get('active') else None
            resolved_actors.append(
                dict(actor, **{key: values[key] for key in ('from_x','to_x','motion')
                               if key in values}) if values else actor)
        bodies={actor['id']:blend(actor['from_x'],actor['to_x'],movement) for actor in resolved_actors}
        active_stage=stage
        prop_track=state.get('props') or {}
        if prop_track.get('active'):
            values=prop_track['state']
            active_stage=dict(
                stage, action=values.get('action', stage.get('action') or ''),
                hand_side=values.get('hand_side', stage.get('hand_side', 1)),
                lead=values.get('lead', stage.get('lead')),
                partner=next((actor for actor in actors if actor['id']==values.get('partner')), None))
        prop=_transfer(active_stage,bodies,at,duration)
        draw=[]
        for actor in resolved_actors:
            identity=actor['id']
            friend=speaker if speaker and speaker!=identity else next((name for name in bodies if name!=identity),None)
            expression=REACTIONS.get(delivery,'curious') if speaker==identity else (
                'worried' if row[0] and delivery in ('tense','whisper') else 'curious')
            performance=_pose(actor,bodies[identity],bodies.get(friend),prop,at,time_offset+at,movement,
                              row,expression,beat,memory[identity],seeds[identity],
                              gesture if speaker==identity else 'still')
            draw.append(dict(actor,x=bodies[identity],body_pose=performance))
        prop=follow_hand(prop,draw)
        direction=dict(lead=(camera.get('state',{}).get('lead') if camera.get('active') else None) or shot['lead'],
                       speaker=speaker,camera=(camera.get('action') if camera.get('active') else None) or shot['camera'],
                       move=stage['move'], shot_progress=phase,shot_id=shot_index)
        frames.append(dict(production_scene=dict(scene_id=f'SCENE_{index:03}',setting=stage['setting'],
             time_of_day=stage['time_of_day'],actors=draw,object=prop,direction_frame=direction)))
    return frames


def inspect_world(frames, speech):
    issue, identities, last, totals = None, {}, None, Counter()
    for index,(frame,voice) in enumerate(zip(frames,speech,strict=True)):
        stage=frame['production_scene']
        actors=stage['actors']
        by_id={actor['id']:actor for actor in actors}
        prop=stage['object']
        if len(by_id)!=len(actors) or any(not re.fullmatch(r'(?:CHAR_\d{3}|PRESENTER)',name) for name in by_id):
            raise ValueError(f'QC panggung {stage["scene_id"]} frame {index}: identitas tokoh duplikat atau tidak stabil.')
        if any(abs(a['x']-b['x'])<ACTOR_GAP-.01 for i,a in enumerate(actors) for b in actors[i+1:]):
            issue='Badan tokoh bertumpuk di koordinat panggung.'
        for actor in actors:
            identity=actor['id']
            bible=tuple(actor[field] for field in IDENTITY_FIELDS)
            if identities.setdefault(identity,bible)!=bible:
                issue='Identitas atau pakaian tokoh berubah selama shot.'
            pose=actor['body_pose']
            if pose['speaking']!=(actor['speaker']==voice[0]) or (not pose['speaking'] and any(pose['mouth'])):
                issue='Mulut bergerak pada tokoh yang salah.'
            totals['speaker_frames'] += int(pose['speaking'])
            if last:
                before=last['actors'][identity]
                if abs(actor['x']-before['x'])>5:
                    issue='Posisi tokoh meloncat di tengah adegan.'
                for leg,old in zip(pose['legs'],before['body_pose']['legs'],strict=True):
                    if leg['planted'] and old['planted'] and hypot(*(a-b for a,b in zip(leg['end'],old['end'])))>.75:
                        issue='Kaki yang menapak bergeser.'
            if prop['kind']!='none' and 470<=prop['y']<=585 and abs(prop['x']-actor['x'])<prop['radius']+63:
                issue='Properti menembus badan tokoh.'
            for arm in pose['arms']:
                if arm['attached']:
                    totals['contact_frames']+=1
                    if hypot(*(a-b for a,b in zip(arm['end'],arm['target'])))>1.5:
                        issue='Titik pegang berada di luar jangkauan tangan.'
        if prop['kind']!='none':
            owner=by_id.get(prop['owner'])
            if prop['owner'] and (not owner or not any(arm['attached'] for arm in owner['body_pose']['arms'])):
                issue='Properti terangkat tanpa tangan pemilik.'
            if not prop['owner'] and abs(prop['y']-(prop['table_y']-PROP_BOUNDS[prop['kind']][1]))>.05:
                issue='Properti lepas tanpa penyangga.'
            if last and (last['prop']['id']!=prop['id'] or hypot(prop['x']-last['prop']['x'],prop['y']-last['prop']['y'])>10):
                issue='Identitas atau posisi properti meloncat.'
        if issue:
            raise ValueError(f'QC panggung {stage["scene_id"]} frame {index}: {issue}')
        last=dict(actors=by_id,prop=prop)
    return dict(samples=len(frames),actor_ids=sorted(identities),**dict(totals))
