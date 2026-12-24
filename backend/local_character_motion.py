"""Frame-aligned Indonesian speech and articulated poses for local cron Shorts."""
from __future__ import annotations

from contextlib import AbstractContextManager
import ctypes as c
from math import ceil, floor, pi, sin
from threading import Lock

import numpy as np

FPS = 30
ANIMATION_FPS = 60
VERSION = 1
_SYNTH_LOCK = Lock()
END_OF_EVENTS = 0
WORD_EVENT = 1
PHONEME_EVENT = 7
SYNCHRONOUS_AUDIO = 2
PHONEME_EVENTS_WITH_IPA = 0x0001 | 0x0002 | 0x8000
TEXT_UTF8 = 1
CAST_VOICES = {
    'male': ((b'id+m1', 43), (b'id+m2', 53), (b'id+m3', 58)),
    'female': ((b'id+f2', 56), (b'id+f3', 63), (b'id+f4', 68)),
}

# The public eSpeak NG sound callback ABI remains unchanged in apt's package.
class EventValue(c.Union):
    _fields_ = [('number', c.c_int), ('name', c.c_char_p), ('phoneme', c.c_char * 8)]


class SpeechEvent(c.Structure):
    _fields_ = [('type', c.c_int), ('utterance', c.c_uint), ('character', c.c_int),
                ('length', c.c_int), ('audio_ms', c.c_int), ('sample', c.c_int),
                ('user_data', c.c_void_p), ('id', EventValue)]


Callback = c.CFUNCTYPE(c.c_int, c.POINTER(c.c_short), c.c_int, c.POINTER(SpeechEvent))


class LocalSpeech(AbstractContextManager):
    """Take speech samples and IPA events from the same offline synthesizer."""

    _runtime = None

    @staticmethod
    def _initialize():
        lib = c.CDLL('libespeak-ng.so.1')
        lib.espeak_Initialize.argtypes = (c.c_int, c.c_int, c.c_char_p, c.c_int)
        lib.espeak_SetVoiceByName.argtypes = (c.c_char_p,)
        lib.espeak_SetSynthCallback.argtypes = (Callback,)
        lib.espeak_SetParameter.argtypes = (c.c_int, c.c_int, c.c_int)
        lib.espeak_Synth.argtypes = (c.c_char_p, c.c_size_t, c.c_uint, c.c_int,
                                    c.c_uint, c.c_uint, c.POINTER(c.c_uint), c.c_void_p)
        sample_rate = lib.espeak_Initialize(SYNCHRONOUS_AUDIO, 0, None, PHONEME_EVENTS_WITH_IPA)
        if sample_rate <= 0 or sample_rate % FPS:
            raise ValueError('Clock fonem eSpeak NG tidak tersedia pada 30 FPS.')
        return lib, sample_rate

    def __enter__(self):
        _SYNTH_LOCK.acquire()
        try:
            # Reinitializing eSpeak can deadlock at the second Terminate call.
            if LocalSpeech._runtime is None:
                LocalSpeech._runtime = self._initialize()
            self.lib, self.sample_rate = LocalSpeech._runtime
            self.callback = Callback(self._collect)
            self.lib.espeak_SetSynthCallback(self.callback)
            return self
        except BaseException:
            _SYNTH_LOCK.release()
            raise

    def __exit__(self, *exc):
        try:
            self.lib.espeak_SetSynthCallback(Callback())
            self.callback = None
        finally:
            _SYNTH_LOCK.release()
        return False

    def _collect(self, pcm, size, events):
        if pcm and size:
            self.chunks.append(np.ctypeslib.as_array(pcm, shape=(size,)).copy())
        if events:
            for i in range(512):
                event = events[i]
                if event.type == END_OF_EVENTS:
                    break
                if event.type == WORD_EVENT and event.length:
                    self.word_events.append((event.character - 1, event.length, event.audio_ms / 1000))
                if event.type == PHONEME_EVENT:
                    self.phones.append((event.audio_ms / 1000, event.id.phoneme.decode('utf-8', errors='ignore')))
        return 0

    def speak(self, text, speaker, *, profile=None, delivery='natural'):
        from story_performance import PROSODY

        self.chunks = []
        self.phones = []
        self.word_events = []
        # Use two individually recognizable synthetic timbres during dialogue.
        voice, pitch = profile or {1: (b'id+f2', 53), 2: (b'id+f3', 62)}.get(speaker, (b'id', 48))
        if self.lib.espeak_SetVoiceByName(voice):
            raise ValueError('Suara narasi atau dialog lokal Indonesia belum terpasang.')
        speed, pitch_delta, pitch_range, gain = PROSODY[delivery]
        self.lib.espeak_SetParameter(1, speed if speaker or delivery != 'natural' else 148, 0)
        self.lib.espeak_SetParameter(3, pitch + pitch_delta, 0)
        self.lib.espeak_SetParameter(4, pitch_range, 0)
        data = text.encode('utf-8') + b'\0'
        status = self.lib.espeak_Synth(data, len(data), 0, 1, 0, TEXT_UTF8, None, None)
        if status or not self.chunks or not self.phones:
            raise ValueError('Audio dan fonem lokal tidak lengkap.')
        pcm = np.concatenate(self.chunks).astype(np.float32) / 32768
        return pcm * gain, sorted(dict(self.phones).items())


