"""Deterministic illustrated backdrops for supported scene environments."""
from functools import lru_cache
from math import sin
from random import Random
import re

from PIL import Image, ImageDraw, ImageFilter


FAMILIES = {
    'orbital': {'bulan', 'orbit', 'antariksa', 'planet', 'orbital', 'space', 'lunar', 'moon'},
    'coast': {'mercusuar', 'pantai', 'laut', 'pesisir', 'dermaga', 'lighthouse', 'coast'},
    'transit': {'halte', 'stasiun', 'terminal', 'trotoar', 'bus', 'station', 'avenue'},
    'interior': {'kamar', 'ruang', 'warung', 'bengkel', 'dapur', 'kedai', 'interior', 'workshop'},
    'outdoor': {'hutan', 'taman', 'sawah', 'ladang', 'lembah', 'forest', 'field', 'garden'},
}


def family(scene):
    words = set(re.findall(r'\w+', scene['location'].casefold()))
    base = next((name for name, vocabulary in FAMILIES.items() if words & vocabulary), None)
    # A station in a lunar story should not be illustrated as a bus stop.
    # Constrain this inference to ambiguous places and a matching genre.
    genre = (scene.get('project_genre') or '').casefold()
    title = set(re.findall(r'\w+', (scene.get('project_title') or '').casefold()))
    if base == 'transit' and genre in {'fiksi ilmiah','science fiction','sci-fi'} and title & FAMILIES['orbital']:
        return 'orbital'
    return base


def mix(a, b, amount):
    return tuple(round(x+(y-x)*amount) for x,y in zip(a,b,strict=True))


