"""Seragam • original, time-addressable cel animation. Render with system Python,
Pycairo and FFmpeg. The voice track belongs to the existing ClipForge short.
No source pictures or generated stills are used in this production.
"""
from contextlib import contextmanager
from functools import lru_cache
from math import atan2, cos, hypot, pi, sin, tau
from pathlib import Path
import random
import subprocess

import cairo

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / 'docs/contoh-3d-smooth-preview.mp4'
INK, HAIR, EDGE = '512b36', '211d2e', '733638'
SKIN = 'ffbf87'
FPS = 60
C = None


def ease(t, start, end):
    u = min(1, max(0, (t-start)/(end-start)))
    return u*u*(3-2*u)


def keys(t, *knots):
    for (a, u), (b, v) in zip(knots, knots[1:]):
        if t < b:
            return u+(v-u)*ease(t, a, b)
    return knots[-1][1]


def blink(t, *beats):
    return max((ease(t, b-.071, b) - ease(t, b+.021, b+.143) for b in beats), default=0)


@lru_cache(None)
def rgba(color):
    return tuple(v/255 for v in bytes.fromhex(color if len(color)==8 else color+'ff'))


def fill(col):
    if isinstance(col, str):
        C.set_source_rgba(*rgba(col))
    else:
        C.set_source(col)


def stops(gradient, cols):
    for i, col in enumerate(cols):
        gradient.add_color_stop_rgba(i/(len(cols)-1), *rgba(col))
    return gradient


def grad(x,y,u,v,*cols):
    return stops(cairo.LinearGradient(x,y,u,v),cols)


def glow(x,y,r,*cols):
    return stops(cairo.RadialGradient(x,y,0,x,y,r),cols)


@contextmanager
def at(x=0,y=0,s=1,a=0,sy=None):
    C.save()
    C.translate(x,y)
    C.rotate(a)
    C.scale(s,s if sy is None else sy)
    try:
        yield
    finally:
        C.restore()


def draw(col, edge=None, w=1.6):
    if col:
        fill(col)
        C.fill_preserve()
    if edge:
        fill(edge)
        C.set_line_width(w)
        C.stroke()
    C.new_path()


def path(*pts):
    C.new_path()
    C.move_to(*pts[0])
    for p in pts[1:]:
        if len(p)==2:
            C.line_to(*p)
        else:
            C.curve_to(*p)


def shape(col,*pts,edge=None,w=1.6):
    path(*pts)
    C.close_path()
    draw(col,edge,w)


def line(col,w,*pts):
    path(*pts)
    draw(None,col,w)


def oval(x,y,rx,ry,col,edge=None,w=1.6):
    with at(x,y,rx,sy=ry):
        C.new_path()
        C.arc(0,0,1,0,tau)
    draw(col,edge,w)


def box(x,y,w,h,col):
    C.rectangle(x,y,w,h)
    draw(col)


def label(x,y,txt,size,col):
    C.select_font_face('Lato',cairo.FONT_SLANT_NORMAL,cairo.FONT_WEIGHT_BOLD)
    C.set_font_size(size)
    C.move_to(x-C.text_extents(txt).width/2,y)
    fill(col)
    C.show_text(txt)


def eye(side, mom, shut, look, down, smile, worry):
    # Lids cover the iris. The lower lid and cheek rise together when smiling.
    with at(0,0,side,sy=1):
        top = (14 if mom else 18) - 3*smile - 4*down
        base = (9 if mom else 12) - 4*smile
        low = base - shut*(base-5)
        high = -top + (top + 5)*shut
        arc = [(-23,2),(-17,high*1.38, 11,high*1.47,23,-1)]
        if shut<.97:
            with at():
                path(*arc,(16,low*1.34,-9,low*1.2,-23,2))
                C.clip()
                box(-27,-28,55,55,grad(0,-13,0,6,'c38d80','fff7dc','fff8df'))
                x = side*look*10
                y = -2 + down*7
                r = 12.8 if mom else 15
                oval(x,y,r,r+2,grad(x,y-9,x,y+r,HAIR,'54313a','ae5b34'),HAIR,1.4)
                oval(x,y-1,r*.65,r*.9,'211b2a')
                oval(x-4*side,y-5,3.2,3.5,'fffbe8')
                oval(x+5*side,y+4,1.35,1.4,'ffd48d')
                shape('361d3433',(-24,3),(-18,high*.9,15,high*.97,26,0),(28,-26),(-28,-26))
            line('a45347',1.2,(8,low-.1),(15,low-1,20,3,23,-1))
        line('301c2a',3.2 if mom else 2.6,*arc)
        if mom:
            shape('301c2a',(7,high*.82),(19,high*.65,22,-1,30,-7),(26,0,23,0,21,1))
            line('a9584780',1.3,(-15,high-2),(-8,high-8,9,high-6,17,high-2))
        with at(0,-30-5*worry+2*shut,1, .23*worry + .04*side):
            shape('482430',(-23,3),(-12,-6,11,-9,25,1),(9,-3,-4,-1,-18,7),(-22,7,-25,5,-23,3))


