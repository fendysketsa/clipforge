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
 <path d="M2 300Q-44 306-72 352L-86 406" fill="none" stroke="#302935" stroke-width="58"/>
 <path d="M2 300Q-44 306-72 352L-86 406" fill="none" stroke="currentColor" stroke-width="48"/>
 <path d="M138 300Q184 306 208 352L218 406" fill="none" stroke="#302935" stroke-width="58"/>
 <path d="M138 300Q184 306 208 352L218 406" fill="none" stroke="currentColor" stroke-width="48"/>
 <path d="M-98 352Q-78 364-60 358M224 352Q204 364 186 358" fill="none" stroke="#302935" stroke-width="4" opacity=".45"/>
 <path d="M-86 404Q-93 460-76 530" fill="none" stroke="#302935" stroke-width="44"/>
 <path d="M-86 404Q-93 460-76 530" fill="none" stroke="#d88957" stroke-width="34"/>
 <path d="M214 404Q221 460 202 530" fill="none" stroke="#302935" stroke-width="44"/>
 <path d="M214 404Q221 460 202 530" fill="none" stroke="#d88957" stroke-width="34"/>
 <ellipse cx="-77" cy="534" rx="20" ry="17" fill="#d88957" stroke-width="4"/>
 <ellipse cx="203" cy="534" rx="20" ry="17" fill="#d88957" stroke-width="4"/>
 <path d="M-86 528Q-82 544-74 544M-70 528Q-66 544-58 542M194 528Q198 544 206 544M210 528Q214 544 222 542" fill="none" stroke="#a8683f" stroke-width="3"/>
