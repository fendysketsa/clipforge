"""Contact sheet from actual encoded outputs, not storyboard artwork."""
import io
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'facebook-cinematic-timeline-20261201/after.mp4'
NEW = HERE/'demo/facebook_original.mp4'


def frame(path, at):
    data = subprocess.check_output(['ffmpeg','-v','error','-ss',str(at),'-i',str(path),
        '-vf','scale=270:480','-frames:v','1','-f','image2pipe','-c:v','mjpeg','-threads','1','-'])
    return Image.open(io.BytesIO(data)).convert('RGB')


if __name__ == '__main__':
    plan=json.loads((HERE/'demo/source-plan.json').read_text())
    picture=Image.new('RGB',(1080,1040),'#111b22');draw=ImageDraw.Draw(picture)
    font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',24)
    rows=[(OLD,[1.3,6.0,15.5,28],'Sebelum: karakter dan latar vektor'),
          (NEW,[s['start']+(s['end']-s['start'])*.65 for s in plan['stages']],
           'Sesudah: gambar adegan sinematik, cerita yang sama')]
    for row,(path,times,title) in enumerate(rows):
        draw.text((16,row*520+8),title,fill='#f4e8d5',font=font)
        for column,at in enumerate(times):picture.paste(frame(path,at),(column*270,row*520+40))
    picture.save(HERE/'comparison.jpg',quality=92)
    print(HERE/'comparison.jpg')