def hair(mom, pal):
    if mom:
        shape(pal,(-104,13),(-125,-61,-90,-120,-29,-115),(55,-146,124,-83,98,13),
              (71,4,23,-24,-28,-79),(-37,-48,-88,-54,-104,13),edge=HAIR)
        for i in range(6):
            line('97605a56',1.8,(-27+i*3,-86-i*3),(-3,-61-i*6,29+i*7,-28-i*8,98,-4-i*8))
        shape('d6825559',(-15,-97),(24,-99,67,-77,82,-50),(54,-71,36,-70,32,-66),
              (35,-63),(15,-71,13,-84,-15,-97))
        line('ffcc8559',2,(-110,-18),(-103,-100,-48,-112,-32,-104))
        line(HAIR,2.1,(-29,-83),(-40,-48,-84,-50,-82,4))
    else:
        shape(pal,(-100,21),(-102,-14),(-121,-36),(-108,-33),(-121,-79),(-103,-67),
              (-104,-102,-74,-122,-39,-116),(-52,-131),(-20,-129,0,-122,15,-119),
              (48,-140,74,-125,78,-117),(56,-119),(93,-115,116,-74,108,-55),
              (124,-65),(122,-39,108,-13,97,13),(94,-29,70,-32,53,-76),
              (46,-54,25,-36,5,-33),(15,-44,19,-55,18,-62),
              (-8,-34,-30,-38,-58,-22),(-50,-37,-40,-45,-33,-53),
              (-69,-33,-85,-31,-90,16),edge=HAIR,w=2)
        for i in range(5):
            line('93666869',1.7,(-94+i*25,-35-i%2*11),(-78+i*25,-70,-51+i*17,-56,2+i*8,-106))
        shape('ce82564a',(-98,-60),(-81,-96,-40,-115,6,-110),(-26,-100,-42,-87,-51,-73),(-52,-82),(-70,-65),(-66,-76))
        line('ffcd876b',2.4,(-101,-65),(-94,-98,-64,-112,-42,-112))


def face(t, mom=False, turn=0, pitch=0, look=0, down=0, smile=0, worry=0,
         shut=0, jaw=0, rounded=0, friend=False):
    pal = grad(-80,-96,67,28,'69423d' if friend else '4b3040','292335','19192c')
    if mom:
        oval(85-turn*32,-42,57,54,grad(71,-87,112,-14,'51333d',HAIR,'15192c'),HAIR)
        for i in range(4):
            line('b6755642',2,(100+i*6,-71),(118+i*6,-59,125+i*5,-25,106+i*3,-15))
        oval(0,-23,108,103,pal,HAIR)
    for d in [-1,1]:
        with at(d*94,14,d,sy=1):
            oval(0,0,22,25,'f19168',EDGE)
            line('bf5b50',3,(3,11),(-9,-4,12,-16,13,-2))
            if mom:
                oval(3,22,6,6,'ffcc62','9c512f')
                oval(1,20,2,2,'fff2b3')
    chin = 107 + jaw*6
    outline = [(-94,-4),(-97,-86,-64,-108,3,-108),(72,-108,103,-60,94,5),
               (92,66,turn*39+36,chin,turn*27,chin),(turn*25-38,chin,-94,75,-94,-4)]
    shape(glow(-40,-4,150,'ffda9f',SKIN,'dc7359'),*outline,edge=INK,w=2.3)
    with at():
        path(*outline)
        C.clip()
        shape('b4524b48',(-110,-30),(-20,-121,65,-113,75,-25),(98,45,40,99,-1,115),(125,123),(137,-142),(-122,-132))
        line('ffdb927d',5,(-91,-4),(-92,39,-68,69,-46,79))
        with at(turn*27,pitch*14,1,turn*pitch*.065):
            for d in [-1,1]:
                oval(d*57,34-7*smile,47,27,glow(d*57,34-7*smile,36,'f0644880','f0644800'))
                with at(d*43,6,d*turn<0 and 1 or 1-.16*abs(turn),sy=1):
                    eye(d,mom,shut,look,down,smile,worry)
            with at(turn*10,33):
                shape('c0524666',(-3,-14),(0,-5,4,2,9,2),(3,8,-3,8,-9,2))
                line('ae5143',1.6,(-5,5),(0,8,5,7,7,5))
                oval(-2,-2,3.5,2,'ffe7b6ce')
            # Narrow, closed resting lips. The corners soften before the jaw opens.
            with at(turn*5,62,1,.02*smile,1):
                w = 13 + 8*smile + 4*jaw - 9*rounded
                y = 3*worry - 5*smile
                depth = 16*jaw
                shape('862e39',(-w,y),(-w*.48,-depth*.32,w*.32,-depth*.36,w,y-1),
                      (.65*w,3+depth,-.51*w,3+depth,-w,y),edge='723137',w=1.4)
                if jaw>.19 and smile>.25 and rounded<.5:
                    shape('fff1d9',(-w*.8,y+.6),(0,-depth*.19,w*.4,-depth*.26,w*.82,y),
                          (w*.4,y+depth*.39,-w*.42,y+depth*.4,-w*.8,y+.6))
                if jaw>.43:
                    line('ef7865',2.6,(-w*.35,depth*.58),(0,depth*.46,w*.22,depth*.5,w*.38,depth*.61))
                line('fff1b881',2.5,(-4,7+.72*depth),(4,7+.72*depth))
    with at(turn*14, pitch*9, -1 if friend else 1, sy=1):
        hair(mom,pal)
    if not mom:
        with at(-22,-115,1,.046*sin(t*5)):
            line(HAIR,2.6,(0,5),(5,-17,28,-26,41,-16))
            line(HAIR,2,(3,7),(-5,-18,-22,-17,-26,-22))