</g>
<g id="dimas">
 <use xlink:href="#sleeve" color="#e8db9e"/>
 <path d="M-20 272Q8 246 66 244Q126 244 158 272Q166 332 170 422L178 552H-42L-32 422Q-30 334-20 272Z" fill="#f3e1ad"/>
 <path d="M-20 272Q-30 334-32 422L-42 552H-14L-6 430Q-6 336 4 286Z" fill="#e2cc93" stroke="none"/>
 <path d="M54 252V320" fill="none" stroke="#d6b57e" stroke-width="4"/>
 <path d="M46 264Q48 304 54 328M62 264Q60 304 54 328" fill="none" stroke="#d6b57e" stroke-width="3"/>
 <path d="M-16 318H24V352Q4 361-16 352Z" fill="#e8db9e" stroke-width="3.5"/>
 <path d="M-6 302L14 300 16 332-4 334Z" fill="#ba5c44" stroke-width="3"/>
 <path d="M-2 308L10 307M-1 318L11 317M0 328L12 327" fill="none" stroke="#edd19a" stroke-width="3"/>
 <path d="M8 252Q14 286 28 318H42Q28 282 24 246Z" fill="#698f70" stroke-width="4"/>
 <path d="M124 246Q120 282 108 318H94Q108 284 110 250Z" fill="#698f70" stroke-width="4"/>
 <path d="M28 316H112Q126 380 128 452L136 552H4L14 452Q16 380 28 316Z" fill="#698f70"/>
 <path d="M28 316Q16 380 14 452L4 552H24L32 456Q34 386 44 320Z" fill="#587d63" stroke="none"/>
 <path d="M28 316H112" fill="none" stroke="#3c6054" stroke-width="4"/>
 <path d="M34 404H110V470Q72 486 34 470Z" fill="#86a281" stroke-width="3.5"/>
 <path d="M42 412H102" fill="none" stroke="#6a9070" stroke-width="3"/>
 <path d="M22 330Q20 400 16 520M124 330Q128 400 132 520" fill="none" stroke="#3c6054" stroke-width="3" opacity=".5"/>
 <path d="M42 208L42 260Q66 278 94 260L94 204Z" fill="#d98b61" stroke-width="4"/>
 <path d="M42 244Q66 262 94 244V260Q66 278 42 260Z" fill="#c27753" stroke="none"/>
 <path d="M38 246L68 286 62 304 30 262Z" fill="#fbeec6" stroke-width="3.6"/>
 <path d="M96 246L68 286 74 304 104 262Z" fill="#fbeec6" stroke-width="3.6"/>
 <path d="M48 286L68 298 88 286" fill="none" stroke="#c9a56f" stroke-width="3"/>
 <ellipse cx="-16" cy="150" rx="11" ry="17" fill="#ecac77" stroke-width="4"/>
 <path d="M-20 144Q-13 150-17 159" fill="none" stroke="#c77556" stroke-width="3"/>
 <path d="M-14 132Q-16 92 16 64Q46 38 84 42Q128 46 152 86Q164 108 158 142Q154 176 134 204Q112 230 74 234Q36 232 10 204Q-14 176-14 132Z" fill="#ecac77"/>
 <path d="M-14 156Q0 210 56 232Q100 236 132 204Q124 236 74 236Q20 234-8 198Z" fill="#d98964" stroke="none"/>
 <ellipse cx="22" cy="184" rx="15" ry="8" fill="#e08a70" fill-opacity=".55" stroke="none"/>
 <ellipse cx="124" cy="180" rx="13" ry="8" fill="#e08a70" fill-opacity=".5" stroke="none"/>
 <path d="M-22 148Q-34 100-20 66Q-8 30 28 22Q44 2 80 8Q120 10 146 36Q172 60 168 108L156 136Q146 112 128 100Q112 118 84 120Q52 122 32 134Q16 120 4 124Q-2 138-6 158Z" fill="#252c31"/>
 <path d="M18 86Q40 58 88 60Q124 62 146 92Q130 76 100 78Q62 74 40 94Q28 100 18 86Z" fill="#2f383e" stroke="none"/>
 <path d="M0 66Q24 34 62 28M76 24Q106 24 128 40M134 56Q150 74 152 96" fill="none" stroke="#566061" stroke-width="5"/>
 <path d="M20 121Q36 111 52 117M84 115Q100 107 118 115" fill="none" stroke="#252c31" stroke-width="6"/>
 <ellipse cx="36" cy="146" rx="16" ry="12" fill="#fff3dc" stroke-width="3.2"/>
 <ellipse cx="100" cy="146" rx="16" ry="12" fill="#fff3dc" stroke-width="3.2"/>
 <path d="M20 142Q30 130 52 138M84 138Q104 128 116 140" fill="none" stroke="#302935" stroke-width="4"/>
 <circle cx="38" cy="147" r="6.8" fill="#6b4426"/>
 <circle cx="100" cy="147" r="6.8" fill="#6b4426"/>
 <circle cx="38" cy="147" r="3.4" fill="#261b1b" stroke="none"/>
 <circle cx="100" cy="147" r="3.4" fill="#261b1b" stroke="none"/>
 <circle cx="40.5" cy="144.5" r="2" fill="#fff8ea" stroke="none"/>
 <circle cx="102.5" cy="144.5" r="2" fill="#fff8ea" stroke="none"/>
 <path d="M68 154Q62 170 66 176Q71 181 78 176" fill="none" stroke="#c77556" stroke-width="3.6"/>
 <path d="M44 194Q66 210 92 193" fill="none" stroke="#7a3f3c" stroke-width="4"/>
 <path d="M48 196Q66 206 86 196Q66 200 48 196Z" fill="#b85f52" stroke="none"/>
