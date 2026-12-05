"""Topic-independent performance contract for the local neural motion provider."""
import re

VERSION = 1
FIELDS = ('objective', 'emotion', 'action', 'initial_pose', 'final_pose',
          'object_interaction', 'environment_motion', 'lighting', 'sound_effects')
CAMERAS = dict(hold='fixed camera with intentional composition',
              push_in='subtle motivated dolly-in toward the action',
              pull_out='subtle dolly-out revealing the consequence',
              pan_left='gentle tracking toward the left, no sudden recentering',
              pan_right='gentle tracking toward the right, no sudden recentering')


def schema():
    return dict(objective='English concrete story purpose of this shot',
                emotion='English visible emotion, or mechanical state for an object',
                action='English one physical action grounded in narration',
                initial_pose='English physically achievable starting pose/state',
                final_pose='English resulting pose/state after that action',
                object_interaction='English contact and material response, or none',
                environment_motion='English motivated ambient movement, or still environment',
                lighting='English fixed motivated light, exposure, white balance, skin tone',
                sound_effects='none|fabric rustle|sewing machine|footsteps|wind|rain|water',
                transition='cut')


def validate_scene(scene):
    previous_light = None
    for shot in scene['shots']:
        if not isinstance(shot, dict) or shot.get('camera') not in CAMERAS:
            raise ValueError('Kamera performance tidak valid.')
        performance = shot.get('performance')
        if not isinstance(performance, dict):
            raise ValueError('Arahan performance per shot belum lengkap.')
        for field in FIELDS:
            value = performance.get(field)
            if (not isinstance(value, str) or not 3 <= len(value.strip()) <= 180
                    or re.search(r'[\x00-\x1f<>]', value)):
                raise ValueError('Arahan performance tidak valid: ' + field)
        if performance.get('transition') not in ('cut', 'match_cut'):
            raise ValueError('Transisi karakter harus cut; crossfade/morphing tidak diperbolehkan.')
        if previous_light is not None and performance['lighting'] != previous_light:
            raise ValueError('Pencahayaan harus terkunci dalam satu scene.')
        previous_light = performance['lighting']
        motion_prompt(shot)  # Bound the actual provider request before TTS.


def motion_prompt(shot):
    performance = shot.get('performance')
    if not performance:
        return shot['motion_prompt']
    parts = ['One continuous shot. ' + performance['objective'], 'Continuous motion throughout the shot, with anticipation, '
             'weight transfer and restrained follow-through; preserve reference identity and clothes.']
    for field in ('emotion', 'action', 'initial_pose', 'final_pose', 'object_interaction',
                  'environment_motion', 'lighting'):
        parts.append(field.replace('_', ' ') + ': ' + performance[field])
    parts.append('Camera: ' + CAMERAS[shot['camera']])
    value = '. '.join(parts)
    if len(value) > 1600:
        raise ValueError('Arahan gerak gabungan melebihi batas provider; ringkas performance.')
    return value