def batik(x,y,w,h):
    # Pattern is clipped inside each articulated garment panel.
    for j in range(h):
        for i in range(w):
            with at(x+48*i+24*(j%2),y+41*j,1,-.48):
                line('e3a478a1',1.3,(0,-17),(14,-8,14,8,0,17),(-14,8,-14,-9,0,-17))
                for d in [-1,1]:
                    oval(4*d,0,2.1,5.5,'f0c38592')
                    oval(19*d,0,1.8,1.8,'ffc279bb')
                oval(0,-9,2,2,'ffc884b8')
                oval(0,9,2,2,'ffc884b8')


def garment(pts, mother=False, end=140):
    palette = ('aa5270','693858','392a52') if mother else ('fff6db','f8e8d7','b5b2c1')
    shape(grad(-82,54,92,end,*palette),*pts,edge=INK,w=2)
    if mother:
        with at():
            path(*pts)
            C.clip()
            batik(-132,-6,6,8)


def torso(mother=False, bag=False):
    shape(grad(-100,265,58,310,'913446','672033'),(-104,250),(105,253),(135,490),(-132,490))
    garment([(-107,46),(-93,20,-63,17,-24,5),(26,4),(76,20,100,22,106,50),
             (101,110),(112,259),(115,288),(36,298,-39,284,-117,295),
             (-109,250),(-95,167,-107,104,-107,46)],mother,237)
    shape('321d4030',(101,79),(88,144,65,174,51,187),(86,171),(104,282),(110,256))
    shape('5d486027',(-100,108),(-74,152),(-93,136),(-102,264),(-109,264))
    shape(grad(1,-12,-2,53,'8f3a3a','da7250','ffba7e'),(-32,-28),(33,-28),(34,10),(0,67),(-34,15),edge=EDGE)
    if mother:
        for side in [-1,1]:
            with at(0,0,side,sy=1):
                shape('482443',(0,53),(34,5),(48,9),(9,78),(7,288),(0,288))
                line('d69067',2,(2,57),(39,8))
                line('d69067',1.7,(6,78),(47,10))
        line('ecad5d',1.7,(-27,14),(-8,52,7,52,26,14))
        oval(0,42,4,6,'ffdb83')
    else:
        line('a09da8',1.5,(-4,63),(-6,279))
        for k in range(5):
            oval(4,85+43*k,3.7,4.4,'fffced','c5b8aa',1.2)
        for d in [-1,1]:
            with at(0,0,d,sy=1):
                shape('60526934',(0,67),(38,5),(57,21),(47,89))
                shape('fff7e4',(0,58),(33,6),(53,16),(46,77),edge='927580',w=1.3)
        shape('fff7df44',(29,113),(78,113),(76,155),(56,166),(30,155),edge='af9d99',w=1.3)
        shape('b53435',(42,119),(65,119),(64,139),(54,146),(43,140),edge='bd863f',w=1)
        line('fff6b2',2,(47,126),(54,130),(60,126))
        oval(54,133,2,3,'ffcb5d')
        if bag:
            for d in [-1,1]:
                with at(0,0,d,sy=1):
                    line(INK,23,(72,25),(100,56,62,181,108,225))
                    line('34516a',20,(72,25),(100,56,62,181,108,225))
                    line('7795a0',2,(66,25),(93,53,56,181,102,225))
                    box(72,161,22,15,'142b40')
                    box(75,164,16,6,'a9a493')


