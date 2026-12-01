"""Marca do canal Unshaken Tales (estoicismo). Rodar: python3 build.py && NODE_PATH=$(npm root -g) node shot.js"""
import json, math
from pathlib import Path
FONT = str(Path(__file__).resolve().parents[3] / "criador-de-videos/assets/fonts") + "/"
OUT = "#22303C"; SKIN = "#FCFBF7"; TEAL = "#1F4E5F"; TEAL2 = "#2F6F7E"; CREAM = "#F4EBD8"; GOLD = "#E3B23C"; GOLD2 = "#B98A1F"
CLOUD = "#56697A"; BOLT = "#FFD84D"; TOGA = "#FFFFFF"; SASH = "#B5473C"


def rays(cx, cy, col, n=18, op=0.10):
    o = []
    for i in range(n):
        a = 2 * math.pi * i / n; b = a + math.pi / n * 0.55
        o.append(f'<path d="M{cx},{cy} L{cx+3000*math.cos(a)},{cy+3000*math.sin(a)} L{cx+3000*math.cos(b)},{cy+3000*math.sin(b)} Z" fill="{col}" opacity="{op}"/>')
    return "".join(o)


def leaf(x, y, ang, s):
    return (f'<g transform="translate({x},{y}) rotate({ang}) scale({s})"><path d="M0,0 C18,-26 18,-62 0,-86 C-18,-62 -18,-26 0,0 Z" '
            f'fill="{GOLD}" stroke="{OUT}" stroke-width="9" stroke-linejoin="round"/></g>')


def wreath(cx, cy, R, s):
    o = []
    for i in range(5):
        for a, rot in ((200 - i * 20, lambda a: 180 - a - 28), (-20 + i * 20, lambda a: -a + 28)):
            r = math.radians(a)
            o.append(leaf(cx + R * math.cos(r), cy - R * math.sin(r), rot(a), s))
    return "".join(o)


def cloud(cx, cy, s, bolt=True):
    g = f'<g transform="translate({cx},{cy}) scale({s})">'
    if bolt:
        g += f'<path d="M-10,60 L-55,150 L-15,150 L-45,235 L45,120 L5,120 L35,60 Z" fill="{BOLT}" stroke="{OUT}" stroke-width="12" stroke-linejoin="round"/>'
    g += (f'<path d="M-150,70 C-215,70 -220,-15 -150,-20 C-150,-95 -50,-115 -15,-60 C20,-120 130,-100 125,-25 C200,-25 205,70 135,70 Z" '
          f'fill="{CLOUD}" stroke="{OUT}" stroke-width="14" stroke-linejoin="round"/>')
    return g + "</g>"


def mascot(cx, cy, s=1.0):
    """Busto calmo: cabeça em (cx,cy), raio 200*s, olhos fechados, sorriso leve, coroa de louros, toga."""
    R = 200 * s; sw = 16 * s; g = []
    g.append(f'<rect x="{cx-175*s}" y="{cy+170*s}" width="{350*s}" height="{420*s}" rx="{150*s}" fill="{TOGA}" stroke="{OUT}" stroke-width="{sw}"/>')
    g.append(f'<path d="M{cx-150*s},{cy+250*s} C{cx-40*s},{cy+270*s} {cx+90*s},{cy+380*s} {cx+175*s},{cy+560*s} L{cx+60*s},{cy+590*s} C{cx+10*s},{cy+450*s} {cx-90*s},{cy+360*s} {cx-175*s},{cy+340*s} Z" fill="{SASH}" stroke="{OUT}" stroke-width="{sw*0.7}" stroke-linejoin="round"/>')
    g.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="{SKIN}" stroke="{OUT}" stroke-width="{sw}"/>')
    for dx in (-78, 78):   # olhos fechados, serenos
        g.append(f'<path d="M{cx+(dx-38)*s},{cy-8*s} Q{cx+dx*s},{cy+30*s} {cx+(dx+38)*s},{cy-8*s}" fill="none" stroke="{OUT}" stroke-width="{sw}" stroke-linecap="round"/>')
    g.append(f'<path d="M{cx-120*s},{cy-62*s} Q{cx-78*s},{cy-80*s} {cx-36*s},{cy-62*s}" fill="none" stroke="{OUT}" stroke-width="{sw*0.85}" stroke-linecap="round"/>')
    g.append(f'<path d="M{cx+36*s},{cy-62*s} Q{cx+78*s},{cy-80*s} {cx+120*s},{cy-62*s}" fill="none" stroke="{OUT}" stroke-width="{sw*0.85}" stroke-linecap="round"/>')
    g.append(f'<path d="M{cx-62*s},{cy+82*s} Q{cx},{cy+128*s} {cx+62*s},{cy+82*s}" fill="none" stroke="{OUT}" stroke-width="{sw}" stroke-linecap="round"/>')
    g.append(wreath(cx, cy - 20 * s, R * 0.98, 0.95 * s))
    return "\n".join(g)


def page(w, h, body):
    return f'''<html><head><style>
@font-face{{font-family:MB;src:url(file://{FONT}Montserrat-Black.ttf)}}
@font-face{{font-family:MX;src:url(file://{FONT}Montserrat-ExtraBold.ttf)}}
html,body{{margin:0;padding:0;background:transparent}}</style></head><body>
<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{body}</svg></body></html>'''


S = 1000; D = {}
D["perfil-oficial"] = f'''<rect width="{S}" height="{S}" fill="{TEAL}"/>{rays(500,470,"#fff",18,0.09)}
{cloud(170,150,0.62)}{cloud(845,140,0.55)}
{mascot(500,500,1.3)}'''
BW, BH = 2560, 1440
def txt(y, t, fs=128):
    return f'<text x="1590" y="{y}" font-family="MB" font-size="{fs}" text-anchor="middle" fill="#fff" stroke="{OUT}" stroke-width="22" paint-order="stroke">{t}</text>'
D["banner-youtube"] = f'''<rect width="{BW}" height="{BH}" fill="{TEAL}"/>{rays(1280,720,"#fff",28,0.08)}
{cloud(330,380,1.0)}{cloud(2250,360,0.9)}{cloud(620,1090,0.8,False)}{cloud(2060,1100,0.75)}{cloud(1280,170,0.7,False)}
<g transform="translate(900,640) scale(0.44)">{mascot(0,0,1.0)}</g>
{txt(690,"UNSHAKEN")}{txt(822,"TALES")}
<rect x="1150" y="848" width="880" height="64" rx="32" fill="{GOLD}" stroke="{OUT}" stroke-width="8"/>
<text x="1590" y="892" font-family="MX" font-size="34" text-anchor="middle" fill="{OUT}">EVERYDAY PROBLEMS. STOIC ANSWERS.</text>'''
jobs = []
for name, body in D.items():
    w, h = (BW, BH) if name.startswith("banner") else (S, S)
    open(f"{name}.html", "w").write(page(w, h, body)); jobs.append([name, w, h])
json.dump(jobs, open("jobs.json", "w"))
print("html ok")
