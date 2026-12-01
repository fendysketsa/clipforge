"""Same book-sharing story as after.mp4; new artwork, no reference footage."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
import facebook_film as film
import facebook_stories as stories
import facebook_originals as originals


def demo_plan():
    old = json.loads((ROOT/'reports/facebook-cinematic-timeline-20261201/storyboard.json').read_text())
    cast = [dict(id='CHAR_001',name='Raka',appearance='Indonesian boy aged 12, warm brown skin, slim oval face, dark brown eyes, short straight black hair swept right, forest-green long-sleeved school cardigan over a white shirt, charcoal trousers, black school shoes'),
            dict(id='CHAR_002',name='Siti',appearance='Indonesian girl aged 12, warm brown skin, round face, dark brown eyes, straight long black hair held back with a small blue clip, muted navy-blue long-sleeved school cardigan over a white shirt, charcoal school skirt below the knees, black school shoes')]
    moments = [
        [('close','push_in',['CHAR_002'], 'Siti waits alone by a weathered teal classroom door in the school corridor, worried eyes turned down toward her empty hands held naturally at waist level. Head and shoulders with the door softly out of focus; late afternoon sun grazes her cheek.')],
        [('wide','pan_right',['CHAR_001','CHAR_002'], 'A deep covered school veranda in an Indonesian school. Raka stands at the left holding a closed dark green hardcover schoolbook with cream page edges in both hands at chest level. Siti is several paces away at the right approaching him. Terracotta tile floor, worn cream plaster, teal classroom doors, lush courtyard beyond the columns. Both complete bodies visible, facing one another.'),
         ('medium','push_in',['CHAR_001'], 'Raka stands beside the teak window in the school corridor, holding a closed dark green hardcover schoolbook with cream page edges against his chest. He looks toward Siti beyond the right edge of frame, attentive expression, warm window light on his face. Only Raka visible.')],
        [('medium','push_in',['CHAR_001','CHAR_002'], 'Raka on the left offers the closed dark green hardcover schoolbook with cream page edges toward Siti on the right. They face each other in three-quarter view. His hands support the spine; her two hands gently receive the book from below. All four hands visibly connected to their own arms; book at waist level, readable faces above it.'),
         ('medium','pull_out',['CHAR_001','CHAR_002'], 'Siti on the right now holds the closed dark green hardcover schoolbook with cream page edges in her own two hands at chest level and smiles with relief. Raka on the left has lowered his empty hands naturally and smiles back. Same school veranda, warm sidelight, no other people.')],
        [('medium','pan_left',['CHAR_001','CHAR_002'], 'Siti on the right cradles the closed dark green hardcover schoolbook with cream page edges securely in her left arm and raises her right hand in a small goodbye wave. Raka on the left returns a gentle right-hand wave, a natural parting moment beside the teal classroom door.'),
         ('close','push_in',['CHAR_002'], 'Siti smiles softly with grateful eyes, holding the closed dark green hardcover schoolbook with cream page edges against her chest. Portrait with the green book clearly visible at the lower center, warm light and gently blurred teal classroom door behind her, no other people.')]
    ]
    states = ('Siti belum memiliki buku; Raka memegang satu buku hijau',
              'Siti melihat Raka membawa buku hijau di koridor',
              'Siti dan Raka berdiri berhadapan; buku hijau masih di tangan Raka',
              'Buku hijau telah diterima dan dipegang Siti; tangan Raka kosong',
              'Siti memegang buku hijau setelah bertukar lambaian dengan Raka')
    scenes=[]
    for i,(old_scene,shots) in enumerate(zip(old['scenes'],moments)):
        scenes.append(dict(scene_id=f'SCENE_{i+1:03}',narration=old_scene['narration'],
            initial_state=states[i],end_state=states[i+1],shots=[dict(framing=a,camera=b,characters=c,visible_moment=d,weight=1)
                                                            for a,b,c,d in shots]))
    # A motivated cut-in on the same artwork preserves Siti's exact face,
    # clothing and book in the closing reaction. Cropping happens in video.
    scenes[-1]['shots'][-1].update(reuse_shot='SHOT_006',reframe=[.48,.29,.5,.5],
        visible_moment='Close-up of Siti smiling while holding the same green book, after the parting wave. Same exact face, clothing and location as the preceding wide view.')
    raw = dict(title='Satu Buku untuk Siti',caption='Cerita tentang buku yang dibagikan dan kesempatan belajar yang kembali terbuka.',
        production=dict(version=film.VERSION,engine=film.ENGINE,topic=old['topic'],
            motion_kind='camera_over_still_artwork',meaning='Berbagi buku membantu seorang teman kembali belajar.',
            art_bible='Cinematic illustrated realism with lifelike faces, textured fabric and aged architectural detail. Restrained honey sunlight, teal doors and warm cream walls. Quiet emotion; believable school children, not toys. Consistent natural proportions, softly graded highlights and detailed medium-format photographic composition.',
            location_bible='One Indonesian school veranda, weathered cream plaster, tall teak-framed windows, teal painted classroom doors, terracotta floor tiles, timber roof beams, leafy courtyard beyond the same columns. Late afternoon sunlight from the open courtyard at screen left throughout.',
            characters=cast,scenes=scenes))
    source=stories.plan('film-book-sharing-20261201','reel',old['topic'],style='moral_anak')
    return film.assemble(source,raw)


if __name__ == '__main__':
    folder=Path(__file__).parent/'demo'
    plan=demo_plan()
    folder.mkdir(exist_ok=True)
    (Path(__file__).parent/'demo-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2))
    media=originals.render(plan,folder,lambda *args:print(*args,flush=True))
    print(media,flush=True)