def segment(p,q,r,u,mom=False,cuff=False):
    x,y=p
    length=hypot(q[0]-x,q[1]-y)
    with at(x,y,1,atan2(x-q[0],q[1]-y)):
        end=length+6
        pts=[(-r,0),(-r*.95,-r*1.26,r*.95,-r*1.26,r,0),
             (r+3,end*.4,u-4,end*.55,u+3,end-19),(u,end-11),(u+2,end),
             (u*.55,end+11,-u*.74,end+8,-u-1,end),(-u-4,end-16),(-u,end-19),
             (-u-4,end*.62,-r,end*.35,-r,0)]
        garment(pts,mom,length)
        shape('442d5236',(r,0),(r-2,length*.6,u-4,length*.8,u,end),
              (u-16,end+3),(u-11,end-19),(u-21,end-29),(u-7,end-25))
        line('ffe3b750',3,(-r+4,0),(-r+4,length*.6,-u,length*.65,-u+3,end-23))
        if cuff:
            line('4c344e66',2,(-u,end-21),(-12,end-12,18,end-14,u,end-21))
            oval(u-12,end-8,3,3,'f3d3a8','926978',1)


def hand(x,y,angle,pose='loose',flip=1,size=1):
    # Wrist at the origin. The index finger points along positive x.
    with at(x,y,size,angle,size*flip):
        col=grad(0,-12,10,26,'ffce91','f79a69','c96551')
        shape(col,(-13,-15),(8,-17,15,-23,28,-15),(39,-7,38,15,26,20),
              (12,25,1,18,-14,17),edge=EDGE,w=1.7)
        for k in (3,2,1,0):
            dy=-12+9*k
            tip=[40,44,41,35][k]
            if pose=='point':
                tip=68 if k==0 else 31
            elif pose=='pinch':
                tip=41 if k==0 else 30-k
            elif pose=='hold':
                tip=30-k
            drop=11 if pose=='loose' else (8 if k==0 and pose=='pinch' else 2)
            shape(col,(20,dy-5),(tip-5,dy-7,tip+4,dy-4+drop,tip+2,dy+drop),
                  (tip+2,dy+7+drop,tip-5,dy+6+drop,tip-10,dy+5+drop),
                  (14,dy+5),edge='a75041',w=1.25)
        if pose in ('pinch','hold','point'):
            tip=40 if pose=='pinch' else 29
            shape(grad(3,-12,13,6,'ffd394','f59460'),(-5,-9),(5,-24,25,-15,tip,-5),
                  (tip+4,3,tip-7,7,20,-1),(14,1,7,9,3,6),edge='a95244',w=1.35)
        else:
            shape(col,(-5,-11),(6,-23,13,-27,26,-25),(34,-21,27,-15,20,-15),
                  (16,-14,15,-9,13,-7),edge='ac5244',w=1.5)


def arm(shoulder, elbow, wrist, pose='loose', mom=False, angle=None, flip=1, long=False):
    segment(shoulder,elbow,35,34,mom)
    theta=atan2(wrist[1]-elbow[1],wrist[0]-elbow[0])
    if not long:
        hand(*wrist,theta if angle is None else angle,pose,flip)
    segment(elbow,wrist,34,29 if not long else 36,mom,True)
    if long:
        with at(*wrist,1,theta):
            oval(4,0,6,33,'63576a')
            line('f7edde',2,(5,-33),(11,-24,11,24,5,32))


