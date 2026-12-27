"""Resolve local character art independently of story IDs and genres."""
from colorsys import hls_to_rgb, rgb_to_hls
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

from .v6_rig import CharacterRig, Kit

LIBRARY = Path(__file__).parent/'assets'/'v6-cast'
TEMPLATES = {
    'human': ('jati.json', ('manusia', 'manusia dewasa', 'human', 'adult human', 'pria dewasa', 'wanita dewasa'), '#d9954f'),
    'fox': ('suri.json', ('rubah', 'rubah berkaki empat', 'fox', 'quadruped fox'), '#d68448'),
}
HUES = (.06, .11, .32, .48, .54, .66, .77, .91)
OTHER_ANATOMY = {
    'hybrid','hibrida','anthropomorphic','antropomorfik','humanoid','robot','cyborg','android',
    'werefox','bipedal','juvenile','child','anak','setengah',
}


@lru_cache(maxsize=4)
def _template(name):
    return Kit.model_validate_json((LIBRARY/name).read_bytes())


def verify_library():
    for file, _, _ in TEMPLATES.values():
        CharacterRig(_template(file)).validate_overlaps()


def _hls(color):
    return rgb_to_hls(*(int(color[i:i+2],16)/255 for i in (1,3,5)))


def _tint(color, base, requested, hue, offset):
    old_hue, light, saturation = _hls(color)
    if abs((old_hue-base+.5)%1-.5) > .08 or saturation < .32:
        return color
    candidate = hls_to_rgb((hue+old_hue-base)%1, min(.86,max(.22,light+offset)),
                           min(.88,saturation*.72 + requested*.28))
    return '#'+''.join(f'{round(value*255):02x}' for value in candidate)


def _human_details(views, appearance):
    for name, view in views.items():
        if 'rambut panjang' in appearance or 'long hair' in appearance:
            view['layers'].append(dict(id='hair_length', joint='head', z=4, shapes=[
                dict(path=[[-21,-18],[-27,-12,-24,0,-27,10],[-27,20,-23,25,-12,29],
                           [-17,22,-18,13,-14,6],[-11,-5,-12,-14,-11,-20],[-21,-18]],
                     fill='#3e3441',stroke='#262635',width=1.5),
                dict(path=[[-23,-7],[-20,2,-24,12,-21,19]],stroke='#9a6958',width=1.1,closed=False),
            ]))
        glasses_described = ('kacamata' in appearance or 'glasses' in appearance)
        if glasses_described and 'tanpa kacamata' not in appearance and 'without glasses' not in appearance:
            centers = ((0,-2),(15,-1)) if name == 'tiga_perempat' else ((15,-3),)
            glasses = []
            for x,y in centers:
                glasses.append(dict(path=[[x-6,y-4],[x+6,y-4],[x+5,y+4],[x-5,y+4]],
                                    stroke='#30404e',width=1.25))
            x,y = centers[0]
            glasses.append(dict(path=[[x-6,y-1],[x-12,y-3]],stroke='#30404e',width=1.15,closed=False))
            if len(centers) == 2:
                glasses.append(dict(path=[[6,-3],[9,-3]],stroke='#30404e',width=1.15,closed=False))
            view['layers'].append(dict(id='glasses',joint='head',z=12,shapes=glasses))


def automatic_kit(actor, seed):
    anatomy = ' '.join(actor.anatomy.casefold().split())
    if set(re.findall(r'\w+',anatomy)) & OTHER_ANATOMY:
        return None
    species = re.split(r'[,;(]',anatomy,maxsplit=1)[0].strip()
    if re.match(r'^(?:rubah|fox) (?:berbulu|berwarna|with fur)\b',species):
        species = species.split()[0]
    match = next(((kind,values) for kind,values in TEMPLATES.items() if species in values[1]), None)
    if match is None:
        return None
    kind, (file, _, primary) = match
    source = _template(file).model_dump(mode='json')
    base, brightness, saturation = _hls(primary)
    identity = int.from_bytes(sha256(json.dumps([seed,actor.id,actor.name,actor.appearance]).encode()).digest()[:4], 'big')
    hue, light, requested = _hls(actor.color) if actor.color else (HUES[identity%len(HUES)], brightness, saturation)
    source.update(anatomy=actor.anatomy, shot_views={})
    if kind == 'human':
        _human_details(source['views'],f'{actor.appearance} {actor.anatomy}'.casefold())
    # Anatomy and cut direction remain constant; costume treatment follows
    # the actor rather than the theme or the shot number.
    for view in source['views'].values():
        for layer in view['layers']:
            if layer['id'] not in {'coat','far_coat','sleeve','trunk','tail_base'}:
                continue
            for shape in layer['shapes']:
                if shape['fill']:
                    shape['fill'] = _tint(shape['fill'],base,requested,hue,light-brightness)
    return Kit.model_validate(source)
