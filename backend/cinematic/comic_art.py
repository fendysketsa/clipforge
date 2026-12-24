"""Original vector panels for the Pasar Pucuk comic preset."""

from html import escape
from random import Random


def _use(name, x=0, y=0, scale=1, *, flip=False):
    return (f'<use xlink:href="#{name}" transform="translate({x} {y}) '
            f'scale({-scale if flip else scale} {scale})"/>')


def _path(points, fill, width=5):
    return f'<path d="{points}" fill="{fill}" stroke-width="{width}"/>'


def _text(x, y, text, *, size=45, color='#fce4ad', anchor='start', rotation=0):
    return (f'<text x="{x}" y="{y}" fill="{color}" stroke="none" text-anchor="{anchor}" '
            f'font-family="DejaVu Sans" font-weight="bold" font-size="{size}" '
            f'transform="rotate({rotation} {x} {y})">{escape(text)}</text>')


_DEFS = '''
<pattern id="dots" width="13" height="13" patternUnits="userSpaceOnUse">
 <circle cx="3" cy="3" r="1.6" fill="#221b27" opacity=".22" stroke="none"/>
</pattern>
<pattern id="tile" width="110" height="74" patternUnits="userSpaceOnUse">
 <path d="M0 74V0H110" fill="none" stroke="#ebc980" stroke-width="3"/>
 <path d="M5 66H105" fill="none" stroke="#ac795b" stroke-width="2" opacity=".56"/>
</pattern>
<pattern id="stripes" width="132" height="74" patternUnits="userSpaceOnUse" patternTransform="skewX(-18)">
 <path d="M0 0H132V74H0Z" fill="#f2cb8a" stroke="none"/>
 <path d="M0 0H66V74H0Z" fill="#b9503b" stroke="none"/>
 <path d="M0 62H132" stroke="#6e3836" stroke-width="4" opacity=".5"/>
</pattern>
<linearGradient id="room" x2="0" y2="1">
 <stop stop-color="#39756f"/><stop offset="1" stop-color="#70a395"/>
</linearGradient>
<linearGradient id="sun" x2="0" y2="1">
 <stop stop-color="#76bbae"/><stop offset=".75" stop-color="#e3d28d"/><stop offset="1" stop-color="#d69866"/>
</linearGradient>
<linearGradient id="rain" x2="0" y2="1">
 <stop stop-color="#344d65"/><stop offset="1" stop-color="#81a6a8"/>
</linearGradient>
<linearGradient id="paper" x2=".76" y2="1">
 <stop stop-color="#f7d98d"/><stop offset="1" stop-color="#cc9057"/>
</linearGradient>
<linearGradient id="wood" x2="0" y2="1">
 <stop stop-color="#c37c4e"/><stop offset="1" stop-color="#81453d"/>
</linearGradient>
<radialGradient id="insert">
 <stop stop-color="#4f9285"/><stop offset="1" stop-color="#213d43"/>
</radialGradient>
<radialGradient id="vignette" r=".75">
 <stop offset=".46" stop-color="#201528" stop-opacity="0"/><stop offset="1" stop-color="#201528" stop-opacity=".35"/>
</radialGradient>
<g id="jar">
 <path d="M4 20Q0 26 0 36V102Q0 115 14 115H43Q56 114 56 102V36Q56 26 51 20Z" fill="#eabb74"/>
 <path d="M0 52H56V89H0Z" fill="#ede3a9"/><path d="M12 65H45M13 76H36" fill="none" stroke="#a66e53" stroke-width="3"/>
 <path d="M2 3Q28 -2 54 3V22H2Z" fill="#bc5a40"/><path d="M14 29V43" stroke="#fff0bf" stroke-width="5"/>
</g>
<g id="riceparcel">
 <path d="M-108 30L-76-64 32-82 97-16 113 42 13 78Z" fill="url(#paper)"/>
 <path d="M-108 30L-44 13 13 78ZM-76-64L-44 13 97-16 32-82Z" fill="#e7b472"/>
 <path d="M-44 13L32-82M97-16L13 78" fill="none" stroke="#845333" stroke-width="3"/>
 <path d="M-67-48L-47-38M54-40L73-23M1 47L10 52M65 36L90 22" fill="none" stroke="#a96e45" stroke-width="3"/>
 <path d="M-47 14L-33 1 14 11 23 31-8 39Z" fill="#f5d458" stroke-width="3"/>
</g>
<g id="egg">
 <path d="M-60 10Q-65-42-29-65Q9-92 43-57Q77-19 57 20Q35 54-8 54Q-56 50-60 10Z" fill="#fff1bb"/>
 <path d="M-56 25Q-17 52 46 21Q37 54-9 54Q-44 50-56 25Z" fill="#d4ad72" stroke="none"/>
 <ellipse cx="3" cy="-4" rx="36" ry="33" fill="#ec9a44" stroke-width="4"/>
 <path d="M-18-13Q-10-30 11-28" stroke="#ffde6e" stroke-width="5" fill="none"/>
</g>
<g id="chili">
 <path d="M-70 30Q-36 45 12 17Q32 4 38-23Q71-44 77-9Q76 64 3 67Q-50 64-70 30Z" fill="#cd4b37"/>
 <path d="M48-22Q53-47 76-53L82-43Q62-37 60-20" fill="#83a155"/>
 <path d="M-31 47Q21 48 48 15" stroke="#f58356" stroke-width="6" fill="none"/>
</g>
<g id="sleeve">
 <path d="M-22 262Q-83 285-101 408L-48 426-4 337ZM153 261Q217 282 227 399L178 424 131 340Z" fill="currentColor"/>
 <path d="M-97 400L-46 418-42 443-67 536-112 516ZM180 414L226 389 244 516 195 534Z" fill="#d88957"/>
</g>
<g id="dimas">
 <use xlink:href="#sleeve" color="#e8db9e"/>
 <path d="M-25 265Q10 240 62 244Q120 238 158 265L172 549H-40Z" fill="#f3e1ad"/>
 <path d="M-6 266L15 261 29 319H115L132 255 153 266 143 346 165 549H-28L-11 350Z" fill="#698f70"/>
 <path d="M7 405H130L127 479Q74 502 11 480Z" fill="#86a281"/>
 <path d="M19 363H115M25 419H113M-7 468L3 511M145 449L152 508" stroke="#3c6054" fill="none" stroke-width="3"/>
 <path d="M-4 130Q-41 114-33 151Q-26 179-5 176M134 124Q171 122 154 157Q144 174 134 165" fill="#dd9367"/>
 <path d="M28 207L24 263Q56 296 96 263L96 203Z" fill="#d98b61"/>
 <path d="M-12 110Q-4 61 69 61Q123 64 141 113L141 155Q137 180 121 192Q110 229 69 237Q17 235 0 194Q-16 179-12 110Z" fill="#ecac77"/>
 <path d="M-13 160Q1 218 65 224Q110 224 132 173Q124 233 70 237Q10 235-6 185Z" fill="#d98964" stroke="none"/>
 <path d="M-17 148Q-41 94-18 58Q-8 15 41 28Q70 3 104 29Q140 31 154 61Q169 84 148 123L138 146 126 109Q108 108 102 78Q71 114 19 98L6 129Z" fill="#252c31"/>
 <path d="M-8 71Q14 43 52 55M68 61Q90 55 108 43M126 70L142 84" fill="none" stroke="#566061" stroke-width="5"/>
 <path d="M17 134Q30 127 43 133M86 131Q101 119 118 129" fill="none" stroke-width="7"/>
 <ellipse cx="32" cy="153" rx="12" ry="15" fill="#fff0c4" stroke-width="2"/><ellipse cx="103" cy="150" rx="12" ry="15" fill="#fff0c4" stroke-width="2"/>
 <ellipse cx="34" cy="154" rx="5" ry="8" fill="#262331" stroke="none"/><ellipse cx="105" cy="152" rx="5" ry="8" fill="#262331" stroke="none"/>
 <path d="M69 155L60 175 73 177M48 194Q68 209 88 191" fill="none" stroke-width="4"/>
 <path d="M11 181L22 177M110 177L122 171" stroke="#c77556" stroke-width="3"/>
 <path d="M-34 284L-12 269 11 341-17 369Z" fill="#ba5c44"/><path d="M-30 298L-9 285M-24 322L-2 308M-17 347L4 330" fill="none" stroke="#edd19a" stroke-width="4"/>
</g>
<g id="rini">
 <use xlink:href="#sleeve" color="#b87258"/>
 <path d="M-30 270Q61 227 161 267L183 549H-50Z" fill="#a96152"/>
 <path d="M-43 284Q52 263 156 286L154 329 177 551H-39L-20 369Z" fill="#99674d"/>
 <path d="M7 389H119L116 458Q61 482 13 456Z" fill="#b78759"/>
 <path d="M-38 340Q60 275 164 335M-34 377Q50 316 153 372M-36 515Q47 476 162 519" fill="none" stroke="#c79566" stroke-width="4"/>
 <path d="M-38 248Q-62 189-41 116Q-12 42 11 36Q58 8 109 36Q156 62 173 119L174 243 153 293Q87 326 14 291Z" fill="#e1a744"/>
 <path d="M-20 155Q-15 89 60 75Q115 74 147 148L141 201Q119 251 67 248Q11 248-12 205Z" fill="#d68d60"/>
 <path d="M-3 145Q9 102 66 95Q121 95 135 149L131 195Q110 228 66 232Q24 231 2 198Z" fill="#eeaa76" stroke="none"/>
 <path d="M-38 142Q-24 69 43 45Q101 23 147 94Q97 62 55 82Q14 103-12 171ZM-40 187Q-28 253 34 278Q95 289 150 234L155 273Q93 320 26 287Q-31 271-40 235Z" fill="#bc7a3c" stroke="none"/>
 <path d="M-24 145Q7 56 85 57M-19 239Q32 302 107 273" fill="none" stroke="#f5c661" stroke-width="5"/>
 <path d="M16 146Q31 133 47 141M82 136Q96 126 114 138" fill="none" stroke-width="6"/>
 <ellipse cx="34" cy="157" rx="15" ry="13" fill="#f8d89f" stroke="#454449" stroke-width="3"/>
 <ellipse cx="101" cy="153" rx="16" ry="13" fill="#f8d89f" stroke="#454449" stroke-width="3"/>
 <path d="M49 157Q65 149 85 155M19 155L4 151M118 150L132 143M67 153L59 175 71 178M48 196Q66 206 89 191" fill="none" stroke-width="4"/>
 <circle cx="34" cy="159" r="5" fill="#2b2930"/><circle cx="101" cy="155" r="5" fill="#2b2930"/>
</g>
<g id="arif">
 <use xlink:href="#sleeve" color="#527487"/>
 <path d="M-32 268Q56 225 159 266L180 550H-53Z" fill="#486477"/>
 <path d="M-44 343Q66 326 168 353L170 398Q54 366-48 389Z" fill="#d5bb72"/>
 <path d="M17 218L20 265 74 290 103 265 109 208Z" fill="#b77a5b"/>
 <path d="M-5 110Q0 49 57 61Q119 50 144 111L142 165Q134 230 76 240Q17 238 3 200Z" fill="#d19a6b"/>
 <path d="M-19 121Q-30 38 37 22Q105 2 149 65L148 105 186 112 176 128 53 117-16 133Z" fill="#4c635c"/>
 <path d="M-6 88Q52 69 121 86M62 38L88 39" fill="none" stroke="#94a37d" stroke-width="5"/>
 <path d="M16 146Q25 140 39 144M85 143Q99 135 112 142M64 152L57 173 72 177" fill="none" stroke-width="5"/>
 <ellipse cx="32" cy="157" rx="5" ry="7" fill="#242431"/><ellipse cx="103" cy="154" rx="5" ry="7" fill="#242431"/>
 <path d="M37 191Q58 174 97 184L104 194Q72 187 40 201Z" fill="#463633" stroke-width="2"/>
 <path d="M51 207Q74 215 94 201" fill="none" stroke-width="4"/>
</g>
'''


