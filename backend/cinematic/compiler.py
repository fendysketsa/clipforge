"""Strict semantic action compiler; production never accepts arbitrary joint poses."""
from __future__ import annotations

from .motion3d import SUPPORTED, sample_action
from .schema import Storyboard


class UnsupportedAction(ValueError):
    pass


def compile_storyboard(storyboard: Storyboard) -> list[dict]:
    if storyboard.visual_style not in {'cinematic_3d_cartoon', 'cinematic_2d_cartoon'}:
        raise UnsupportedAction('Only the authored cinematic_3d_cartoon style is installed')
    shots = []
    last_bike = None
    origin = 0.
    companion = None
    for scene in storyboard.scenes:
        if len(set(scene.character_reference)) > 2:
            raise UnsupportedAction('This installed motion library supports at most two actors per shot')
        if any(frame.pose or frame.camera for frame in scene.action_keyframes):
            raise UnsupportedAction('Production accepts semantic actions, not LLM joint/camera coordinates')
        actions = scene.semantic_actions
        if actions:
            if len(actions) != 1:
                raise UnsupportedAction('One timed semantic clip per shot is currently supported; split this shot')
            semantic = actions[0]
            action, actor, partner = semantic.action, semantic.actor, semantic.partner
        else:
            # Compatibility with saved V1 storyboards: compile declared action vocabulary.
            declared = {frame.action for frame in scene.action_keyframes}
            if declared <= {'ride', 'pedal'}: action = 'ride'
            elif declared <= {'lose_balance', 'fall', 'land'} and 'fall' in declared: action = 'fall'
            elif declared <= {'kneel', 'stand', 'help_stand'} and 'stand' in declared: action = 'help_stand'
            elif len(declared) == 1: action = next(iter(declared))
            else: raise UnsupportedAction(f'Scene {scene.scene_id}: split incompatible actions {sorted(declared)}')
            actor = scene.character_reference[0]
            partner = scene.character_reference[1] if len(scene.character_reference)>1 else None
        if action not in SUPPORTED:
            raise UnsupportedAction(f'Scene {scene.scene_id}: unsupported action {action!r}')
        refs = {item.id for item in storyboard.characters}
        if actor not in refs or (partner and partner not in refs):
            raise UnsupportedAction('Semantic clip references an unknown actor')
        if action == 'help_stand' and (not partner or actor == partner):
            raise UnsupportedAction('help_stand needs two distinct character identities')
        if actions:
            semantic = actions[0]
            if semantic.speed != 'moderate':
                raise UnsupportedAction('This motion library currently supports moderate speed only')
            required = {'hands_on_handlebars','feet_on_pedals','pelvis_on_seat','wheel_speed_synchronized'}
            if action in {'ride','pedal','lose_balance'}:
                if semantic.target != 'bicycle_01' or not required <= set(semantic.constraints):
                    raise UnsupportedAction('Riding requires bicycle_01 and all four contact constraints')
            elif semantic.target is not None:
                raise UnsupportedAction(f'Object attachment {semantic.target!r} has no controller for {action}')
        if shots:
            if action in {'ride','pedal','lose_balance'}: origin += .18
            elif action=='help_stand': origin -= .55
        shot = dict(scene_id=scene.scene_id, action=action, actor=actor, partner=partner,
                    duration=scene.duration, origin=origin, camera=scene.camera_angle,
                    movement=scene.camera_movement, narration=scene.narration,
                    location=scene.location, emotion=scene.character_emotion, persist_bike=last_bike, companions={})
        if companion and partner:
            # Keep both characters in the payoff, close enough for a conversation.
            shot['companions']={}
            from .motion3d import skeleton
            helper=skeleton((origin-1.1,.15,1.265),scale=1.15,emotion=-.6)
            shot['companions']['c2']=helper
            shot['camera']='wide'
        from .director import _scene_kind
        shot['environment'] = _scene_kind(scene.location)
        if shot['environment'] not in {'street','park'}:
            raise UnsupportedAction(f'Environment {scene.location!r} has no installed production asset pack')
        if shots and shots[0]['environment'] != shot['environment']:
            raise UnsupportedAction('Changing environment packs within one film is not yet supported')
        shots.append(shot)
        end=sample_action(action, scene.duration, scene.duration, origin)
        if end['bike'] and action in {'fall','land'} and last_bike:
            end['bike']['x']=last_bike['x']
            end['bike']['y']=last_bike['y']
        last_bike=end['bike'] or last_bike
        origin=end['actors']['c1']['joints']['pelvis'][0]
        if action=='help_stand': companion=partner
    return shots
