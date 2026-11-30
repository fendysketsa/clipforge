"""Small screen-space ASS captions, never affected by 3D camera transforms."""
from __future__ import annotations
import math
import subprocess
from pathlib import Path


def stamp(value):
    centiseconds=round(value*100)
    return f'{centiseconds//360000}:{centiseconds//6000%60:02}:{centiseconds//100%60:02}.{centiseconds%100:02}'


def compose_captions(video,storyboard,output):
    header='''[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,44,&H00FFFFFF,&H00FFFFFF,&H00212430,&H80212430,-1,0,0,0,100,100,0,0,1,3,1,2,80,80,190,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    events=[];clock=0.
    for scene in storyboard.scenes:
        words=scene.narration.split()
        groups=[words[i:i+7] for i in range(0,len(words),7)]
        for n,group in enumerate(groups):
            text=' '.join(group).replace('\\','').replace('{','').replace('}','').replace('\n',' ')
            start=clock+scene.duration*n/len(groups);end=clock+scene.duration*(n+1)/len(groups)
            events.append(f'Dialogue: 0,{stamp(start)},{stamp(end)},Caption,,0,0,0,,{text}')
        clock+=scene.duration
    ass=Path(output).with_suffix('.ass');ass.write_text(header+'\n'.join(events)+'\n')
    # ffmpeg filter parser needs escaping independently of shell parsing.
    escaped=str(ass.resolve()).replace('\\','\\\\').replace(':','\\:').replace("'", "'\\''")
    subprocess.run(['ffmpeg','-y','-v','error','-i',str(video),'-vf',f"ass=filename='{escaped}'",'-an',
                    '-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(output)],check=True)
    return Path(output)