def _wall():
    jars = ''.join(_use('jar', x, y, s) for x, y, s in (
        (47, 113, 1), (113, 125, .9), (179, 104, 1.1), (250, 149, .68), (303, 134, .83),
        (859, 118, .95), (926, 132, .83), (984, 103, 1.08), (1055, 136, .8)))
    return ('''
        <path d="M-20-20H1300V740H-20Z" fill="url(#room)"/>
        <path d="M-20 250H1300V550H-20Z" fill="#c89f6b"/><path d="M-20 250H1300V550H-20Z" fill="url(#tile)" stroke="none"/>
        <path d="M322 65L801 88 806 443H336Z" fill="#583f35" stroke-width="13"/>
        <path d="M355 101L756 113 771 410 360 423Z" fill="url(#sun)" stroke-width="8"/>
        <path d="M551 107V415M354 239L763 246" fill="none" stroke="#5e5343" stroke-width="10"/>
        <path d="M377 132L462 136 369 253ZM637 118L725 120 658 244 567 242Z" fill="#ffffd7" stroke="none" opacity=".22"/>
        <path d="M10 226H345V248H10ZM830 227H1150V249H830Z" fill="#92583f" stroke-width="7"/>
        <path d="M11 239H333M852 238H1127" fill="none" stroke="#da9362" stroke-width="3"/>
    ''' + jars)


