"""Deterministic checks on decoded video and world-space contact telemetry.

A storyboard score is never an image-quality score. Subjective art quality still
requires frame/playback review and is reported separately from these checks.
"""
from __future__ import annotations

import json
import math
from pathlib import Path


def motion_checks(rows: list[dict]) -> dict:
    failures=[]
    worst_reach=worst_contact=worst_slide=worst_rig=worst_foot_tilt=0.
    planted={}
    min_ground=math.inf
    for row in rows:
        actors=row['actors']
        for actor_id,state in actors.items():
            worst_rig=max(worst_rig,state.get('rig_endpoint_error',0.))
            for direction in state.get('rig_foot_directions',{}).values():
                worst_foot_tilt=max(worst_foot_tilt,abs(direction[2]))
            worst_reach=max(worst_reach,max(state['errors'].values(),default=0.))
            for side in ('L','R'):
                point=state['joints'][f'foot{side}']
                min_ground=min(min_ground,point[2]-.085)
                key=(row.get('shot',0),actor_id,side)
                if state.get('stance',{}).get(side):
                    old=planted.get(key)
                    if old:worst_slide=max(worst_slide,math.dist(old,point))
                    planted[key]=point
                else:planted.pop(key,None)
        for first,joint,second,target in row.get('contacts',[]):
            a=actors[first]['joints'][joint]
            b=row['bike'][target] if second=='bike' else actors[second]['joints'][target]
            worst_contact=max(worst_contact,math.dist(a,b))
        if row['action']=='help_stand' and len(actors)==2:
            a,b=(state['joints']['pelvis'] for state in actors.values())
            if math.dist(a,b)<.65:failures.append('intersecting_character_roots')
    if worst_rig>.002:failures.append('blender_rig_differs_from_motion_targets')
    if worst_foot_tilt>.002:failures.append('shoe_not_level_with_contact_plane')
    if worst_reach>.015:failures.append('unreachable_contact_target')
    if worst_contact>.015:failures.append('broken_hand_or_pedal_contact')
    if worst_slide>.002:failures.append('sliding_stance_foot')
    if min_ground<-.015:failures.append('foot_below_ground')
    # Wheel angular travel is derived from world displacement, not an unrelated clock.
    bikes=[row['bike'] for row in rows if row.get('bike') and row['action'] in {'ride','pedal','lose_balance'}]
    wheel_error=max((abs(abs(b['wheel_angle'])*.46-b['distance']) for b in bikes),default=0.)
    if wheel_error>.001:failures.append('wheel_speed_mismatch')
    return dict(passed=bool(rows) and not failures,failures=sorted(set(failures)),
                max_blender_rig_error_m=worst_rig,max_foot_tilt_m=worst_foot_tilt,max_ik_error_m=worst_reach,max_contact_error_m=worst_contact,
                max_stance_slide_m=worst_slide,min_ground_clearance_m=min_ground if rows else None,
                wheel_travel_error_m=wheel_error,frames=len(rows))


def video_checks(path: Path, *, expected_frames: int, fps: int, size: tuple[int,int]) -> dict:
    import cv2
    import numpy as np
    cap=cv2.VideoCapture(str(path))
    black=[];count=0;motion=0.;previous=None
    width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    observed_fps=cap.get(cv2.CAP_PROP_FPS)
    try:
        while True:
            ok,frame=cap.read()
            if not ok:break
            sample=cv2.resize(frame,(90,160))
            grey=cv2.cvtColor(sample,cv2.COLOR_BGR2GRAY)
            if float(np.mean(grey<12))>.97:black.append(count)
            if previous is not None:motion+=float(np.mean(np.abs(sample.astype(float)-previous.astype(float))))
            previous=sample;count+=1
    finally:cap.release()
    failures=[]
    if black:failures.append('unnecessary_black_frames')
    if count!=expected_frames:failures.append('decoded_frame_count_mismatch')
    if (width,height)!=size:failures.append('resolution_mismatch')
    if abs(observed_fps-fps)>.01:failures.append('frame_rate_mismatch')
    if count>1 and motion/(count-1)<.03:failures.append('static_video')
    return dict(passed=not failures,failures=failures,decoded_frames=count,black_frames=black,
                size=[width,height],fps=observed_fps,mean_frame_change=motion/max(1,count-1))


def inspect_render(output: Path, telemetry: Path, *, expected_frames: int, fps: int, size: tuple[int,int]) -> dict:
    motion=motion_checks(json.loads(Path(telemetry).read_text()))
    video=video_checks(output,expected_frames=expected_frames,fps=fps,size=size)
    return dict(passed=motion['passed'] and video['passed'],motion=motion,video=video,
                visual_quality='requires_frame_and_playback_review',publication_allowed=False)
