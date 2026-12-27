"""Small semantic plan for local models; timing and stage positions are compiled."""
from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import Field

from .v6_schema import Character, Contract, Description, Label, Story
from .v6_world import compile_story

Side = Literal['left', 'center', 'right']
SIDES = {'left': .21, 'center': .5, 'right': .79}
TRAVEL = {'walk', 'run', 'move'}
REACTION = {'smile', 'frown', 'speak'}
TIMESTAMP = re.compile(r'\b(?:detik|frame|second)\s+\d+|\b\d+(?:[.,]\d+)?\s*(?:s|detik)\s*(?:-|–|hingga|sampai)\b',re.I)


class Person(Contract):
    name: Label
    anatomy: Label
    appearance: Label


class Beat(Contract):
    actor: Annotated[int, Field(ge=1, le=24)]
    kind: Literal['walk','run','move','stop','idle','smile','frown','speak','other']
    origin: Side | None = None
    destination: Side | None = None
    text: Description | None = None


class SceneBeat(Contract):
    location: Label
    time_of_day: Label | None = None
    beats: list[Beat] = Field(min_length=1,max_length=24)


class BeatPlan(Contract):
    title: Label
    genre: Label
    cast: list[Person] = Field(min_length=1,max_length=24)
    scenes: list[SceneBeat] = Field(min_length=1,max_length=12)


def _scene_clock(plan, options):
    fps = options.fps
    events = [sum(2 if beat.kind in TRAVEL or beat.kind == 'speak' else 1
                  for beat in scene.beats) for scene in plan.scenes]
    frames = (options.target_seconds or min(options.max_seconds, max(4, sum(events))))*fps
    starts = [round(frames*sum(events[:index])/sum(events)) for index in range(len(events)+1)]
    return [(stop-start)/fps for start,stop in zip(starts,starts[1:])]


def _position(side, actor):
    return [SIDES[side], .60+(actor-1)%3*.075]


def compile_beats(plan, options):
    if any(beat.kind=='other' for scene in plan.scenes for beat in scene.beats):
        raise ValueError('Naskah memerlukan detail aksi yang tidak tersedia di perencana ringkas.')
    quoted = re.findall(r'["“]([^"”\n]+)["”]', options.script)
    supplied = [beat.text for scene in plan.scenes for beat in scene.beats if beat.kind=='speak']
    if quoted and [item.strip() for item in quoted] != supplied:
        raise ValueError('Urutan dan teks kutipan dialog harus tetap sama.')
    # Explicit cue timestamps belong to the full planner. The compact route
    # does not reinterpret exact timing as generic beat weights.
    if TIMESTAMP.search(options.script):
        raise ValueError('Naskah memakai timestamp cue eksplisit.')

    cast = [Character(id=f'a{index}', **person.model_dump(), personality='Sesuai tindakan dalam naskah.',
                      goal='Sesuai beat yang direncanakan.')
            for index,person in enumerate(plan.cast,1)]
    locations, positions, scenes = {}, {}, []
    for scene_index,(source,length) in enumerate(zip(plan.scenes,_scene_clock(plan,options),strict=True),1):
        weights = [2 if beat.kind in TRAVEL or beat.kind=='speak' else 1 for beat in source.beats]
        total = sum(weights)+.7
        clock = .25
        placements, actions, dialogue, roster = {},[],[],[]
        for index,(beat,weight) in enumerate(zip(source.beats,weights,strict=True),1):
            if beat.actor>len(cast):
                raise ValueError('Beat merujuk pemeran yang tidak terdaftar.')
            actor = cast[beat.actor-1].id
            if actor not in roster:
                roster.append(actor)
                if locations.get(actor) != source.location:
                    if beat.kind in TRAVEL and beat.origin is None:
                        raise ValueError(f'{source.location}: perjalanan pertama perlu titik asal.')
                    positions[actor] = _position(beat.origin or ('left' if len(roster)%2 else 'right'),beat.actor)
                    placements[actor] = positions[actor]
                    locations[actor] = source.location
            start, end = clock*length/total, (clock+weight)*length/total
            clock += weight
            if beat.kind == 'speak':
                if not beat.text:
                    raise ValueError('Beat dialog tidak memiliki teks.')
                dialogue.append(dict(actor=actor,text=beat.text,start=start,end=end))
                continue
            fields = {}
            if beat.kind in TRAVEL:
                if beat.destination is None:
                    raise ValueError(f'{source.location}: perjalanan tidak memiliki tujuan.')
                if beat.origin is not None and _position(beat.origin,beat.actor) != positions[actor]:
                    raise ValueError(f'{source.location}: asal beat tidak cocok dengan posisi pemeran.')
                position = _position(beat.destination,beat.actor)
                if position==positions[actor]:
                    raise ValueError(f'{source.location}: asal dan tujuan perjalanan sama.')
                fields['position'] = positions[actor] = position
            actions.append(dict(id=f's{scene_index}_b{index}',actor=actor,kind=beat.kind,start=start,end=end,**fields))

        shots = [dict(id='establish',framing='wide',purpose='Baca posisi awal dan perubahan tindakan.')]
        last = source.beats[-1]
        if last.kind in REACTION and length>=2 and len(source.beats)>1:
            shots[0]['weight'] = sum(weights[:-1])+.25
            shots.append(dict(id='reaction',framing='reaction',subject=cast[last.actor-1].id,
                              weight=weights[-1]+.45,purpose='Tahan pada perubahan ekspresi atau ujaran.'))
        scenes.append(dict(id=f'scene_{scene_index}',title=source.location,location=source.location,
                           purpose='Peragakan beat naskah secara berurutan.',seconds=length,time_of_day=source.time_of_day,
                           actors=roster,placements=[dict(actor=actor,position=point) for actor,point in placements.items()],
                           actions=actions,dialogue=dialogue,shots=shots))
    # The scene clock already sums to the requested target, including holds.
    story = Story(title=plan.title, genre=plan.genre, theme=plan.title, arc='Urutan kejadian naskah.',
                  characters=cast,scenes=scenes)
    compile_story(story,options)
    return story


def request(options, model, device, context_size, chat, check_cancel):
    system = (
        'Ekstrak kronologi naskah ke JSON ringkas. Jangan menambah kejadian atau tokoh. '
        'cast memuat nama, anatomi spesifik, rupa singkat. Gabungkan beat di tempat yang sama dalam satu scene; '
        'jangan pecah scene untuk berhenti atau tersenyum. actor adalah nomor cast mulai 1. '
        'walk/run/move: origin dan destination memakai left, center, right sesuai arah masuk dan tujuan. '
        'stop, smile dan frown adalah beat terpisah bila dinyatakan. speak menyalin dialog persis di text. '
        'Aksi atau interaksi benda yang tidak dapat ditulis dengan jenis yang tersedia harus ditandai other, '
        'jangan dihapus atau dilebur menjadi idle. Abaikan kolom opsional yang tidak perlu.'
    )
    config = dict(temperature=0,seed=options.seed,num_ctx=context_size,num_predict=min(1536,context_size//2))
    if device=='cpu':
        config['num_gpu']=0
    raw = chat({
        'model': model['name'], 'stream': False, 'format': BeatPlan.model_json_schema(),
        'keep_alive': 0, 'think': False, 'options': config,
        'messages': [{'role':'system','content':system},{'role':'user','content':options.script}],
    }, check_cancel)
    return compile_beats(BeatPlan.model_validate_json(raw['message']['content']),options)