def _table():
    grain = ''.join(_path(f'M{x} {y}q40-10 102-3t147-2', 'none', 2)
                    for x, y in ((26, 584), (622, 570), (844, 589), (112, 675), (419, 650), (775, 687)))
    return ('''
        <path d="M-50 560L265 481 1098 484 1327 549 1320 736H-50Z" fill="url(#wood)" stroke-width="8"/>
        <path d="M-50 626L1327 601M-45 677L1327 668" fill="none" stroke="#704137" stroke-width="5"/>
        <path d="M-20 565L1320 546" fill="none" stroke="#ed9e62" stroke-width="5"/>
    ''' + f'<g opacity=".32">{grain}</g>')


def _case():
    trays = ''.join(_path(f'M{x} 490l125-4 29 58-181 8Z', color)
                    for x, color in ((183, '#a98159'), (379, '#cda75e'), (594, '#8e9b60'), (795, '#d8b67c')))
    rng = Random(512)
    food = []
    for x, color in ((194, '#d89b49'), (391, '#f1c77d'), (606, '#91a553'), (800, '#d69a59')):
        for _ in range(14):
            cx, cy = x+rng.randint(0, 102), rng.randint(493, 537)
            food.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rng.randint(8, 20)}" ry="8" fill="{color}" stroke-width="2"/>')
    return ('''
        <path d="M113 461L996 450 1072 579 64 618Z" fill="#8aaf9b" stroke-width="9"/>
        <path d="M137 470L972 460 1044 565 91 596Z" fill="#58766a"/>
    ''' + trays + ''.join(food) + '''
        <path d="M161 470L299 468 203 591 109 595ZM694 466L736 465 650 578 610 579Z" fill="#f8f9c8" stroke="none" opacity=".34"/>
        <path d="M112 465L64 614M293 467L262 597M549 460L546 588M779 456L810 579M994 454L1071 576" fill="none" stroke="#cfdbaf" stroke-width="6"/>
        <path d="M63 612L1074 575V616L65 652Z" fill="#82513d" stroke-width="7"/>
    ''')