def split_speakers(narration, dialogue):
    """Keep precisely authored dialogue on its own voice and mouth track."""
    spans = []
    for line in dialogue:
        text = line['text']
        start = narration.find(text)
        if start < 0 or narration.find(text, start+len(text)) >= 0:
            raise ValueError('Dialog harus muncul tepat sekali dalam narasi adegan.')
        spans.append((start, start+len(text), line['speaker']))
    cursor = 0
    parts = []
    for start, end, speaker in sorted(spans):
        if start < cursor:
            raise ValueError('Dialog saling tumpang tindih.')
        if lead := narration[cursor:start].strip(' \t“”"'):
            parts.append((0, lead))
        parts.append((speaker, narration[start:end]))
        cursor = end
    if end := narration[cursor:].strip(' \t“”"'):
        parts.append((0, end))
    return parts


def viseme(phone):
    """Stylized 2D mouth shapes in opening, rounding and spread channels."""
    phone = phone.strip('ˈˌː ').casefold()
    if not phone or phone.startswith(('_','p','b','m')):
        return (.02, .0, .17 if phone and not phone.startswith('_') else .0)
    if phone.startswith(('u','ʊ','o','ɔ','w')):
        return (.58, .88, .05)
    if phone.startswith(('i','ɪ','e','ɛ','j')):
        return (.42, .0, .85)
    if phone.startswith(('a','ɑ','ɐ','æ')):
        return (.96, .08, .48)
    if phone.startswith(('f','v')):
        return (.16, .0, .65)
    return (.27, .13, .25)


FILM_VISEMES = {
    'rest': (0., 0., 0.), 'closed': (.025, 0., .21),
    'a': (.96, .08, .48), 'e': (.56, .08, .76),
    'i': (.36, 0., .93), 'o': (.63, .74, .14), 'u': (.36, .96, .05),
    'labiodental': (.16, .04, .69), 'dental': (.24, .06, .60),
    'sibilant': (.24, .12, .83), 'palatal': (.35, .61, .27),
    'tongue': (.45, .18, .55), 'back': (.30, .17, .37),
}


def film_viseme(phone):
    key = phone.strip('ˈˌːˑ ').casefold()
    families = (
        (('_',), 'rest'), (('p','b','m'), 'closed'), (('a','ɑ','ɐ','æ'), 'a'),
        (('e','ɛ','ə','ɜ'), 'e'), (('i','ɪ','y','j'), 'i'), (('o','ɔ'), 'o'),
        (('u','ʊ','w'), 'u'), (('f','v'), 'labiodental'), (('t','d','θ','ð'), 'dental'),
        (('s','z'), 'sibilant'), (('ʃ','ʒ','c','ɟ'), 'palatal'), (('l','r','ɹ','n','ɲ'), 'tongue'),
    )
    if not key:
        return FILM_VISEMES['rest']
    return next((FILM_VISEMES[name] for prefixes, name in families if key.startswith(prefixes)),
                FILM_VISEMES['back'])


