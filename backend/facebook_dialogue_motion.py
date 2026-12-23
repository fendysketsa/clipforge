"""2D facial animation driven by Indonesian text, neural word timings and PCM."""
from __future__ import annotations

import asyncio
from pathlib import Path
import re
import sys
import wave

import cv2
import numpy as np
from PIL import Image

from facebook_lip_contour import LipContour, POSES
from facebook_eye_blink import EyeBlink

VERSION = 4
EMOTIONS = ('neutral', 'happy', 'worried', 'firm', 'sad', 'surprised', 'shout')
# Shape zero uses the original closed artwork. Shape one marks lip closures
# during voiced words, which still differ from zero in the facial performance.
SHAPES = ('rest', 'closed', 'open', 'wide', 'round', 'soft', 'teeth',
          'shout_open', 'shout_wide', 'shout_round')
SHOUT_STRENGTH = {'shout_open': 1.75, 'shout_wide': 2.2, 'shout_round': 1.65}
APERTURE_SCALES = (1., .84)


async def save_word_speech(text, voice, rate, audio, subtitle, delivery='neutral', *,
                           pitch=None, volume=None):
    import edge_tts

    prosody = dict(pitch='+12Hz', volume='+15%') if delivery=='shout' else {}
    if pitch is not None:
        prosody['pitch'] = pitch
    if volume is not None:
        prosody['volume'] = volume
    talk=edge_tts.Communicate(text,voice,rate=rate,boundary='WordBoundary',**prosody)
    cues=edge_tts.SubMaker()
    with Path(audio).open('wb') as stream:
        async for message in talk.stream():
            if message['type']=='audio':
                stream.write(message['data'])
            elif message['type']=='WordBoundary':
                cues.feed(message)
    if not cues.cues:
        raise ValueError('TTS neural tidak mengembalikan timing kata.')
    Path(subtitle).write_text(cues.get_srt(),encoding='utf-8')


def word_shapes(text):
    """Approximate Indonesian articulations within each measured word."""
    shapes=[]
    for sound in re.findall(r'ng|ny|kh|sy|[a-z]',text.casefold()):
        if sound in 'mbp': shape='closed'
        elif sound=='a': shape='open'
        elif sound in 'iey': shape='wide'
        elif sound in 'ouw': shape='round'
        elif sound in 'fv': shape='teeth'
        else: shape='soft'
        if not shapes or shapes[-1]!=shape:shapes.append(shape)
    return shapes or ['soft']


def bind_audio_motion(plan, path, fps):
    """Save reproducible frame poses against the same PCM that enters the mix."""
    with wave.open(str(path),'rb') as stream:
        if stream.getsampwidth()!=2 or stream.getnchannels()!=1:
            raise ValueError('Animasi dialog membutuhkan PCM mono terukur.')
        rate=stream.getframerate()
        pcm=np.frombuffer(stream.readframes(stream.getnframes()),dtype='<i2').astype(np.float32)
    for turn in plan['dialogue_timing']:
        if turn['speaker']=='NARRATOR':continue
        start,end=round(turn['start']*fps),round(turn['end']*fps)
        poses=np.zeros(end-start,dtype=np.uint8)
        utterance=pcm[round(start*rate/fps):round(end*rate/fps)]
        shout=turn.get('delivery')=='shout' and len(utterance)>0
        accent_floor=max(72.,.35*float(np.percentile(np.abs(utterance),90))) if shout else 0.
        for word in turn['words']:
            begin,finish=word['start'],word['end']
            left,right=max(start,round(begin*fps)),min(end,round(finish*fps))
            shapes=word_shapes(word['text'])
            for frame in range(left,right):
                offset=max(0,round(frame*rate/fps)); stop=min(len(pcm),round((frame+1)*rate/fps))
                audio=pcm[offset:stop]
                if not len(audio) or np.max(np.abs(audio))<72:
                    continue
                phase=((frame+.5)/fps-begin)/(finish-begin)
                index=min(len(shapes)-1,max(0,int(phase*len(shapes))))
                shape=shapes[index]
                if shout and shape in ('open','wide','round') and np.sqrt(np.mean(audio**2))>=accent_floor:
                    shape='shout_'+shape
                poses[frame-start]=SHAPES.index(shape)
        if not np.any(poses>=2):
            raise ValueError('Gerak mulut tidak memiliki kata bersuara yang terukur.')
        turn['face_poses']=poses.tolist()


def verify_poses(poses, frame_count):
    if (not isinstance(poses,list) or len(poses)!=frame_count or
            any(type(pose) is not int or not 0<=pose<len(SHAPES) for pose in poses) or not any(pose>=2 for pose in poses)):
        raise ValueError('Pose mulut tidak cocok dengan panjang shot penutur.')


def opening(shape):
    base = shape.removeprefix('shout_')
    strength = SHOUT_STRENGTH.get(shape, 1.)
    return base, strength


def peak_pose(poses):
    def aperture(pose):
        base, strength = opening(SHAPES[pose])
        return POSES.get(base, (0.,))[0] * strength
    return max(poses,key=aperture)