def _market(rainy):
    sky = 'rain' if rainy else 'sun'
    roof = ('#44778a', '#35616f', '#669997') if rainy else ('#ac654f', '#76564b', '#d69a66')
    street = '#627a80' if rainy else '#c49e76'
    stalls = []
    for i in range(6):
        left, top = 85 + 185*i, 164 + (i%3)*22
        stalls.append(f'<g transform="translate({left} {top})">')
        stalls.append(_path(f'M-30 104L37 6 136 4 217 108Z', roof[i%3], 7))
        stalls.append(_path('M-11 108H189V288H-11Z', ('#b78a62', '#b2a475')[i%2]))
        stalls.append(_path('M9 128H172V213H9Z', '#4b6964'))
        stalls.append(_path('M-15 145H191L173 186H-24Z', 'url(#stripes)'))
        stalls.append(_path('M-15 264H193M24 251V201M158 250V200', 'none'))
        stalls.append('</g>')
    textures = []
    rng = Random(22)
    for i in range(97 if rainy else 42):
        x, y = rng.randrange(0, 1280), rng.randrange(20 if rainy else 481, 720)
        color = '#c9ddd0' if rainy else '#edc997'
        points = f'M{x} {y}l-21 45' if rainy else f'M{x} {y}l{rng.randrange(16, 81)} -4'
        textures.append(f'<path d="{points}" fill="none" stroke="{color}" stroke-width="2.5" opacity=".48"/>')
    return (f'<path d="M0 0H1280V720H0Z" fill="url(#{sky})"/>'
            '<path d="M0 156Q80 73 198 148Q290 25 438 157Q615 76 770 156Q919 55 1021 164Q1205 80 1280 165V391H0Z" fill="#67896e" stroke-width="6"/>'
            + ''.join(stalls)
            + f'<path d="M0 487L576 414 814 417 1280 447V720H0Z" fill="{street}" stroke-width="7"/>'
            + _path('M-38-20L346-15 473 143 401 166-27 140ZM1019-20H1301V178L946 164 904 143Z', roof[0], 8)
            + _path('M35 128L54 608M1230 147L1175 583M85 377L287 390M951 384L1140 394', 'none', 9)
            + ''.join(textures))


