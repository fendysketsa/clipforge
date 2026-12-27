"""Paint the original backdrop and transparent foreground for Jejak di Beranda."""
from math import exp, sin
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw, ImageFilter


SIZE = 1024, 576
ART = Path(__file__).parent / 'art'


def backdrop():
    width, height = SIZE
    image = Image.new('RGB', SIZE)
    colors = []
    for y in range(height):
        t = y/height
        for x in range(width):
            u = x/width
            glow = exp(-((u-.23)**2*8 + (t-.46)**2*17))
            colors.append((round(66+147*t+42*glow), round(60+115*t+30*glow),
                           round(105+56*t+3*glow)))
    image.putdata(colors)
    pen = ImageDraw.Draw(image)
    pen.ellipse((170, 161, 261, 252), fill='#ffd8a8')
    clouds = Image.new('RGBA', SIZE)
    brush = ImageDraw.Draw(clouds)
    for x, y, w in [(126, 218, 200), (300, 198, 280), (617, 133, 185), (725, 168, 246), (23, 138, 167)]:
        brush.polygon([(x,y), (x+w*.28,y-8), (x+w*.72,y-6), (x+w,y+1), (x+w*.58,y+7)],
                      fill=(255, 206, 170, 75))
    image = Image.alpha_composite(image.convert('RGBA'), clouds.filter(ImageFilter.GaussianBlur(4)))
    pen = ImageDraw.Draw(image)
    for lower, amplitude, shade, phase in [
        (.52, .074, '#a18090', .4), (.60, .067, '#826e87', 1.4), (.66, .069, '#605970', 3.7),
    ]:
        crest = [(x, height*(lower + amplitude*sin(x/width*10+phase)*.54
                              + amplitude*sin(x/width*23+phase)*.44)) for x in range(0,width+8,8)]
        pen.polygon([(0,height), *crest, (width,height)], fill=shade)
    rng = Random(626)
    for _ in range(100):
        x, y = rng.randrange(width), rng.randrange(355, 410)
        span = rng.randrange(3, 11)
        pen.polygon([(x-span,y+13),(x,y-span),(x+span,y+13)], fill='#595268')
    for x,y in [(350,383),(389,389),(406,383),(527,373),(548,381),(619,392),(689,378),(714,370),
                (731,372),(789,391),(824,365),(862,372),(291,396),(265,385)]:
        pen.ellipse((x-2,y-2,x+2,y+2),fill='#ffd49e')
    pen.polygon([(0,435),(1024,424),(1024,576),(0,576)], fill='#77666c')
    for pts in [
        [(0,479),(1024,466)], [(0,525),(1024,514)], [(0,553),(1024,550)],
        [(151,436),(15,576)], [(312,436),(236,576)], [(488,433),(506,576)],
        [(693,429),(809,576)], [(866,428),(1024,544)],
    ]:
        pen.line(pts,fill='#5b505b',width=2)
    pen.polygon([(0,399),(1024,393),(1024,405),(0,411)],fill='#60505c')
    pen.line((0,400,1024,394),fill='#bb9184',width=3)
    for x in (129, 365, 679, 912):
        pen.polygon([(x,398),(x+12,397),(x+7,432),(x-4,435)],fill='#5a4d5b')
    pen.line((0,435,1024,424),fill='#b29080',width=3)
    return image


def foreground():
    image = Image.new('RGBA', SIZE)
    pen = ImageDraw.Draw(image)
    pen.polygon([(0,0),(62,0),(47,576),(0,576)],fill='#28283f')
    pen.polygon([(0,0),(1024,0),(1024,16),(917,9),(44,30),(0,59)],fill='#332c42')
    pen.line((60,20,47,575),fill='#8a6466',width=3)
    pen.polygon([(990,0),(1024,0),(1024,576),(975,576)],fill='#29273c')
    pen.line((991,35,977,573),fill='#7b5864',width=3)
    for x,y in [(18,572),(38,566),(930,573),(970,567),(982,551)]:
        for dx,dy in [(-35,-42),(-13,-70),(2,-54),(24,-55),(41,-25)]:
            pen.polygon([(x-1,y+14),(x+dx,y+dy),(x+dx+11,y+dy+15),(x+5,y+14)],fill='#3b3546')
    return image.filter(ImageFilter.GaussianBlur(1.35))


if __name__ == '__main__':
    ART.mkdir(exist_ok=True)
    backdrop().convert('RGB').save(ART / 'beranda-background.png', optimize=True)
    foreground().save(ART / 'beranda-foreground.png', optimize=True)