@lru_cache(maxsize=10)
def paint(size, location, kind, colors, seed):
    if kind is None:
        return None
    top, bottom, ground, _ = colors
    width, height = size
    sky = Image.new('RGB', size)
    pen = ImageDraw.Draw(sky)
    for y in range(height):
        phase = y/height
        pen.line((0,y,width,y),fill=mix(top,bottom,min(1.,phase/.74)))
    rng = Random(f'{seed}:{location.casefold()}')

    def box(coords):
        l,t,r,b = coords
        return (l*width,t*height,r*width,b*height)

    def shape(points, fill):
        pen.polygon([(x*width,y*height) for x,y in points],fill=fill)

    def line(points, fill, weight=1):
        pen.line([(x*width,y*height) for x,y in points],fill=fill,width=max(1,round(weight*height/360)))

    stone = mix(top,ground,.54)
    edge = mix(bottom,ground,.43)
    gold = mix(bottom,(255,211,144),.63)
    if kind == 'orbital':
        for _ in range(110):
            x,y = rng.uniform(.01,.99),rng.uniform(.02,.67)
            radius = rng.uniform(.0004,.0022)
            pen.ellipse(box((x-radius,y-radius,x+radius,y+radius)),fill=mix(top,(227,233,245),rng.uniform(.29,.9)))
        planet = (.12,.06,.60,.67)
        pen.ellipse(box((.113,.045,.613,.681)),fill=mix(bottom,(138,174,195),.7))
        pen.ellipse(box(planet),fill=mix(top,(102,139,158),.70))
        pen.arc(box((.02,.26,.69,.61)),195,353,fill=mix(bottom,(201,221,210),.6),
                width=max(2,width//220))
        for x,y in [(.66,.45),(.81,.42),(.9,.51),(.08,.55)]:
            shape([(x-.04,.74),(x-.025,y),(x+.015,y-.035),(x+.052,y+.04),(x+.04,.75)],stone)
            line([(x-.012,y+.045),(x+.031,y+.044)],gold)
    elif kind == 'coast':
        pen.rectangle(box((0,.51,1,.79)),fill=mix(top,(71,119,144),.53))
        for _ in range(130):
            x,y = rng.random(),rng.uniform(.56,.77)
            line([(x,y),(min(1,x+rng.uniform(.01,.075)),y)],mix(top,bottom,rng.uniform(.38,.81)))
        shape([(0,.68),(.11,.58),(.23,.62),(.36,.79),(0,.82)],stone)
        shape([(.67,.76),(.71,.57),(.83,.52),(1,.56),(1,.83)],stone)
        shape([(.76,.56),(.8,.217),(.855,.217),(.895,.55)],edge)
        shape([(.79,.22),(.8,.17),(.855,.17),(.87,.22)],stone)
        shape([(.79,.177),(.826,.12),(.868,.177)],stone)
        pen.rounded_rectangle(box((.808,.178,.847,.224)),radius=3,fill=gold)
        for y in (.33,.43):
            line([(.812,y),(.847,y)],stone,2)
        for x in (.07,.28,.38):
            line([(x,.75),(x+.13,.733)],mix(top,bottom,.59),2)
    elif kind == 'transit':
        for index in range(13):
            x=index*.087
            top_y=rng.uniform(.27,.52)
            tone=mix(top,bottom,rng.uniform(.28,.51))
            pen.rectangle(box((x,top_y,x+.079,.74)),fill=tone)
            for row in range(3):
                for column in range(2):
                    win_x,win_y=x+.012+column*.029, top_y+.035+row*.058
                    pen.rectangle(box((win_x,win_y,win_x+.012,win_y+.022)), fill=mix(tone,gold,.35))
        shape([(.09,.38),(.24,.275),(.67,.275),(.757,.355),(.7,.396),(.1,.412)],stone)
        for x, roof in ((.13,.391),(.68,.366)):
            pen.rectangle(box((x,roof,x+.013,.748)),fill=stone)
            line([(x+.012,roof),(x+.012,.748)],edge)
        pen.rectangle(box((.224,.60,.51,.651)),fill=mix(top,ground,.53))
        for x in (.26,.47):
            line([(x,.63),(x,.74)],stone,3)
        pen.rounded_rectangle(box((.735,.26,.825,.37)),radius=max(3,width//160),fill=mix(top,(65,126,143),.6))
        line([(.774,.369),(.774,.74)],stone,3)
        line([(.756,.294),(.805,.294)],gold,2)
    elif kind == 'interior':
        shape([(0,0),(.12,.09),(.12,.76),(0,.9)],stone)
        shape([(.89,0),(1,0),(1,.89),(.89,.76)],stone)
        for y in (.26,.42,.58,.74):
            line([(.12,y),(.89,y)],mix(top,ground,.68),2)
        pen.rounded_rectangle(box((.15,.21,.38,.59)),radius=max(3,width//120),fill=stone)
        pen.rectangle(box((.17,.23,.36,.57)),fill=mix(bottom,gold,.38))
        line([(.265,.23),(.265,.57)],stone,2)
        line([(.17,.405),(.36,.405)],stone,2)
        shape([(.58,.53),(.92,.53),(.92,.59),(.58,.59)],stone)
        for index in range(6):
            x=.60+index*.052
            y=.53-rng.uniform(.029,.11)
            pen.rounded_rectangle(box((x,y,x+.031,.53)),radius=3,fill=mix(top,gold,rng.uniform(.23,.64)))
        for x in (.47,.81):
            line([(x,0),(x,.17)],stone,2)
            shape([(x-.05,.21),(x-.02,.16),(x+.023,.16),(x+.046,.21)],stone)
            line([(x-.047,.213),(x+.044,.213)],gold,2)
    else:
        for index in range(3):
            horizon = .49+index*.079
            hills = [(x/80,horizon+sin(x*.22+index)*.037+sin(x*.054-index)*.055) for x in range(81)]
            shape([*hills,(1,.80),(0,.80)],mix(top,bottom,.26+index*.15))
        for x in (.04,.10,.88,.95):
            top_y=.21+rng.uniform(.04,.19)
            shape([(x-.08,.76),(x-.04,.55),(x,top_y),(x+.065,.76)],stone)

    line([(0,.747),(1,.747)],edge,2)
    shape([(0,.75),(1,.75),(1,1),(0,1)],ground)
    for y in (.815,.904):
        line([(0,y),(1,y)],mix(ground,top,.34))
    for x in (-.2,.06,.37,.63,.96,1.25):
        line([((x+.5)/2,.75),(x,1)],mix(ground,top,.37))
    return sky.filter(ImageFilter.GaussianBlur(max(.23,height/2200)))
