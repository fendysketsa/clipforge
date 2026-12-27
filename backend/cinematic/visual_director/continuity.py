"""Continuity Engine: persistent visual state and constraints between scenes."""
from __future__ import annotations

from .schemas import SceneVisualContract, CharacterBible, EnvironmentBible

HAND_PROPS = ('joran', 'lentera', 'dokumen', 'tas', 'payung', 'tongkat', 'buku')


def build_states(contracts: list[SceneVisualContract],
                 character_bibles: dict[str, CharacterBible],
                 environment_bibles: dict[str, EnvironmentBible]) -> tuple[list[dict], list[list[str]]]:
    """Return per-scene state snapshots and continuity constraints for the next scene."""
    state = {'actors': {}, 'props': {}, 'environment': None, 'lighting': None, 'camera': None}
    states, constraints = [], []
    for index, contract in enumerate(contracts):
        env = environment_bibles.get(contract.location_id)
        environment = dict(location=contract.location_id, time_of_day=contract.time_of_day,
                           weather=contract.weather, atmosphere=env.architecture if env else '')
        state['environment'] = environment
        state['lighting'] = contract.lighting
        state['camera'] = contract.camera_shot
        for cid in contract.characters:
            bible = character_bibles.get(cid)
            held = next((p.held_object for p in contract.character_positions if p.character_id == cid), None)
            pose = next((p.pose for p in contract.character_positions if p.character_id == cid), 'standing')
            gaze = next((g.target for g in contract.gaze_targets if g.character_id == cid), '')
            expression = next((e.expression for e in contract.facial_expressions if e.character_id == cid), '')
            state['actors'][cid] = dict(
                location=contract.location_id, pose=pose, outfit=bible.outfit if bible else '',
                outfit_color=bible.outfit_color if bible else '', emotion=expression, gaze=gaze,
                held=held, scale=next((p.scale for p in contract.character_positions if p.character_id == cid), 0.85))
        for prop in contract.required_props:
            holder = next((cid for cid in contract.characters
                           if any(p.held_object == prop for p in contract.character_positions if p.character_id == cid)), None)
            state['props'][prop] = dict(holder=holder, location=contract.location_id, visible=True)
        snapshot = {
            'scene_id': contract.scene_id, 'characters': {k: dict(v) for k, v in state['actors'].items()},
            'props': {k: dict(v) for k, v in state['props'].items()},
            'environment': dict(state['environment']), 'lighting': state['lighting'],
            'camera': state['camera'],
        }
        states.append(snapshot)
        next_constraints = []
        if index + 1 < len(contracts):
            for cid in contract.characters:
                actor = state['actors'][cid]
                next_constraints.append(
                    f'Karakter {character_bibles[cid].name if cid in character_bibles else cid} tetap memakai pakaian '
                    f'{actor["outfit"]} ({actor["outfit_color"]}) dan proporsi tubuh yang sama.')
                if actor['held']:
                    next_constraints.append(
                        f'{character_bibles[cid].name if cid in character_bibles else cid} tetap memegang '
                        f'{actor["held"]} sampai ada aksi yang menjelaskan perpindahan.')
                next_constraints.append(
                    f'Karakter {character_bibles[cid].name if cid in character_bibles else cid} tetap di lokasi '
                    f'{actor["location"]} kecuali adegan berikut menunjukkan pindah.')
            next_constraints.append(f'Pencahayaan tetap: {state["lighting"]}.')
            next_constraints.append(f'Suasana lingkungan tetap: {state["environment"]["time_of_day"]}, '
                                    f'{state["environment"]["weather"]}.')
            next_constraints.append('Arah kamera dan framing tetap konsisten dengan adegan sebelumnya.')
        constraints.append(next_constraints)
    return states, constraints


def detect_conflicts(contracts: list[SceneVisualContract], states: list[dict]) -> list[dict]:
    issues = []
    for index in range(1, len(contracts)):
        previous, current = states[index - 1], states[index]
        for cid, actor in current['characters'].items():
            if cid in previous['characters']:
                prev_actor = previous['characters'][cid]
                if actor['held'] != prev_actor['held'] and not any(
                        action.character_id == cid and action.action.casefold().startswith(('letak', 'serah', 'ambil', 'pegang', 'pass'))
                        for action in current_scene_actions(contracts[index])):
                    issues.append(dict(scene_id=current['scene_id'], type='prop_handoff_unexplained',
                                       detail=f'{cid} berubah pegangan tanpa aksi yang menjelaskan'))
        if current['environment']['location'] != previous['environment']['location']:
            # location change is allowed, but characters must be present in the new scene
            pass
    return issues


def current_scene_actions(contract: SceneVisualContract):
    return contract.character_actions