def child(t,x,y,scale,action,friend=False):
    walk=action=='walk'
    tease=action=='point'
    hiding=action=='hide'
    big=action=='big'
    phase=t*6.8+(1.7 if friend else 0)
    nod=sin(phase*2)*4 if walk else sin(t*2.6)*1.5
    giggle=ease(t,16.8,17.6)*(1-ease(t,18.55,19.45)) if tease else 0
    nod+=giggle*5*sin(t*17)
    raise_arm=keys(t,(4.4,0),(4.68,-.08),(5.48,1),(5.85,.92),(6.14,1),(6.82,.38),(7.4,.32))
    point=keys(t,(16.12,0),(16.43,-.07),(17.14,1),(17.45,.90),(17.79,.96),(18.54,.89),(19.7,.25))
    shy=ease(t,17.18,18.87) if hiding else 0
    glance=keys(t,(3.96,0),(4.35,1),(6.54,.95),(7.07,.2)) if big else shy
    with at(x+7*sin(phase)*walk+shy*8,y+nod+15*shy,scale,.026*sin(phase)*walk-.035*shy):
        torso(False,walk or hiding)
        for d in (-1,1):
            with at(0,0,d,sy=1):
                a=sin(phase-.43)*d if walk else 0
                ex=113+a*11
                ey=153+8*a
                wx=113+a*66
                wy=274-30*abs(a)
                if big:
                    r=raise_arm if d>0 else .05+.03*sin(t*4)
                    ex+=48*r
                    ey-=18*r
                    wx+=100*r
                    wy-=246*r
                if tease and d>0:
                    ex+=63*point
                    ey-=27*point
                    wx+=191*point
                    wy-=197*point
                    arm((89,57),(ex,ey),(wx,wy),'point',angle=-.16+.05*sin(14*t))
                    continue
                if hiding and d<0:
                    wx-=185*shy
                    wy-=160*shy
                    ey+=25*shy
                if hiding and d>0:
                    ex+=14*shy
                    wx-=139*shy
                    wy-=150*shy
                arm((89,57),(ex,ey),(wx,wy),long=big or hiding)
        look=sin(t*2)*.32 if walk else .72
        turn=.3 if not friend else -.36
        if big:
            turn=.05+.49*glance
            look=keys(t,(3.92,0),(4.07,.83),(6.38,.82),(6.53,-.59))
        if hiding:
            turn=-.57+.28*shy
            look=keys(t,(17,-.87),(17.2,-.07),(19.7,-.1))
        if tease:
            turn=.55
        tilt=glance*(.17 if big else -.13)+(.048*sin(t*3.5) if walk else -.04)
        with at(18*turn,-89+16*glance+nod*.42,1,tilt):
            face(t,turn=turn,pitch=.76*glance,look=look,down=glance,
                 shut=blink(t,*([.76,2.94,4.23,6.63,17.03,19.25] if not friend else [1.6,3.47,17.83,18.32])),
                 smile=.65 if walk else giggle, worry=.65+glance*.34 if big or hiding else 0,
                 jaw=giggle*(.57+.25*sin(t*17-.4)),friend=friend)


def mouth(t):
    # Vowels and closures timed to "Biar awet, Nak" on the original track.
    jaw=keys(t,(9.1,0),(9.18,.06),(9.26,.27),(9.39,.67),(9.54,.12),(9.63,.55),
             (9.73,.18),(9.87,.44),(9.99,0),(10.26,0),(10.38,.66),(10.51,.04),(10.56,0))
    return jaw,keys(t,(9.56,0),(9.73,.88),(9.87,0))