def _rays():
    rays = []
    for angle in range(0, 360, 18):
        rays.append(f'<path d="M638-142L669-154 645 164Z" transform="rotate({angle} 640 345)"/>')
    return ('<path d="M0 0H1280V720H0Z" fill="url(#insert)"/><g fill="#f5d775" stroke="none" opacity=".14">'
            + ''.join(rays) + '</g>')


def _parcel_stack(rows):
    return ''.join(_use('riceparcel', 343 + col*191 + (row%2)*58, 335+row*94, .75 + row*.14)
                   for row in range(rows) for col in range(4))


def _food(view):
    if view == 'nasi':
        return (_rays() + _table() + _parcel_stack(3)
                + _text(640, 181, '12', size=123, anchor='middle', rotation=-8)
                + _path('M459 187L440 127 479 162ZM844 202L891 169 867 225Z', '#f3d364', 3))
    if view == 'telur':
        food = ''.join(_use('egg', x, y, scale) for x, y, scale in (
            (562, 305, 1.26), (749, 338, 1.1), (432, 417, 1.02), (653, 437, 1.35), (832, 466, 1.09)))
    else:
        food = ''.join(_use('chili', x, y, scale, flip=flip) for x, y, scale, flip in (
            (531, 319, 1.5, False), (740, 339, 1.4, True), (464, 427, 1.18, True),
            (662, 435, 1.43, False), (835, 438, 1.18, True)))
    return (_rays()
            + '<ellipse cx="640" cy="531" rx="410" ry="95" fill="#2a3031" opacity=".53" stroke="none"/>'
            + '<ellipse cx="640" cy="474" rx="392" ry="150" fill="#dae0a7" stroke-width="9"/>'
            + '<ellipse cx="640" cy="435" rx="339" ry="119" fill="#795040" stroke-width="7"/>'
            + food
            + _path('M296 294L240 246 300 260ZM934 285L985 237 970 295ZM853 214L868 135 898 172Z', '#f3d364', 4))