def convert_box(box, crop, size):
    """Convert a normalized box from an actor crop to the full artwork."""
    x0,y0,x1,y1=crop
    width,height=size
    return [round((x0+box[0]*(x1-x0)/1000)*1000/width),round((y0+box[1]*(y1-y0)/1000)*1000/height),
            round((x0+box[2]*(x1-x0)/1000)*1000/width),round((y0+box[3]*(y1-y0)/1000)*1000/height)]


def verify_landmarks(landmarks):
    if not isinstance(landmarks,dict):
        raise ValueError('Area wajah penutur belum dapat diperiksa.')
    for name in ('face','mouth'):
        box=landmarks.get(name)
        if (not isinstance(box,list) or len(box)!=4 or any(type(value) is not int for value in box)
                or not(0<=box[0]<box[2]<=1000 and 0<=box[1]<box[3]<=1000)):
            raise ValueError('Koordinat wajah penutur tidak valid.')
    left,top,right,bottom=landmarks['face']
    a,b,c,d=landmarks['mouth']
    if not (left<=a<c<=right and top<=b<d<=bottom):
        raise ValueError('Area mulut berada di luar wajah penutur.')
    eyes=landmarks.get('eyes',[])
    if not isinstance(eyes,list) or len(eyes)>2:
        raise ValueError('Daftar mata terlihat belum valid.')
    right_eye=left
    for eye in eyes:
        if (not isinstance(eye,list) or len(eye)!=4 or any(type(value) is not int for value in eye)
                or not(right_eye<=eye[0]<eye[2]<=right and top<=eye[1]<eye[3]<=b)):
            raise ValueError('Posisi kelopak bertumpuk atau berada di luar wajah penutur.')
        right_eye=eye[2]
    return landmarks


class FaceMotion:
    """Apply mouth poses and restrained expression to only the speaking face."""

    def __init__(self,base,landmarks,emotion,*,aperture_scale=1.):
        verify_landmarks(landmarks)
        width,height=base.size
        contour=LipContour(base,landmarks['mouth'])
        self.mouth_position=contour.region[:2]
        self.mouth={}
        for number,shape in enumerate(SHAPES[2:],2):
            base_shape, gain=opening(shape)
            strength=gain*aperture_scale
            self.mouth[number]=(contour.patch(base_shape,strength),contour.patch(base_shape,strength*.68))
        face=landmarks['face']
        x0,y0,x1,y1=[round(value*edge/1000) for value,edge in zip(face,(width,height,width,height))]
        self.eyelids={}
        if landmarks.get('eyes'):
            face_width,face_height=x1-x0,y1-y0
            sample=base.crop((round(x0+face_width*.38),round(y0+face_height*.58),
                              round(x0+face_width*.65),round(y0+face_height*.67)))
            skin=np.median(np.asarray(sample),axis=(0,1)) if sample.width and sample.height else None
            try:
                self.eyes=[EyeBlink(base,box,skin) for box in landmarks['eyes']]
            except ValueError:
                # Existing artwork can show closed or occluded eyes. Keep the
                # pose intact if there is no reliable original aperture.
                self.eyes=[]
        else:
            self.eyes=[]
        bottom=min(y1,contour.region[1])
        self.forehead=(x0,y0,x1,bottom)
        self.expression={'neutral':-.8,'happy':-2.6,'worried':-1.8,'firm':2.2,'sad':1.6,'surprised':-3.4,'shout':-4.8}[emotion]
        self.mesh=None
        if x1-x0>=8 and bottom-y0>=12:
            y,x=np.indices((bottom-y0,x1-x0),dtype=np.float32)
            rank_x=(x/(x1-x0-1)-.5)*2
            rank_y=y/(bottom-y0-1)
            weight=np.clip(1-rank_x**4,0,1)*np.sin(np.pi*rank_y)**2
            self.mesh=(x,y,weight)

    def frame(self,image,pose,index,*,previous=None,blink=0.):
        if pose==0 and not (blink and self.eyes):
            return image
        result=image.copy()
        if blink and self.eyes:
            if blink not in self.eyelids:
                self.eyelids[blink]=[(eye.patch(blink),eye.region[:2],eye.footprint) for eye in self.eyes]
            for patch,position,mask in self.eyelids[blink]:
                result.paste(patch,position,mask)
        if pose and self.mesh:
            x,y,weight=self.mesh
            # Bounded, continuous brow/upper-face performance during the utterance.
            phase=float(.52+.33*np.sin(index*.19)+.15*np.sin(index*.055))
            region=result.crop(self.forehead)
            moved=cv2.remap(np.asarray(region),x,y-weight*(self.expression*phase),
                            cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
            result.paste(Image.fromarray(moved),self.forehead[:2])
        if pose in self.mouth:
            steady,transition=self.mouth[pose]
            cel=transition if previous is not None and previous!=pose else steady
            result.paste(cel,self.mouth_position)
        return result


if __name__=='__main__':
    asyncio.run(save_word_speech(*sys.argv[1:]))