</g>
<g id="rini">
 <use xlink:href="#sleeve" color="#b87258"/>
 <path d="M-24 274Q6 246 68 244Q130 244 162 276Q170 336 174 424L182 552H-46L-34 424Q-32 336-24 274Z" fill="#a96152"/>
 <path d="M-24 274Q-32 336-34 424L-46 552H-18L-10 434Q-10 340 0 286Z" fill="#8f4f44" stroke="none"/>
 <path d="M-24 274Q56 252 160 280" fill="none" stroke="#7f4a40" stroke-width="4"/>
 <path d="M24 300Q12 372 10 448L0 552H22L30 452Q32 376 42 304Z" fill="#82573f" stroke="none"/>
 <path d="M22 300H116Q130 372 132 448L140 552H0L10 448Q12 372 22 300Z" fill="#99674d"/>
 <path d="M30 392H108V462Q70 480 30 462Z" fill="#b78759" stroke-width="3.5"/>
 <path d="M38 402H100" fill="none" stroke="#99674d" stroke-width="3"/>
 <path d="M-30 344Q56 286 158 340M-28 380Q48 324 148 376M-30 510Q46 478 152 512" fill="none" stroke="#c79566" stroke-width="4" opacity=".7"/>
 <path d="M16 286Q20 320 32 344H44Q32 314 28 282Z" fill="#99674d" stroke-width="4"/>
 <path d="M120 282Q116 316 104 344H92Q104 318 108 286Z" fill="#99674d" stroke-width="4"/>
 <path d="M-52 146Q-58 78-24 40Q12 2 74 2Q138 0 172 48Q198 88 186 148Q184 222 158 266Q128 300 74 304Q18 302-16 274Q-46 242-52 190Z" fill="#e1a744"/>
 <path d="M-52 146Q-46 242-16 274Q-22 244-22 198Q-20 136-4 90Q-34 104-52 146Z" fill="#c98a3d" stroke="none"/>
 <path d="M172 48Q198 88 186 148Q184 222 158 266Q178 214 176 150Q174 92 150 56Z" fill="#c98a3d" stroke="none"/>
 <path d="M-36 104Q-20 60 20 28M-44 162Q-42 214-20 250M176 96Q184 160 164 218M84 6Q130 8 158 40" fill="none" stroke="#f5c661" stroke-width="5" opacity=".8"/>
 <path d="M-12 150Q-10 96 34 76Q80 58 124 82Q150 100 148 152Q146 198 122 224Q96 248 64 250Q28 248 6 222Q-14 198-12 150Z" fill="#bc7a3c" stroke="none"/>
 <path d="M-10 150Q-8 98 35 79Q80 62 122 85Q146 102 145 152Q143 196 120 221Q95 244 64 246Q30 244 9 220Q-12 196-10 150Z" fill="#eeaa76" stroke="none"/>
 <path d="M-10 168Q6 224 56 246Q96 248 126 216Q124 248 64 250Q16 246-8 206Z" fill="#d68d60" stroke="none"/>
 <ellipse cx="24" cy="184" rx="14" ry="8" fill="#e08a70" fill-opacity=".5" stroke="none"/>
 <ellipse cx="122" cy="180" rx="13" ry="8" fill="#e08a70" fill-opacity=".5" stroke="none"/>
 <rect x="14" y="132" width="46" height="38" rx="12" fill="#fff6dc" fill-opacity=".32" stroke="#454449" stroke-width="4.5"/>
 <rect x="80" y="132" width="46" height="38" rx="12" fill="#fff6dc" fill-opacity=".32" stroke="#454449" stroke-width="4.5"/>
 <path d="M60 147Q67 141 80 145M14 148L-10 142M126 148L150 140" fill="none" stroke="#454449" stroke-width="4"/>
 <path d="M22 140L34 138M88 140L100 138" fill="none" stroke="#ffffff" stroke-width="3" opacity=".65"/>
 <path d="M22 124Q36 116 52 122M86 122Q102 114 118 122" fill="none" stroke="#9a6b3a" stroke-width="5"/>
 <ellipse cx="37" cy="151" rx="11" ry="9" fill="#fff3dc" stroke="none"/>
 <ellipse cx="103" cy="151" rx="11" ry="9" fill="#fff3dc" stroke="none"/>
 <path d="M26 147Q37 137 48 146M92 147Q103 137 114 146" fill="none" stroke="#3a2f2c" stroke-width="4"/>
 <circle cx="37" cy="152" r="5.2" fill="#5a3a28" stroke="none"/>
 <circle cx="103" cy="152" r="5.2" fill="#5a3a28" stroke="none"/>
 <circle cx="37" cy="152" r="2.6" fill="#241a1a" stroke="none"/>
 <circle cx="103" cy="152" r="2.6" fill="#241a1a" stroke="none"/>
 <circle cx="39" cy="150" r="1.6" fill="#fff8ea" stroke="none"/>
 <circle cx="105" cy="150" r="1.6" fill="#fff8ea" stroke="none"/>
 <path d="M68 162Q64 172 68 176Q72 179 77 175" fill="none" stroke="#c7775c" stroke-width="3.4"/>
 <path d="M48 202Q66 214 88 200" fill="none" stroke="#8f4a44" stroke-width="4"/>
 <path d="M52 203Q66 211 82 202Q66 206 52 203Z" fill="#c76d5e" stroke="none"/>
