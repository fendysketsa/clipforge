"""Original Facebook Reel duration, pacing and narrative profiles."""
from copy import deepcopy
import math

VERSION=3
SHOT_SECONDS=10
SHOT_COUNTS=(6,7)
LEGACY_GENRES=('horror','comedy')
GENRES=(*LEGACY_GENRES,'family','worklife','adventure','mystery','animal','empathy','friendship')
LEGACY_BEATS=('Pembuka','Tokoh dan kebutuhan','Gangguan pertama','Tekanan meningkat',
       'Petunjuk yang terlewat','Pilihan tokoh','Pengungkapan','Akibat dan gema pembuka')
BEATS=('Kejadian pembuka','Tokoh dan masalah','Tekanan dan petunjuk',
       'Pilihan dan pengungkapan','Akibat dan gema pembuka')
FIXED_BEATS=('Kejadian pembuka dan masalah','Tindakan, petunjuk, dan pilihan','Pengungkapan dan akibat')
QC_CHECKS=('hook_clarity','story_complete','earned_reveal','meaningful_payoff',
           'rewatch_clue','genre_fit','natural_pacing')
NARRATIVE_FIELDS=('dramatic_question','opening_clue','reveal','meaningful_payoff','ending_echo')
LEGACY_PROFILE=dict(version=1,format='original_story_120',target_seconds=120,
             min_seconds=110,max_seconds=130,scene_count=8,min_words=290,max_words=350,
             min_shots=16,max_shots=24)
PROFILE=dict(version=2,format='original_story_60',target_seconds=60,
             min_seconds=58,max_seconds=62,scene_count=5,min_words=132,max_words=160,
             min_shots=10,max_shots=15)
FIXED_PROFILES={count:dict(version=VERSION,format=f'original_story_{count}_shots',target_seconds=count*SHOT_SECONDS,
    min_seconds=count*SHOT_SECONDS,max_seconds=count*SHOT_SECONDS,scene_count=len(FIXED_BEATS),
    min_words=12*count,max_words=24*count,min_shots=count,max_shots=count,shot_seconds=SHOT_SECONDS)
    for count in SHOT_COUNTS}
DEFAULT_PROFILE=FIXED_PROFILES[6]
MAX_REEL_SECONDS=FIXED_PROFILES[7]['max_seconds']
MIN_MOVING_SCENES=3
MAX_OPENING_SECONDS=5.5


def profile(kind,editorial,shot_count=6):
    return deepcopy(FIXED_PROFILES[shot_count]) if kind=='reel' and (editorial or {}).get('genre') in GENRES else None


def known(value):
    return value in (PROFILE,LEGACY_PROFILE,*FIXED_PROFILES.values())


def settings(plan):
    value=plan.get('storytelling')
    if value is None:return None
    genres=LEGACY_GENRES if value == LEGACY_PROFILE else GENRES
    if not known(value) or plan.get('kind')!='reel' or (plan.get('editorial') or {}).get('genre') not in genres:
        raise ValueError('Profil durasi Reel cerita tidak valid.')
    return value


def beats(profile):
    if profile.get('shot_seconds'):
        return FIXED_BEATS
    return BEATS if profile == PROFILE else LEGACY_BEATS


def bounds(plan):
    selected=settings(plan)
    return (selected['min_seconds'],selected['max_seconds']) if selected else (26,55)


def validate_story_beats(narrative):
    if not isinstance(narrative,dict) or any(not isinstance(narrative.get(k),str)
            or not 5<=len(narrative[k].strip())<=500 for k in
            NARRATIVE_FIELDS):
        raise ValueError('Cerita perlu pertanyaan, petunjuk, pengungkapan, makna dan gema pembuka.')


def validate_narrative(plan):
    profile=settings(plan)
    if not profile:return
    validate_story_beats((plan.get('production') or {}).get('narrative'))
    stages=plan.get('stages') or []
    opening_limit=11 if profile == PROFILE else 14
    if len(stages)!=profile['scene_count'] or (not profile.get('shot_seconds')
            and not 5<=len(stages[0]['text'].split())<=opening_limit):
        raise ValueError('Jumlah babak atau panjang pembuka Reel cerita tidak sesuai profil.')


def measured_tempo(seconds, target_seconds=PROFILE['target_seconds']):
    """Conform measured narration with a modest speed adjustment."""
    if not math.isfinite(seconds) or not .88<=seconds/target_seconds<=1.12:
        raise ValueError(f'Narasi terlalu jauh dari {target_seconds} detik. Sesuaikan panjang naskah.')
    return seconds/target_seconds
