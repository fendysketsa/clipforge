"""Solve the 2D screenplay stage on a 60 Hz clock before framing or drawing."""
from __future__ import annotations

from collections import Counter
import hashlib
from math import atan2, ceil, cos, hypot, pi, sin, sqrt
import re

import facebook_motion_library as motion_library
import facebook_object_interaction as interaction
import facebook_timeline as scene_tracks
from animation_rig import PropertyMetadata, two_bone_ik
from cinematic.acting import ActingTrack, Beat
from local_character_motion import ANIMATION_FPS, ease, walking_pose
from story_performance import REACTIONS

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
REST_DROP = 165
REST_SPREAD = 64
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


def _walk_progress(at, window):
    """Integrate the acceleration and braking envelopes into root travel."""
    start, moving, braking, stop = window
    ramp_in, ramp_out = moving-start, stop-braking
    length = braking-moving+(ramp_in+ramp_out)/2

    def ramp_distance(fraction, width):
        fraction = max(0., min(1., fraction))
        return width*fraction**3*(1-fraction/2)

    if at < moving:
        return ramp_distance((at-start)/ramp_in, ramp_in)/length
    if at > braking:
        return 1-ramp_distance((stop-at)/ramp_out, ramp_out)/length
    return (at-moving+ramp_in/2)/length