def mouth_frames(audio, rate, phones, speaker, *, fps=FPS, film=False):
    """Map real speech events to the same frame clock as the encoded PCM."""
    if not speaker:
        return [[0, 0, 0, 0] for _ in range(len(audio)//(rate//fps))]
    samples_per_frame = rate//fps
    positions = np.array([event[0] for event in phones])
    shapes = [(film_viseme if film else viseme)(event[1]) for event in phones]
    envelopes = np.sqrt(np.mean(audio.reshape(-1, samples_per_frame)**2, axis=1))
    frames = []
    for index, energy in enumerate(envelopes):
        at = (index+.5)/fps
        if energy < .0026:
            frames.append([0, 0, 0, 0])
            continue
        current = int(positions.searchsorted(at, side='right'))-1
        if current < 0:
            frames.append([0, 0, 0, 0])
            continue
        previous = shapes[current]
        following = shapes[min(current+1, len(shapes)-1)]
        blend = max(0., min(1., 1-(positions[min(current+1,len(shapes)-1)]-at)/.029)) if current+1<len(shapes) else 0.
        # A short blend avoids hard popping between vowel shapes. Silent frames
        # and bilabial closures stay closed, including between separate lines.
        if film:
            blend = ease(blend)
            gain = .44+.56*ease((energy-.0026)/.023)
        else:
            gain = 1
        frames.append([speaker, *(round(float((a+(b-a)*blend)*gain),3) for a,b in zip(previous,following))])
    return frames


def ease(x):
    x = max(0., min(1., x))
    return x*x*(3-2*x)


def walking_pose(start, end, progress):
    """Advance alternating swing feet around world-space planted contacts."""
    if start == end:
        return [[-25,0],[25,0]]
    cycle_count = max(1, ceil(abs(end-start)/66))
    cycle = max(0., min(1., progress)) * cycle_count
    done = floor(cycle)
    fraction = cycle-done
    center = start+(end-start)*progress
    steps = (end-start)/cycle_count
    feet = []
    for side, sign in enumerate((-1,1)):
        phase = max(0., min(1., fraction*2-side))
        absolute = start+sign*25+steps*(done+ease(phase))
        lift = sin(pi*phase)**2 * 16
        feet.append([round(absolute-center,3), round(lift,3)])
    return feet


def pose(scene, actor, index, stage, t, progress):
    beat = max(0., t-stage['start'])
    local_frame = min(len(stage['speech_frames'])-1, max(0, round(beat*FPS)))
    speaker, opening, rounding, spread = stage['speech_frames'][local_frame]
    sample = stage['speech_frames'][max(0,local_frame-5):local_frame+6]
    look_at_partner = sum(row[0]!=0 for row in sample)/len(sample)
    speaker_id = actor.get('speaker', index+1)
    listening = sum(row[0] not in (0,speaker_id) for row in sample)/len(sample)
    walking = actor['motion']=='walk' and actor['from_x'] != actor['to_x']
    feet = walking_pose(actor['from_x'], actor['to_x'], progress) if walking else [[-25,0],[25,0]]
    speech = speaker_id==speaker
    direction = scene['direction_frame']
    focus = direction.get('speaker', direction['lead'])==actor['id']
    face_weight=ease(beat/.63)
    expressive=direction['expression'] if focus else 'curious'
    tension={'worried':.84,'focused':.46,'curious':.18,'calm':.0,'relieved':-.52}.get(expressive,0.)*face_weight
    blink_phase=(t+index*1.17+.13*sin(t*.37+index))%(3.47+index*.39)
    eye=.19+.81*ease(abs(blink_phase-.10)/.10)
    partner = next((other for other in scene['actors'] if other['id'] != actor['id']), None)
    toward = (1 if partner['to_x'] > actor['to_x'] else -1) if partner else 0
    tilt=sin(t*1.8+index*.7)*.55+toward*2.5*listening
    return dict(feet=feet, mouth=[opening,rounding,spread] if speech else [0,0,0], speaking=speech,
                attention=round(look_at_partner,3), blink=round(eye,3), tension=round(tension,3), tilt=round(tilt,3),
                breath=round(sin(t*1.73+index*.92)*1.6,3), weight=round((feet[1][1]-feet[0][1])*.20,3))