def mother(t,night):
    nod=keys(t,(7.42,0),(8.13,1),(8.53,.79),(9.25,.51),(9.7,.65),(10.16,.46),
             (10.44,1.1),(10.86,.69),(11.2,.76))
    lean=keys(t,(7.37,0),(8.26,1),(10.12,.74),(10.87,1))
    if night:
        lean=.66+.21*cos((t-11.73)*3.55)
        nod=lean+.13*sin(4*t)
    with at(336 if night else 335,420 if night else 433,1.31 if night else 1.52):
        breath=2.7*sin(t*3.28)
        with at(-10*lean,breath,1,-.067*lean):
            torso(True)
            with at(-18-12*nod,-99+12*nod,1,-.067-.114*nod):
                jaw,rounding=mouth(t)
                face(t,True,turn=-.36-.14*nod,pitch=.75 if night else .43*nod,
                     look=(-.45+.13*sin(3.5*t)) if night else keys(t,(7.4,-.14),(7.58,-.88),(9.01,-.77),(9.14,-.88)),
                     down=.95 if night else .36+.12*nod,
                     smile=.08 if night else keys(t,(7.43,.04),(8.3,.42),(8.84,.6),(9.94,.48),(10.7,.74),(11.2,.55)),
                     shut=blink(t,7.75,10.62,11.95,14.73),jaw=jaw,rounded=rounding)
        if not night:
            arm((75,47),(113,164),(86,273),mom=True)
            r=ease(t,7.62,8.48)-.05*ease(t,8.48,8.76)
            arm((-94,47),(-116-12*r,165-34*r),(-129-55*r,263-139*r),mom=True,angle=2.86,flip=-1)
            return
        # The cuff rests on the table. Needle tip and thread share a contact point.
        shape(grad(0,98,0,273,'743d35','b3643c','67323a'),(-430,102),(210,102),(320,420),(-420,420))
        for i in range(8):
            line('572d315f',1.7,(-380,113+i*23),(235,113+i*23))
            line('ef9a5957',.9,(-316,118+i*23),(142,118+i*23))
        oval(-26,220,191,37,'361d304c')
        pull=keys(t,(11.18,.48),(11.77,0),(11.88,0),(12.53,1),(12.68,.97),
                  (13.35,0),(13.48,0),(14.17,1),(14.32,.96),(15.01,0),(15.14,0),(15.8,1),(16,.95))
        slide=keys(t,(11.3,0),(12.44,0),(12.96,1),(14.06,1),(14.62,2),(15.73,2),(16,2.6))
        tx,ty=-70-3*slide,158-6*pull
        hx=tx-17*pull-14*sin(pi*pull)
        hy=ty-98*pull
        with at(tx,ty):
            shape(grad(-70,10,120,59,'ffe7a2','fff1ce','cbab99','a88385'),
                  (-130,63),(-90,35,-127,7,-46,2),(-4,-10,36,-29,98,-9),
                  (133,-1,162,17,181,44),(127,77),(43,93,-67,55,-130,63),edge=INK)
            shape('c9876548',(-119,54),(-14,36,4,-21,78,-10),(38,6,4,61,-119,54))
            line('fff1c5',4,(-79,14),(-54,13,-39,4,0,0))
            line('bc714e',1.4,(-47,0),(-20,6,15,1,121,33))
            for i in range(10):
                x=(i-slide)*9
                if x>0:
                    line('ab3e34',2,(x,2+.126*x),(x+4,2.6+.126*x))
            line('b06d59',1.5,(23,8),(21,31,30,61,-17,69))
            line('b06d59',1.2,(28,10),(27,31,36,61,-10,69))
            shape('9d4b4240',(33,7),(72,14,121,48,172,45),(149,61),(71,40))
            line('fff7d6',3,(80,14),(119,12,119,45,177,44))
        arm((75,51+breath),(117,158),(10+9*pull+7*sin(3*t),158-5*pull),'loose',True,2.9,-1)
        arm((-98,54+breath),(-162-16*pull,142-38*pull),(hx-36,hy-35),'pinch',True,.38+.1*pull)
        # A thin bright glint on the steel needle and the tightening red cotton.
        line('692e2a',2.4,(hx-3,hy-34),(hx+4,hy+3))
        line('fff1bf',1,(hx-3,hy-34),(hx+4,hy+3))
        line('a1332d',1.5,(tx,ty),(tx-45*(1-pull),ty-4,hx-45*(1-pull),hy-42,hx-3,hy-34))
        oval(hx-3,hy-34,1.8,2.2,'fffada')
        with at(139,218):
            oval(0,9,33,7,'50253288')
            box(-17,-44,34,47,grad(-17,0,17,0,'f97642','ab3326','722c34'))
            for i in range(14):
                line('ffc76c60',1,(-17,-41+i*3),(17,-39+i*3))
            oval(0,-44,20,6,'e5b376',INK)
            oval(0,-44,5,2,'683133')


def school(t,inside=False):
    rng=random.Random(13)
    box(-260,-200,1020,1400,grad(0,0,0,640,'75bcce','ffe8b1','fce2b6'))
    for i in range(84):
        x=rng.randrange(-150,700)
        y=rng.randrange(-20,284)
        oval(x,y,rng.randint(20,90),rng.randint(24,80),rng.choice(['679677','467569','91b778','c0cf74','bdd78c']))
    box(-170,221,900,410,'ffe9bf')
    for i in range(16):
        box(-120+i*53,140,50,87,grad(0,130,0,230,'964540','cb6e4c'))
        box(-120+i*53,140,7,95,'884243')
    box(-170,220,900,21,'744237')
    box(-170,241,900,43,'d5a776')
    for i in range(5):
        x=-180+193*i
        box(x,317,163,189,'6b6555')
        for j in range(3):
            box(x+6+j*52,323,45,178,grad(0,322,0,492,'528995','315b66'))
            shape('ddffff39',(x+5+j*52,375),(x+5+j*52,408),(x+50+j*52,345),(x+50+j*52,327))
        box(x,387,160,7,'724c36')
        box(x-5,504,174,11,'936451')
    box(-200,551,960,110,'44857e')
    box(-180,611,900,550,grad(0,600,50,1120,'fbc887','ffdda7','a9735b'))
    for i in range(-6,7):
        line('ad745566',2,(264+i*110,611),(270+i*273,1160))
    for y in [625,665,732,831,979]:
        line('96584344',2,(-150,y),(760,y))
    if inside:
        shape('254454a0',(-100,-100),(680,-100),(680,90),(-100,268))
        for x in (-41,486):
            box(x,-130,110,810,grad(x,0,x+112,0,'c08462','ffedbd','f4c083'))
            box(x,398,110,282,'387873')
            box(x-9,640,128,54,'244d56')
        box(5,-180,510,273,grad(8,0,8,93,'8b5541','784035'))
    else:
        box(119,108,308,77,'753f36')
        box(124,114,298,64,'ffda96')
        label(273,155,'SD  TUNAS  BANGSA',23,'743c34')
        line('774e38',5,(61,51),(61,650))
        shape('f24835',(63,57),(100,42,120,79,175,61),(175,95),(123,113,98,77,63,90))
        shape('fff8e4',(63,90),(98,77,123,113,175,95),(175,129),(118,144,94,113,63,124))
    for i in range(59):
        x=rng.choice([-12,541])+rng.randrange(-70,70)
        y=rng.randrange(570,683)
        oval(x,y,rng.randrange(6,39),rng.randrange(6,29),rng.choice(['608e68','35675f','a5b85a','a4c47b']))
    for x,y,r in [(43,218,220),(423,34,190)]:
        oval(x,y,r,r,glow(x,y,r,'fff9c266','fff9c200'))


