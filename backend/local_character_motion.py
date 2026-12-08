"""Frame-aligned Indonesian speech and articulated poses for local cron Shorts."""
from __future__ import annotations

from contextlib import AbstractContextManager
import ctypes as c
from math import ceil, floor, pi, sin
from threading import Lock

import numpy as np

FPS = 30
VERSION = 1
_SYNTH_LOCK = Lock()
END_OF_EVENTS = 0
PHONEME_EVENT = 7
SYNCHRONOUS_AUDIO = 2
PHONEME_EVENTS_WITH_IPA = 0x0001 | 0x0002 | 0x8000
TEXT_UTF8 = 1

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

    def __enter__(self):
        _SYNTH_LOCK.acquire()
        try:
            self.lib = c.CDLL('libespeak-ng.so.1')
            self.lib.espeak_Initialize.argtypes = (c.c_int, c.c_int, c.c_char_p, c.c_int)
            self.lib.espeak_SetVoiceByName.argtypes = (c.c_char_p,)
            self.lib.espeak_SetSynthCallback.argtypes = (Callback,)
            self.lib.espeak_SetParameter.argtypes = (c.c_int, c.c_int, c.c_int)
            self.lib.espeak_Synth.argtypes = (c.c_char_p, c.c_size_t, c.c_uint, c.c_int,
                                            c.c_uint, c.c_uint, c.POINTER(c.c_uint), c.c_void_p)
            self.sample_rate = self.lib.espeak_Initialize(SYNCHRONOUS_AUDIO, 0, None, PHONEME_EVENTS_WITH_IPA)
            if self.sample_rate <= 0 or self.sample_rate % FPS:
                raise ValueError('Clock fonem eSpeak NG tidak tersedia pada 30 FPS.')
            self.callback = Callback(self._collect)
            self.lib.espeak_SetSynthCallback(self.callback)
            return self
        except BaseException:
            _SYNTH_LOCK.release()
            raise

    def __exit__(self, *exc):
        try:
            self.lib.espeak_Terminate()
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
                if event.type == PHONEME_EVENT:
                    self.phones.append((event.audio_ms / 1000, event.id.phoneme.decode('utf-8', errors='ignore')))
        return 0

    def speak(self, text, speaker):
        self.chunks = []
        self.phones = []
        # Use two individually recognizable synthetic timbres during dialogue.
        voice, pitch = {1: (b'id+f2', 53), 2: (b'id+f3', 62)}.get(speaker, (b'id', 48))
        if self.lib.espeak_SetVoiceByName(voice):
            raise ValueError('Suara narasi atau dialog lokal Indonesia belum terpasang.')
        self.lib.espeak_SetParameter(1, 151 if speaker else 155, 0)  # rate
        self.lib.espeak_SetParameter(3, pitch, 0)  # pitch
        data = text.encode('utf-8') + b'\0'
        status = self.lib.espeak_Synth(data, len(data), 0, 1, 0, TEXT_UTF8, None, None)
        if status or not self.chunks or not self.phones:
            raise ValueError('Audio dan fonem lokal tidak lengkap.')
        pcm = np.concatenate(self.chunks).astype(np.float32) / 32768
        return pcm, sorted(dict(self.phones).items())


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


def mouth_frames(audio, rate, phones, speaker):
    """Map real speech events to the same frame clock as the encoded PCM."""
    if not speaker:
        return [[0, 0, 0, 0] for _ in range(len(audio)//(rate//FPS))]
    samples_per_frame = rate//FPS
    positions = np.array([event[0] for event in phones])
    shapes = [viseme(event[1]) for event in phones]
    frames = []
    for index, samples in enumerate(audio.reshape(-1, samples_per_frame)):
        at = (index+.5)/FPS
        if np.sqrt(np.mean(samples*samples)) < .0026:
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
        frames.append([speaker, *(round(a+(b-a)*blend,3) for a,b in zip(previous,following))])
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
    listening = sum(row[0] not in (0,index+1) for row in sample)/len(sample)
    walking = actor['motion']=='walk' and actor['from_x'] != actor['to_x']
    feet = walking_pose(actor['from_x'], actor['to_x'], progress) if walking else [[-25,0],[25,0]]
    speech = index+1==speaker
    focus = scene['direction_frame']['lead']==actor['id']
    face_weight=ease(beat/.63)
    expressive=scene['direction_frame']['expression'] if focus else 'curious'
    tension={'worried':.84,'focused':.46,'curious':.18,'calm':.0,'relieved':-.52}.get(expressive,0.)*face_weight
    blink_phase=(t+index*1.17+.13*sin(t*.37+index))%(3.47+index*.39)
    eye=.19+.81*ease(abs(blink_phase-.10)/.10)
    partner = scene['actors'][1-index]
    toward = 1 if partner['to_x'] > actor['to_x'] else -1
    tilt=sin(t*1.8+index*.7)*.55+toward*2.5*listening
    return dict(feet=feet, mouth=[opening,rounding,spread] if speech else [0,0,0], speaking=speech,
                attention=round(look_at_partner,3), blink=round(eye,3), tension=round(tension,3), tilt=round(tilt,3),
                breath=round(sin(t*1.73+index*.92)*1.6,3), weight=round((feet[1][1]-feet[0][1])*.20,3))
