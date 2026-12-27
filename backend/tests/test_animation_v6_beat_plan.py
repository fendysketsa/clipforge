from contextlib import nullcontext
import json

import pytest

from cinematic import v6_local
from cinematic.v6_beat_plan import BeatPlan, compile_beats
from cinematic.v6_cast import automatic_kit
from cinematic.v6_locomotion import facing_at, inspect_contacts, travel_at
from cinematic.v6_rig import prepare_cast
from cinematic.v6_schema import Character, Settings
from cinematic.v6_world import compile_story, sample


def raw_plan():
    return {
        'title':'Tiba Senja','genre':'Fantasi',
        'cast':[{'name':'Rani','anatomy':'rubah','appearance':'Bulu cokelat terang.'}],
        'scenes':[{'location':'pesisir','time_of_day':'senja','beats':[
            {'actor':1,'kind':'walk','origin':'right','destination':'center'},
            {'actor':1,'kind':'stop'},
            {'actor':1,'kind':'smile'},
        ]}],
    }


def test_compact_planner_maps_story_order_direction_and_duration_without_numeric_model_cues(monkeypatch, tmp_path):
    options = Settings(script='Rani dari kanan berjalan ke tengah, berhenti, lalu tersenyum.',
                       max_seconds=7,target_seconds=4)
    monkeypatch.setattr(v6_local,'generation_gpu',lambda **_:nullcontext())
    monkeypatch.setattr(v6_local,'select_model',lambda _:{'name':'local','size':1024,'license':'Apache-2.0'})
    monkeypatch.setattr(v6_local,'hardware',lambda _:{'ram_available_mib':5000,'gpus':[]})

    def chat(_, path, payload, **kwargs):
        assert path == '/api/chat' and kwargs['timeout']==125
        assert 'Beat' in payload['format']['$defs']
        return {'message':{'content':json.dumps(raw_plan())}}

    monkeypatch.setattr(v6_local,'local_json',chat)
    story, evidence = v6_local.plan_story(options,tmp_path,lambda:None,compact=True)
    assert evidence['strategy']=='beat_layout'
    plan=compile_story(story,options)
    scene,=plan['scenes']
    assert plan['frames']==96
    assert [cue['kind'] for cue in scene['cues']]==['walk','stop','smile']
    move,=scene['moves']
    assert move['origin'][0] > move['destination'][0]
    assert scene['snapshots'][-1]['actors']['a1']['emotion']=='warm'
    kit=automatic_kit(story.characters[0],0)
    rigs,cues,missing=prepare_cast(story,plan,{'a1':kit})
    assert not missing
    snapshot,_=sample(scene,move['start'])
    facing=facing_at(scene,snapshot,'a1',move['start'],kit)
    assert facing==-1 and travel_at(move,move['start'],(640,360),kit,facing)[1]>0
    after,_=sample(scene,scene['frames']-1)
    assert facing_at(scene,after,'a1',scene['frames']-1,kit)==-1
    issues,measure=inspect_contacts(plan,rigs,cues,(640,360),lambda:None)
    assert not issues and measure['samples']>0


def test_compact_planner_rejects_changed_quoted_dialogue():
    options=Settings(script='Rani berkata “Tunggu sebentar.”',max_seconds=7,target_seconds=4)
    data=raw_plan()
    data['scenes'][0]['beats']=[{'actor':1,'kind':'speak','text':'Ayo pergi.'}]
    with pytest.raises(ValueError,match='kutipan dialog'):
        compile_beats(BeatPlan.model_validate(data),options)


def test_cast_recognizes_model_species_descriptions_without_substituting_hybrids():
    def character(anatomy):
        return Character(id='person',name='Pemeran',anatomy=anatomy,appearance='Di pelataran.',
                         personality='Peka.',goal='Berhenti.')
    fox = automatic_kit(character('rubah berbulu tembaga'),0)
    human = automatic_kit(character('adult human, wears glasses'),0)
    assert fox is not None and len(fox.grounding.feet)==4
    assert human is not None and any(layer.id=='glasses' for layer in human.views[human.default_view].layers)
    assert automatic_kit(character('rubah berbulu tembaga antropomorfik'),0) is None