def room(night):
    box(-270,-380,1100,1800,grad(-70,12,558,580,*(
        ['39253d','593040','1a1a35'] if night else ['e6ac71','b86b4b','7b4340'])))
    for i in range(-1,14):
        line('40203945',3,(i*61,-120),(i*61,720))
    box(-45,5,273,513,'4b2a37')
    box(-30,16,239,466,grad(0,0,0,507,*(
        ['141d49','375386','da7568'] if night else ['78baca','fff1be','ffbb68'])))
    if night:
        oval(117,134,35,35,'fff5be')
        oval(132,120,33,35,'203261')
        oval(107,140,115,115,glow(107,140,115,'fff6d040','fdf6f200'))
    rng=random.Random(17)
    for i in range(42):
        x,y=rng.randrange(0,180),rng.randrange(31,425)
        oval(x,y,1.6,1.6,'ffffcca8')
    for i in range(15):
        x,y=rng.randrange(-50,160),rng.randrange(322,425)
        oval(x,y,50,65,rng.choice(['1e2747','192042'] if night else ['65865e','8caa6b']))
    for y in (206,364,474):
        box(-60,y,269,14,'693739')
        box(-60,y,269,2,'e09062')
    box(31,15,16,461,'55303a')
    box(177,15,16,461,'55303a')
    box(-44,483,286,23,'683332')
    box(-44,483,286,5,'ec9567')
    for x in (293,493):
        box(x,57,138,170,'4b2634')
        box(x+8,66,122,150,'c88156')
        box(x+14,72,110,137,'e7b780')
        oval(x+64,130,35,34,'994446')
        shape('565158',(x+15,188),(x+69,123),(x+108,184),(x+124,163),(x+124,209),(x+15,209))
    box(400,372,332,465,'382034')
    for i in range(10):
        box(413+19*i,400+i%3*8,17,90,['743e49','965548','535569'][i%3])
    box(400,363,373,18,'74413e')
    box(400,488,373,18,'59313a')
    if night:
        box(-230,-245,1000,1390,'141a385c')


def lamp(t):
    with at(32,676,1):
        oval(2,1,98,20,'4a2637a4')
        oval(0,-8,68,15,grad(0,-24,0,7,'fecb63','87462c'),INK)
        line('302234',16,(0,-12),(-24,-102),(-14,-245),(41,-285))
        line('d09254',4,(3,-12),(-21,-102),(-11,-245),(41,-285))
        with at(58,-258,1,-.53):
            box(-22,-67,44,44,'8a4630')
            oval(0,-65,22,5,'d89842')
            shape(grad(-80,-58,74,27,'6b3732','ca7831','ffbd43','87502e'),
                  (-16,-43),(-56,-39,-68,-10,-83,35),(83,35),(70,-11,48,-41,15,-43),edge=INK)
            oval(0,35,83,14,'ffcc67',INK)
            oval(0,36,46,11,'fff8c0')
            oval(0,39,112,112,glow(0,39,112,'fff9b8bc','ffb74550','ffaf4000'))
        shape(grad(73,-238,183,-8,'ffde7680','ffc04800'),(4,-187),(123,-259),(398,-22),(96,55))