def _note(view, variant):
    label = 'PESANAN' if view == 'pesanan' else 'CATATAN'
    marks = ('6  biasa', '6  tanpa sambal') if view == 'pesanan' else ('Baca pesanan', 'Pisah. Hitung.')
    fold = (_path('M264 342L606 318 670 383 295 427Z', '#e8bd7e')
            if view == 'buku' and variant == 0 else '')
    return (_rays() + _table() + '''
        <g transform="translate(191 59) rotate(-8 450 297)">
        <path d="M193 93L697 94 685 559 216 572Z" fill="#563b37" opacity=".56" stroke="none"/>
        <path d="M182 77L686 80 679 544 204 560Z" fill="#f5dfa2" stroke-width="7"/>
        <path d="M221 212H649M221 299H649M221 388H649M221 478H649" fill="none" stroke="#c79b67" stroke-width="3"/>
        <path d="M225 87L239 552" fill="none" stroke="#ce725e" stroke-width="4"/>
    ''' + _text(273, 178, label, size=57, color='#3a403b')
            + _text(275, 284, marks[0], size=49, color='#97563e')
            + _text(275, 371, marks[1], size=36, color='#97563e') + fold + '''
        </g><g transform="translate(967 214) rotate(27)">
        <path d="M0 0H34V301L18 356 0 301Z" fill="#d49342"/>
        <path d="M0 0H34V45H0Z" fill="#b85f53"/><path d="M11 60V295" fill="none" stroke="#f4c665" stroke-width="4"/>
        <path d="M8 327L18 356 26 328Z" fill="#292b31"/></g>
    ''')


def _clock():
    ticks = ''.join(f'<path d="M640 137v{19 if i%3 else 28}" transform="rotate({i*30} 640 335)" stroke-width="7"/>'
                    for i in range(12))
    return (_rays()
            + '<circle cx="647" cy="348" r="231" fill="#25383b" stroke-width="7"/>'
            + '<circle cx="640" cy="335" r="223" fill="#d79352" stroke-width="9"/>'
            + '<circle cx="640" cy="335" r="199" fill="#f1dfa8" stroke-width="6"/>'
            + ticks + _path('M640 335L785 396 651 352ZM640 335L589 208 626 352Z', '#4b4a41')
            + '<circle cx="640" cy="335" r="17" fill="#b65646" stroke-width="4"/>'
            + _text(922, 354, '9', size=110, rotation=9)
            + _text(931, 402, 'MENIT', size=36, rotation=9))


def _boxes(variant):
    label = 'TANPA' if variant else '12'
    return (_rays() + _table() + _parcel_stack(2) + '''
        <path d="M822 475L835 231Q851 187 879 189L902 236H978Q991 182 1020 181L1052 225 1074 478Q994 526 822 475Z" fill="url(#paper)" stroke-width="7"/>
        <path d="M860 241Q881 227 903 236M978 235Q1009 224 1037 234M833 441L875 428M1010 467L1041 413" fill="none" stroke="#a76c46" stroke-width="4"/>
        <path d="M853 311L1049 300 1052 387 857 391Z" fill="#f3cb66"/>
    ''' + _text(952, 363, label, color='#483d32', anchor='middle', size=41, rotation=-3))


