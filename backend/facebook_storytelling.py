"""Two-minute original Facebook Reels; legacy short and Story plans stay bounded."""
from copy import deepcopy
import math

VERSION=1
GENRES=('horror','comedy')
BEATS=('Pembuka','Tokoh dan kebutuhan','Gangguan pertama','Tekanan meningkat',
       'Petunjuk yang terlewat','Pilihan tokoh','Pengungkapan','Akibat dan gema pembuka')
QC_CHECKS=('hook_clarity','story_complete','earned_reveal','meaningful_payoff',
           'rewatch_clue','genre_fit','natural_pacing')
PROFILE=dict(version=VERSION,format='original_story_120',target_seconds=120,
             min_seconds=110,max_seconds=130,scene_count=8,min_words=290,max_words=350,
             min_shots=16,max_shots=24)


def profile(kind,editorial):
    return deepcopy(PROFILE) if kind=='reel' and (editorial or {}).get('genre') in GENRES else None


def settings(plan):
    value=plan.get('storytelling')
    if value is None:return None
    if value!=PROFILE or plan.get('kind')!='reel' or (plan.get('editorial') or {}).get('genre') not in GENRES:
        raise ValueError('Profil Reel cerita dua menit tidak valid; jangan memperpanjang format lain.')
    return value


def bounds(plan):
    selected=settings(plan)
    return (selected['min_seconds'],selected['max_seconds']) if selected else (26,55)


def validate_narrative(plan):
    if not settings(plan):return
    narrative=(plan.get('production') or {}).get('narrative')
    if not isinstance(narrative,dict) or any(not isinstance(narrative.get(k),str)
            or not 5<=len(narrative[k].strip())<=500 for k in
            ('dramatic_question','opening_clue','reveal','meaningful_payoff','ending_echo')):
        raise ValueError('Cerita dua menit perlu pertanyaan, petunjuk, pengungkapan, makna dan gema pembuka.')
    stages=plan.get('stages') or []
    if len(stages)!=len(BEATS) or not 5<=len(stages[0]['text'].split())<=14:
        raise ValueError('Delapan babak dengan pembuka singkat wajib tersedia.')


def measured_tempo(seconds):
    """Reach 120 seconds only with a modest natural narration-speed adjustment."""
    if not math.isfinite(seconds) or not .88<=seconds/120<=1.12:
        raise ValueError('Narasi terlalu jauh dari dua menit; perbaiki naskah, jangan isi durasi dengan pengulangan.')
    return seconds/120