</g>
<g id="arif">
 <use xlink:href="#sleeve" color="#527487"/>
 <path d="M-22 270Q8 244 66 242Q126 242 160 272Q168 332 172 420L182 552H-46L-34 420Q-32 332-22 270Z" fill="#486477"/>
 <path d="M-22 270Q-32 332-34 420L-46 552H-18L-10 430Q-10 336 0 282Z" fill="#3c5668" stroke="none"/>
 <path d="M-18 344Q66 330 166 352L170 396Q54 368-24 390Z" fill="#d5bb72"/>
 <path d="M-18 344Q66 330 166 352L164 362Q60 342-18 356Z" fill="#c2a862" stroke="none"/>
 <path d="M54 360V552M10 420H46V474H10Z" fill="none" stroke="#31495a" stroke-width="4"/>
 <path d="M56 392H74M56 440H74M56 488H74" fill="none" stroke="#31495a" stroke-width="3"/>
 <path d="M132 420Q136 474 134 520M-24 420Q-26 480-24 520" fill="none" stroke="#31495a" stroke-width="3" opacity=".5"/>
 <path d="M42 200L42 258Q66 274 96 258L96 196Z" fill="#b77a5b" stroke-width="4"/>
 <path d="M42 242Q66 258 96 242V258Q66 274 42 258Z" fill="#9c654b" stroke="none"/>
 <path d="M36 240L62 286 94 280 102 236 86 234 74 268 48 246Z" fill="#3d5666" stroke-width="3.6"/>
 <ellipse cx="-12" cy="152" rx="10" ry="16" fill="#d19a6b" stroke-width="4"/>
 <ellipse cx="154" cy="152" rx="10" ry="16" fill="#d19a6b" stroke-width="4"/>
 <path d="M-10 122Q-8 72 34 52Q78 32 122 54Q152 72 152 126Q150 176 130 206Q108 234 70 236Q32 234 10 208Q-8 186-10 150Z" fill="#d19a6b"/>
 <path d="M-10 160Q4 218 58 236Q102 238 130 206Q124 236 70 238Q20 234-6 198Z" fill="#b77a5b" stroke="none"/>
 <path d="M-10 118L-10 150Q-4 140 2 132L4 108Z" fill="#463633" stroke="none"/>
 <path d="M150 114L152 150Q146 138 140 130L138 108Z" fill="#463633" stroke="none"/>
 <path d="M-18 108Q-26 52 8 26Q46-2 96 4Q144 8 162 48Q172 72 164 106L150 118Q142 82 112 74Q74 66 42 82Q20 92 10 122Z" fill="#4c635c"/>
 <path d="M60 7Q64 46 58 76M116 9Q126 46 132 74" fill="none" stroke="#94a37d" stroke-width="5"/>
 <path d="M-20 104Q22 88 76 92Q128 96 162 110L158 124Q112 112 74 108Q26 106-16 122Z" fill="#3d514c"/>
 <path d="M-8 108Q30 96 76 100L74 106Q30 102-6 114Z" fill="#94a37d" stroke="none" opacity=".6"/>
 <path d="M18 121Q34 111 52 117M84 113Q102 105 122 115" fill="none" stroke="#463633" stroke-width="6"/>
 <ellipse cx="36" cy="146" rx="13" ry="9.5" fill="#fff3dc" stroke-width="3.2"/>
 <ellipse cx="102" cy="146" rx="13" ry="9.5" fill="#fff3dc" stroke-width="3.2"/>
 <path d="M23 142Q35 133 49 140M89 140Q103 131 116 141" fill="none" stroke="#302935" stroke-width="4"/>
 <circle cx="38" cy="147" r="5.2" fill="#3a2a24" stroke="none"/>
 <circle cx="102" cy="147" r="5.2" fill="#3a2a24" stroke="none"/>
 <circle cx="38" cy="147" r="2.6" fill="#1d1512" stroke="none"/>
 <circle cx="102" cy="147" r="2.6" fill="#1d1512" stroke="none"/>
 <circle cx="40" cy="145" r="1.7" fill="#fff8ea" stroke="none"/>
 <circle cx="104" cy="145" r="1.7" fill="#fff8ea" stroke="none"/>
 <path d="M68 152Q62 170 66 176Q72 181 80 176" fill="none" stroke="#a9684c" stroke-width="3.8"/>
 <path d="M38 194Q56 178 86 184Q100 188 106 198Q88 192 68 194Q54 194 42 202Z" fill="#463633" stroke-width="2.5"/>
 <path d="M46 208Q68 218 92 206" fill="none" stroke="#7a3f3c" stroke-width="4"/>
 <path d="M58 220Q68 226 78 220" fill="none" stroke="#463633" stroke-width="5" opacity=".55"/>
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