def _kitchen(variant):
    steam = ''.join(_path(f'M{x} 398q-53-48-7-83t5-78', 'none', 5) for x in (695, 745, 795))
    return (_wall() + _use('dimas', 305, 139, .97) + _use('rini', 970, 184, .83, flip=True)
            + _table() + '''
        <ellipse cx="759" cy="533" rx="200" ry="39" fill="#523f39" stroke-width="6"/>
        <path d="M591 423L638 550Q738 593 880 542L925 423Z" fill="#627e81" stroke-width="8"/>
        <ellipse cx="757" cy="423" rx="166" ry="47" fill="#8d5945" stroke-width="8"/>
        <path d="M614 418Q743 456 901 418M657 522Q733 548 826 526" fill="none" stroke="#b39470" stroke-width="5"/>
        <path d="M890 438L1076 393 1092 401 1085 420 892 463Z" fill="#ad7d50" stroke-width="7"/>
    ''' + (f'<g stroke="#f4dc9e" opacity=".72">{steam}</g>' if not variant
             else _use('riceparcel', 414, 564, .95)))


def panel_svg(view, variant, size):
    if view == 'pasar' or view == 'hujan':
        art = _market(view == 'hujan')
        if view == 'pasar':
            art += (_path('M367 212L855 196 861 269 374 288Z', '#41665b', 7)
                    + _text(608, 255, 'PASAR PUCUK', anchor='middle', size=43, rotation=-2))
        if view == 'hujan' and variant:
            art += _use('dimas', 675, 251, .78, flip=True) + _use('riceparcel', 501, 557, .54)
    elif view in ('warung', 'penutup', 'dimas', 'bu-rini', 'pelanggan'):
        left, right = {
            'warung': (('dimas', 365, 111, 1.03), ('rini', 966, 117, 1.05)),
            'penutup': (('dimas', 440, 100, 1.17), ('rini', 968, 184, .82)),
            'dimas': (('dimas', 468, 45, 1.43), ('rini', 1070, 199, .72)),
            'bu-rini': (('dimas', 154, 193, .77), ('rini', 815, 47, 1.45)),
            'pelanggan': (('dimas', 227, 171, .89), ('arif', 905, 90, 1.18)),
        }[view]
        art = _wall() + _use(*left) + _use(*right, flip=True) + _table()
        if view == 'pelanggan' and variant:
            art = (_market(True) + _use('dimas', 323, 173, .92) + _use('arif', 912, 119, 1.08, flip=True)
                   + _use('riceparcel', 683, 565, 1.02))
        elif view in ('warung', 'penutup', 'pelanggan'):
            art += _case()
        else:
            art += _use('riceparcel', 443, 533, .99) + _use('jar', 921, 441, 1.03)
    elif view in ('nasi', 'telur', 'cabe'):
        art = _food(view)
    elif view in ('pesanan', 'buku'):
        art = _note(view, variant)
    elif view == 'kotak':
        art = _boxes(variant)
    elif view == 'jam':
        art = _clock()
    else:
        art = _kitchen(variant)
    width, height = size
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{width}" height="{height}" viewBox="0 0 1280 720"><defs>{_DEFS}</defs>'
            f'<g stroke="#302935" stroke-width="5" stroke-linejoin="round" stroke-linecap="round">{art}</g>'
            '<path d="M0 0H1280V720H0Z" fill="url(#dots)" stroke="none" opacity=".38"/>'
            '<path d="M0 0H1280V720H0Z" fill="url(#vignette)" stroke="none"/></svg>')


def caption_svg(caption):
    box = min(1090, max(460, len(caption)*18 + 100))
    start = (1280 - box) // 2
    size = min(31, int((box - 84) / (len(caption) * .89)))
    return (
        f'<rect x="{start+9}" y="596" width="{box}" height="51" rx="5" fill="#362a2d" opacity=".85"/>'
        f'<rect x="{start}" y="588" width="{box}" height="51" rx="5" fill="#f6ce58" stroke="#352a30" stroke-width="5"/>'
        f'<path d="M{start+15} 614h19m-9-9 9 9-9 9" fill="none" stroke="#a7693d" stroke-width="3"/>'
        + _text(648, 625, caption, size=size, anchor='middle', color='#392d2c'))
