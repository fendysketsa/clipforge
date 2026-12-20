"""Bounded local movement on separated regions of an illustrated Facebook shot."""
from __future__ import annotations

import math
import re

import cv2
import numpy as np
from PIL import Image

VERSION = 1
MODES = ('sway', 'lean', 'lift', 'drift', 'flutter', 'bounce', 'nod', 'gesture')
DIRECTIONS = {'left':(-1,0),'right':(1,0),'up':(0,-1),'down':(0,1)}
PROP = 'PROP'


def validate_tracks(shot):
    tracks=shot.get('motion_tracks')
    visible=set(shot['characters'])
    if not isinstance(tracks,list) or not 1<=len(tracks)<=len(visible)+1:
        raise ValueError('Setiap shot 10 detik perlu area gerak subjek atau properti.')
    targets=[]
    for track in tracks:
        if not isinstance(track,dict):
            raise ValueError('Arahan area gerak tidak valid.')
        target,detail=track.get('subject'),track.get('detail')
        if (not isinstance(target,str) or target not in visible|{PROP} or track.get('mode') not in MODES
                or not isinstance(track.get('direction'),str) or track['direction'] not in DIRECTIONS
                or not isinstance(detail,str) or not 4<=len(detail.strip())<=130 or re.search(r'[\x00-\x1f<>]',detail)):
            raise ValueError('Target, detail, atau arah gerak belum sesuai posisi dalam shot.')
        targets.append(target)
    if len(set(targets))!=len(targets) or not visible<=set(targets):
        raise ValueError('Posisi gerak setiap tokoh yang terlihat harus tercatat masing-masing.')
    return tracks


def verify_regions(tracks, regions):
    if not isinstance(regions,list) or not tracks or len(regions)!=len(tracks):
        raise ValueError('Area gerak pada gambar belum lengkap.')
    by_subject={}
    for region in regions:
        if not isinstance(region,dict) or region.get('subject') in by_subject:
            raise ValueError('Urutan area gerak gambar berbeda dari storyboard.')
        by_subject[region['subject']]=region
    # The vision model does not always keep the requested order. Match by
    # subject id; the order of the returned list is not part of the contract.
    if set(by_subject)!={track['subject'] for track in tracks}:
        raise ValueError('Urutan area gerak gambar berbeda dari storyboard.')
    for track in tracks:
        region=by_subject[track['subject']]
        box=region.get('box')
        if not isinstance(box,list) or len(box)!=4 or any(type(value) is not int for value in box):
            raise ValueError('Koordinat area gerak tidak valid.')
        left,top,right,bottom=box
        if not (0<=left<right<=1000 and 0<=top<bottom<=1000 and
                12<=right-left and 12<=bottom-top and (right-left)*(bottom-top)<=640_000):
            raise ValueError('Area gerak harus terbatas pada subjek atau properti yang jelas.')
    return regions


def verify_motion(tracks, proof):
    subjects=[track['subject'] for track in tracks]
    if not isinstance(proof,dict) or set(proof)!=set(subjects) or any(
            type(proof[subject]) not in (float,int) or not .005<=proof[subject]<=1 for subject in subjects):
        raise ValueError('Sebagian area tidak memperlihatkan perubahan gerak yang terukur.')


def locate_regions(image, shot):
    """Read motion regions from the actual raster, rather than placing by prompt alone."""
    import facebook_visual_quality as qc
    from gpu_lease import generation_gpu
    from llm import extract_json

    tracks=validate_tracks(shot)
    required=dict(type='object',required=['subject','visible','box'],properties=dict(
        subject=dict(type='string'),visible=dict(type='boolean'),box=dict(type='array',items=dict(type='integer'))))
    schema=dict(type='object',required=['regions'],properties=dict(regions=dict(type='array',items=required)))
    descriptions=' '.join(f"{track['subject']}: {track['detail']}." for track in tracks)
    placement=' '.join(f"{actor['character']} is at frame {actor['position'].replace('_',' ')}."
                       for actor in shot['blocking'])
    prompt=('Locate the actual image region for each requested moving feature. Judge the pixels and retain '
        'the given order and subject ids. Return regions with subject, visible and box [left,top,right,bottom] '
        'as integer coordinates normalized to 0–1000 across the full image. Use tight boxes for the specified '
        'feature. If it is not visible, return visible=false and an empty box. '
        f'{placement} Requested features: {descriptions}')
    wanted={track['subject'] for track in tracks}
    regions=[]
    for _attempt in range(2):
        try:
            with Image.open(image) as base:
                picture=qc.encoded(base,maximum=896)
            with generation_gpu(timeout=120):
                response=qc.call('/api/chat',dict(model=qc.MODEL,stream=False,format=schema,keep_alive='2m',
                    messages=[dict(role='user',content=prompt,images=[picture])],options=dict(
                        temperature=0,seed=42,num_ctx=4096,num_predict=300,num_thread=3)),timeout=180)
            raw=extract_json(response['message']['content'])['regions']
        except (OSError,KeyError,TypeError,ValueError,AttributeError) as error:
            raise qc.VisualInspectionUnavailable('Model vision belum dapat memeriksa area gerak shot.') from error
        found={}
        for region in raw:
            subject=region.get('subject')
            if region.get('visible') is True and subject in wanted and subject not in found:
                found[subject]=region.get('box')
        regions=[dict(subject=track['subject'],box=found[track['subject']])
                 for track in tracks if track['subject'] in found]
        if len(regions)==len(tracks):
            break
    return verify_regions(tracks,regions)