def _cinematic_step(start, stop, progress):
    """Alternate heel strikes along the path, ending with two stable plants."""
    distance = abs(stop-start)
    facing = 1 if stop >= start else -1
    steps = 2*max(1, ceil(distance/124))
    advance = progress*steps
    current = min(steps-1, int(advance))
    stride = distance/steps
    center = distance*progress

    def contact(index):
        if index == -2:
            return -25.
        if index == steps-2:
            return distance-25
        return 25+stride*(index+1)

    swing = interval(advance-current, .06, .94)
    lift = sin(pi*swing)**2 if 0 < swing < 1 else 0.
    plant = contact(current-1)
    passing = blend(contact(current-2), contact(current), swing)
    feet = [[facing*(plant-center), 0.], [facing*(passing-center), lift*25]]
    pitch = [0., lift*(.45-.86*swing)]
    if current % 2 == (facing < 0):
        feet.reverse()
        pitch.reverse()
    return feet, pitch, facing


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
    return two_bone_ik(root, desired, first, second, bend, extension)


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
          gesture='still', cinematic=False, acting=None):
    speaker, opening, rounding, spread = speech
    talking = actor['speaker']==speaker
    hearing = speaker not in (0,actor['speaker'])
    target = prop['x'] if partner is None and prop['kind']!='none' else partner
    direction = 0 if target is None else (1 if target>x else -1)
    gaze_target = .96 if talking or hearing else .38
    look = 0.
    if cinematic:
        look = interval(at, *actor['look_window'])
        gaze_target = blend(.18, .96, look)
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
    # Shift the shoulder line toward the other person before speaking.
    # Keep the hips anchored over planted feet.
    torso_lean = direction*(attention*5 + speech_drive*5 + reaction*2)
    forward = actor['motion'] == 'walk_together'
    walking = forward or (actor['motion']=='walk' and actor['from_x']!=actor['to_x'])
    settled = interval(at, *actor['walk_window'][2:]) if cinematic and walking else 0.
    gait = min(interval(at, *actor['walk_window'][:2]), 1-settled) if cinematic and walking else 0.
    # Keep the stride continuous across changes of speaker.
    cadence = .84 + seed*.10 + .035*sin(film_time*1.3 + seed*5)
    stride = memory.get('stride', seed*2*pi)
    memory['stride'] = stride + 2*pi*cadence/ANIMATION_FPS
    counter = sin(stride - .32)
    sway = sin(stride - .18)
    if forward:
        weight += 5.8*sway
        body += 4.2*sin(2*stride-.60)
        tilt -= .85*sway
        torso_lean -= 3.8*counter
    # Add deterministic micro-motion from the motion library on top of the
    # authored performance. Feet and speech stay untouched.
    micro = motion_channels(film_time, walking=walking and not cinematic, hearing=hearing)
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
    # Follow the vocal stress with a short recovery instead of snapping
    # the wrist to the next phoneme on each frame.
    accent = blend(memory.get('accent', accent), accent, .24)
    memory['accent'] = accent
    if not talking and not hearing:
        accent = 0.
    if cinematic:
        body += 2.0*accent
    if cinematic and acting is not None:
        body += .85 * acting.breath + 1.6 * acting.reaction - 1.15 * acting.anticipation
        tilt += direction * (1.45 * acting.reaction - .65 * acting.anticipation)
        stress = max(-1., min(1., stress - acting.smile * .53 - acting.brow * .36))
    elif not cinematic and talking:
        body += (1.6 + 1.8*emphasis)*speech_pulse + 1.8*accent
        tilt += sin(film_time*4.1 + seed*7)*1.8*speech_drive
    elif not cinematic and hearing:
        body += sin(film_time*2.3 + seed*5)*1.2*reaction
    contacts = {item['side']: item for item in prop['contact'] if item['actor']==actor['id']}
    grip_side = max(contacts, key=lambda side: contacts[side]['weight']) if contacts else None
    lead_arm = direction or (1 if seed>=.5 else -1)
    if gesture == 'hand_to_chest':
        lead_arm = -lead_arm
    if gesture == 'indicate_prop' and prop['kind'] != 'none':
        lead_arm = 1 if prop['x'] > x else -1
    gesture_arm = lead_arm if grip_side!=lead_arm else -lead_arm
    if gesture_arm in contacts:
        gesture_arm = None
    point = None
    if gesture=='indicate_prop' and prop['kind']!='none':
        point = (prop['x'], prop['y']-28)
    elif gesture=='indicate_prop' and partner is not None:
        gesture_arm = lead_arm
        point = (partner, GROUND+body-224)
    action = gesture if talking else 'listen'
    if action == 'still':
        accent = 0.
    if action == 'hand_to_chest':
        accent = envelope * (.83 + .17 * emphasis)
    wave = wave_swing = indicate = shrug = handshake = shake_y = 0.
    for kind, start, accent_at, end in actor.get('gesture_windows', ()) if cinematic else ():
        if kind == 'wave':
            wave = interval(at, start, accent_at)*(1-interval(at, max(accent_at+.38, end-.45), end))
            flick = interval(at, accent_at-.10, accent_at+.72)
            wave_swing = sin(2*pi*flick)*.32
        elif kind == 'nod':
            nod = interval(at, start, accent_at)*(1-interval(at, accent_at, end))
            tilt += direction*7.4*nod
            torso_lean += direction*3.4*nod
        elif kind in ('point', 'shrug'):
            pose_weight = interval(at, start, accent_at)*(1-interval(at, max(accent_at+.13, end-.31), end))
            if kind == 'point':
                indicate = pose_weight
                torso_lean += direction * 5. * indicate
            else:
                shrug = pose_weight
                tilt -= direction * 2.5 * shrug
        elif kind == 'handshake' and partner is not None:
            handshake = interval(at, start, accent_at)*(1-interval(at, end-.19, end))
            shake_y = 5. * sin(2*pi*(at-accent_at)*2.45) * handshake
            torso_lean += direction * 6. * handshake
        elif kind == 'finish':
            release = interval(at, start, accent_at)*(1-interval(at, accent_at, end))
            tilt -= direction*4.2*release
            torso_lean -= direction*4.8*release
            attention -= .24*release
    feet = [[-25,0],[25,0]]
    foot_pitch = [0., 0.]
    facing = direction or 1
    if cinematic and walking:
        feet, foot_pitch, facing = _cinematic_step(actor['from_x'], actor['to_x'], movement)
    elif walking:
        feet = walking_pose(actor['from_x'], actor['to_x'], movement)
    if forward:
        feet = []
        for side in (-1, 1):
            phase = (stride/(2*pi) + (side>0)*.5) % 1.
            # Heel strike, loaded stance, toe-off and passing. The support
            # foot stays planted while the other follows a curved path.
            swing = max(0., (phase-.55)/.45)
            lift = 22*sin(pi*swing)**2
            feet.append([side*(25-4*sin(pi*swing)**2), lift])
    torso_turn = head_turn = shoulder_roll = 0.
    shoulder, pelvis = 48., 27.
    if cinematic:
        # As the last step lands, keep the partner in view rather than
        # straightening all the way toward the camera before the greeting.
        torso_turn = max(gait*.96 + settled*.29, look*.65)
        head_turn = max(.12 + gait*.81 + settled*.30, attention*.88)
        shoulder *= 1-.53*torso_turn
        pelvis *= 1-.66*torso_turn
        swing_height = max(lift for _, lift in feet)/25
        weight += facing*gait*3.2*(1-2*swing_height)
        torso_lean += facing*gait*9
        shoulder_roll = gait*((feet[1][0]-feet[0][0])-50)*.046
        stop = actor['walk_window'][-1]
        settle = interval(at, stop-.19, stop+.075)*(1-interval(at, stop+.075, stop+.43))
        # Rise over the supporting leg and absorb the final landing with the knees.
        body = body*.21 - 1.45 + gait*(5.-7.5*swing_height) + settle*4.3
        for side, (dx, lift) in zip((-1, 1), feet, strict=True):
            span = dx-side*pelvis-weight
            vertical_reach = sqrt(max(0., (THIGH+SHIN-.35)**2-span**2))
            body = max(body, 161-lift-vertical_reach)
    arms, legs = [], []
    for arm,(step_x,step_y) in zip((-1,1),feet,strict=True):
        root = (x+arm*shoulder+weight+torso_lean,GROUND+body-292+arm*shoulder_roll-5*shrug)
        # Rest pose: softly bent elbow, palm at waist height. Each character
        # settles a little differently and a step counterbalances the foot
        # without ever straightening the arm into a passive dangle.
        hand_x = root[0] + arm*(REST_SPREAD-48) + (seed-.5)*4
        hand_y = GROUND+body-REST_DROP+(seed-.5)*3
        if cinematic:
            counter_swing = (step_x-arm*25)*gait
            hand_x -= arm*torso_turn*6 + counter_swing*.68
            hand_y -= abs(counter_swing)*.18
        else:
            hand_x -= (step_x-arm*25)*.26
            hand_y -= step_y*.20
        if forward:
            hand_x += 4.5*sin(stride-.62)
            hand_y -= 6*max(0., arm*cos(stride-.45))
        if arm==gesture_arm and accent:
            if action=='hand_to_chest':
                hand_x = blend(hand_x, x + arm*12 + weight, accent)
                hand_y = blend(hand_y, GROUND+body-255, accent)
            elif action=='indicate_prop' and point is not None:
                hand_x = blend(hand_x, point[0]-arm*8, accent)
                hand_y = blend(hand_y, point[1], accent)
            elif action=='nod':
                hand_x += arm*6*accent
            elif action=='listen':
                hand_x += direction*7*accent

        if arm==gesture_arm and talking and action == 'indicate_prop':
            hand_x += arm*(1.5+2*emphasis)*speech_pulse
            hand_y -= (1.8+2.2*emphasis)*cos(film_time*5.4 + seed*11)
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
        # Keep the wrist on the grip for contact, and bend the free elbow
        # in the same direction as its shoulder. A conversational gesture
        # lifts the forearm without swinging the whole upper arm outwards.
        elbow, hand = _ik(root, hand, ARM, FOREARM, -arm, .995)
        if handshake and arm == lead_arm and not contact:
            target = (blend(hand[0], (x+partner)/2, handshake),
                      blend(hand[1], GROUND-214+shake_y, handshake))
            elbow, hand = _ik(root, target, ARM, FOREARM, -arm, .995)
        elif wave and arm == gesture_arm and not contact:
            # Take the elbow out to the side and lift the palm above it. A
            # single IK target overhead folds the elbow back over the shoulder.
            upper = atan2(arm*(elbow[0]-root[0]), elbow[1]-root[1])
            lower = atan2(arm*(hand[0]-elbow[0]), hand[1]-elbow[1])
            upper = blend(upper, 1.18, wave)
            lower = blend(lower, 2.90+wave_swing, wave)
            elbow = (root[0]+arm*ARM*sin(upper), root[1]+ARM*cos(upper))
            hand = (elbow[0]+arm*FOREARM*sin(lower), elbow[1]+FOREARM*cos(lower))
        elif cinematic and not contact and (indicate and arm == gesture_arm or shrug):
            weight_to_gesture = max(indicate, shrug*.7)
            reach = 103. if indicate else 80.
            height = -26. if indicate else 61.
            target_x = root[0]+(direction or arm)*reach if indicate else root[0]+arm*reach
            target = (blend(hand[0], target_x, weight_to_gesture),
                      blend(hand[1], root[1]+height, weight_to_gesture))
            elbow, hand = _ik(root, target, ARM, FOREARM, -arm, .995)
        elif not cinematic and not contact and (arm != gesture_arm or action in ('still', 'listen', 'nod')):
            elbow = (root[0]+arm*13, root[1]+64)
            if forward:
                # The shoulder leads, then the elbow and wrist follow it.
                elbow = (elbow[0]+3*counter, elbow[1]-3*arm*cos(stride-.3))
                hand = (hand[0], hand[1]-4*arm*cos(stride-.65))
            else:
                hand = (hand[0], elbow[1]+sqrt(max(0., FOREARM**2-(hand[0]-elbow[0])**2)))
        elif not cinematic and not contact and action == 'explain':
            elbow = (root[0]+arm*(13+3*accent), root[1]+64-3*accent)
            angle = (.08+1.63*accent)*arm
            hand = (elbow[0]+FOREARM*sin(angle), elbow[1]+FOREARM*cos(angle))
        elif not cinematic and not contact and action == 'hand_to_chest':
            elbow = (blend(root[0]+arm*13, x+arm*72, accent),
                     blend(root[1]+64, root[1]+56, accent))
        limb = dict(side=arm,root=root,joint=elbow,end=hand,attached=touched,
                    target=grip if touched else None)
        if cinematic and not contact and indicate and arm == gesture_arm:
            limb.update(point=indicate)
        if handshake and arm == lead_arm and not contact:
            limb.update(handshake=handshake)
        arms.append(limb)
    for arm,(dx,dy),pitch in zip((-1,1),feet,foot_pitch,strict=True):
        # The plant is a world coordinate. IK never moves it to compensate for a hip shift.
        foot = (x+dx,GROUND-12-dy)
        hip = (x+arm*pelvis+weight, GROUND-173+body)
        knee, solved_foot = _ik(hip,foot,THIGH,SHIN,-facing,1.)
        if cinematic:
            foot = solved_foot
        if forward:
            phase = (stride/(2*pi) + (arm>0)*.5) % 1.
            knee = (hip[0]+arm*(2+dy*.20), hip[1]+76-dy*.68)
            # The knee begins to bend before the toes leave the ground.
            knee = (knee[0], knee[1]-5*interval(phase,.36,.55)*(1-interval(phase,.55,.75)))
        leg = dict(side=arm,root=hip,joint=knee,end=foot,planted=dy==0 if cinematic else dy<=.05)
        if cinematic:
            leg['pitch'] = pitch
        legs.append(leg)
    # Follow the movement with a damped lag. The hem has more freedom
    # than the neckline, and settles after a gesture or change of weight.
    cloth = memory.setdefault('cloth', [0., 0.])
    target = 1.9*torso_lean + 1.2*weight + (4*counter if forward else 0.)
    cloth[1] = .72*cloth[1] + .12*(target-cloth[0])
    cloth[0] += cloth[1]
    hem = max(-6., min(6., (cloth[0]-target)*.6))
    pose = dict(hem=hem, shoulder_roll=counter*3.6 if forward else 0.,
                stride_phase=stride/(2*pi) if forward else 0.,
                feet=feet, arms=arms, legs=legs, mouth=[opening,rounding,spread] if talking else [0,0,0],
                speaking=talking, jaw=opening if talking else 0, attention=attention, gaze=direction,
                 blink=_blink(seed,film_time), tension=tension, stress=stress, tilt=tilt, offset=body, weight=weight, torso_lean=torso_lean,
                 anticipation=ease(min(at*3.4,1.)), reacting=reaction, breathing=breathing)
    if cinematic:
        pose.update(facing=facing, torso_turn=torso_turn, head_turn=head_turn)
    if cinematic and acting is not None:
        pose.update(blink=1.-.95*acting.blink,
                    acting_state=acting.state, intention=acting.intention, emotion=acting.emotion,
                    attention_target=acting.target)
    return pose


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
        if stage.get('cinematic'):
            end = min(end, turn['end']/fps)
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
        payload = dict(from_x=actor.get('from_x'), to_x=actor.get('to_x'), motion=motion)
        if stage.get('cinematic'):
            payload.update({key: actor[key] for key in ('walk_window', 'look_window', 'gesture_windows')})
        scene_tracks.add_event(plan, row['id'], 0, duration, motion, payload=payload)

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
    cinematic = bool(stage.get('cinematic'))
    acting_tracks = {}
    if cinematic:
        emotions = {'worried': 'concerned', 'focused': 'focused', 'relieved': 'warm'}
        beats = [Beat(speakers[turn['speaker']], turn['start']/ANIMATION_FPS, turn['end']/ANIMATION_FPS,
                      emotions.get(REACTIONS.get(turn.get('delivery')), 'curious'),
                      turn.get('gesture') or 'converse')
                 for turn in timings if turn['speaker'] in speakers and turn['end'] > turn['start']]
        for actor in actors:
            identity = actor['id']
            partner = next((candidate['id'] for candidate in actors if candidate['id'] != identity), '')
            acting_tracks[identity] = ActingTrack(identity, partner, beats, seed=stage.get('acting_seed', 1842))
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
        elif cinematic:
            delivery, speaker, gesture = 'natural', None, 'still'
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
                 dict(actor, **{key: values[key] for key in ('from_x','to_x','motion','walk_window',
                                                            'look_window','gesture_windows')
                               if key in values}) if values else actor)
        travel = {actor['id']: _walk_progress(at, actor['walk_window'])
                  if cinematic else movement for actor in resolved_actors}
        bodies={actor['id']:blend(actor['from_x'],actor['to_x'],travel[actor['id']]) for actor in resolved_actors}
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
            if cinematic and at >= actor['look_window'][0]:
                expression = actor.get('expression', 'relieved')
            performance=_pose(actor,bodies[identity],bodies.get(friend),prop,at,time_offset+at,travel[identity],
                              row,expression,beat,memory[identity],seeds[identity],
                              gesture if speaker==identity else 'still', cinematic=cinematic,
                              acting=acting_tracks[identity].at(at) if cinematic else None)
            draw.append(dict(actor,x=bodies[identity],body_pose=performance))
        prop=follow_hand(prop,draw)
        direction=dict(lead=(camera.get('state',{}).get('lead') if camera.get('active') else None) or shot['lead'],
                       speaker=speaker,camera=(camera.get('action') if camera.get('active') else None) or shot['camera'],
                        move=shot.get('move',stage['move']), shot_progress=phase,shot_id=shot_index,
                       travel=at if stage['action']=='walk_together' else 0.,
                       progress=at/duration if stage['action']=='walk_together' else 0.)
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
        handshake = [arm['end'] for character in actors for arm in character['body_pose']['arms']
                     if arm.get('handshake', 0.) >= .999]
        if handshake:
            if len(handshake) != 2 or hypot(*(a-b for a,b in zip(*handshake))) > 1.5:
                issue = 'Jabat tangan tidak mencapai satu titik kontak.'
            totals['handshake_frames'] += 1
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