CAPTIONS=[
    (.25,1.73,'Hari itu, semua anak'),
    (1.73,3.53,'memakai seragam baru.'),
    (4.1,5.35,'Hanya Raka yang'),
    (5.35,6.87,'bajunya kebesaran.'),
    (7.58,8.91,'Ibunya bilang,'),
    (9.0,10.91,'“Biar awet, Nak.”'),
    (11.32,12.99,'Malam-malam, ia kecilkan'),
    (12.99,15.57,'jahitannya sedikit demi sedikit.'),
    (16.22,17.86,'Teman-teman menertawakan'),
    (17.86,19.86,'lengan bajunya yang panjang.'),
]


def scene(t):
    if t<3.76:
        # School gate. Footfalls arrive out of phase.
        with at(-10-14*t,0,1.1):
            school(t)
        child(t,388-15*t,433-4*t,.79+.026*t,'walk',True)
        child(t,78+17*t,470-12*t,.93+.102*t,'walk')
    elif t<7.33:
        q=ease(t,3.76,7.33)
        with at(-64*q,0,1+.17*q):
            school(t,True)
        with at(219,409,1+.19*q):
            child(t,0,0,1.16,'big')
    elif t<11.16:
        q=ease(t,7.33,11.16)
        with at(-60*q,0,1+.07*q):
            room(False)
        with at(304,343,1+.16*q):
            with at(-304,-343):
                mother(t,False)
        # Over the child's shoulder.
        with at(19-30*q,679+5*sin(3*t),1.2):
            torso()
            oval(-5,-98,126,130,grad(-90,-160,100,-18,'402c36','1b1d2c'))
            oval(92,-57,20,26,'e99065',INK)
            hair(False,grad(4,-119,14,-47,'64403a','221e2b'))
    elif t<16.03:
        # Cut on the second stitch. The same rig and clock drive both sizes.
        if t<13.06:
            q=ease(t,11.16,13.18)
            zoom=1+.108*q
            x,y=270,416+35*q
        elif t<14.88:
            q=ease(t,13.06,14.88)
            zoom=2.24+.13*q
            x,y=257+15*q,565-45*ease(t,13.53,14.2)
        else:
            q=ease(t,14.88,16.03)
            zoom=1.29-.055*q
            x,y=292,406
        with at(270,419,zoom):
            with at(-x,-y):
                room(True)
                mother(t,True)
                lamp(t)
                oval(102,501,466,466,glow(102,501,466,'ffd05939','ff984200'))
    else:
        q=ease(t,16.03,20)
        with at(-45*q,0,1+.12*q):
            school(t,True)
        child(t,85-100*q,420,.94,'point',True)
        child(t,387-62*q,443-29*q,1.053+.18*q,'hide')

    # Lantern glow, dust in the rim light, optical falloff.
    night=11.16<=t<16.03
    box(0,0,540,960,glow(76,195,585,'ffe59e2b','ffb87900'))
    box(0,0,540,960,glow(280,399,632,'30192900','30192900','210f2f62'))
    for i in range(22):
        x=(i*103+16*sin(.71*t+i))%580-20
        y=(i*153-14*t)%903-13
        r=1.3+.7*cos(i*4+t)
        oval(x,y,r,r,'ffefb949' if night else 'fff8d767')

    box(0,600,540,360,grad(0,600,0,960,'140e2000','140e2091','160d20ea'))
    for start,end,words in CAPTIONS:
        if start<=t<end:
            size=27 if len(words)<26 else 24
            label(271,803,words,size,'271422')
            label(270,801,words,size,'fff9e5')
    alpha=1-ease(t,0,.26)+ease(t,19.66,20)
    if alpha:
        box(0,0,540,960,'1a1222%02x'%int(255*alpha))


def frame(t, width=720):
    global C
    image=cairo.ImageSurface(cairo.FORMAT_RGB24,width,width*16//9)
    C=cairo.Context(image)
    C.scale(width/540,width/540)
    C.set_line_cap(cairo.LINE_CAP_ROUND)
    C.set_line_join(cairo.LINE_JOIN_ROUND)
    scene(t)
    image.flush()
    return image


def render(output):
    cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-s','720x1280','-pix_fmt','bgr0',
         '-r',str(FPS),'-i','-','-i',str(REFERENCE),'-map','0:v','-map','1:a:0',
         '-c:v','libx264','-threads','4','-preset','veryfast','-crf','15','-pix_fmt','yuv420p',
         '-c:a','copy','-movflags','+faststart',str(output)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as encoder:
        for i in range(20*FPS):
            encoder.stdin.write(frame(i/FPS).get_data())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError('Video gagal dirakit.')


if __name__=='__main__':
    import sys
    render(sys.argv[1])