class RasterMotion:
    """Per-frame subpixel warp with anchored borders and independent subject motion."""

    def __init__(self,size,tracks,regions):
        verify_regions(tracks,regions)
        width,height=size
        y,x=np.indices((height,width),dtype=np.float32)
        self.x,self.y=x,y
        self.layers=[]
        total=np.zeros_like(x)
        for track,region in zip(tracks,regions):
            left,top,right,bottom=region['box']
            cx=(left+right)*width/2000
            cy=(top+bottom)*height/2000
            rx=(right-left)*width/1700
            ry=(bottom-top)*height/1700
            weight=np.clip(1-((x-cx)/rx)**2-((y-cy)/ry)**2,0,1)**1.6
            weight[[0,-1],:]=0
            weight[:,[0,-1]]=0
            total+=weight
            span=min(rx,ry)
            amplitude=max(.65,min(span*.12,min(width,height)*.018))
            self.layers.append((track,weight,amplitude))
        common=np.maximum(total,1)
        self.layers=[(track,weight/common,amplitude) for track,weight,amplitude in self.layers]

    def frame(self,image,fraction):
        if fraction<=0 or fraction>=1:
            return image
        # Settle envelope: the motion swells in the middle and returns exactly
        # to the neutral artwork at the end, so a cut never pops.
        envelope=math.sin(math.pi*fraction)
        x=self.x.copy()
        y=self.y.copy()
        for index,(track,weight,amplitude) in enumerate(self.layers):
            angle=2*math.pi*fraction
            phase=index*.8
            mode=track['mode']
            speed={'sway':1.4,'lean':.77,'lift':.67,'drift':.5,'flutter':2.8,
                   'bounce':1.9,'nod':2.4,'gesture':1.1}[mode]
            wave=math.sin(angle*speed+phase)
            # Bounce keeps a positive arc (like a hop), the other modes swing
            # around the neutral pose.
            movement=(abs(wave)-abs(math.sin(phase))) if mode=='bounce' else (wave-math.sin(phase))
            breath_speed=1.1 if mode=='nod' else 2.3
            breathing=.24*(math.sin(angle*breath_speed+phase)-math.sin(phase))
            movement*=envelope
            breathing*=envelope
            dx,dy=DIRECTIONS[track['direction']]
            x-=weight*amplitude*(dx*movement+dy*breathing)
            y-=weight*amplitude*(dy*movement-dx*breathing)
        return Image.fromarray(cv2.remap(np.asarray(image),x,y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE))

    def measure(self,image):
        """Reject uniform or invisible movement before adding any camera transform."""
        source=np.asarray(image,dtype=np.int16)
        peaks={track['subject']:0. for track,_,_ in self.layers}
        for fraction in (.16,.36,.58,.78,.94):
            moved=np.asarray(self.frame(image,fraction),dtype=np.int16)
            changed=np.max(np.abs(source-moved),axis=2)>3
            for track,weight,_ in self.layers:
                center=weight>.18
                score=float(np.mean(changed[center])) if center.any() else 0.
                peaks[track['subject']]=max(peaks[track['subject']],score)
        proof={subject:round(value,5) for subject,value in peaks.items()}
        verify_motion([track for track,_,_ in self.layers],proof)
        return proof
