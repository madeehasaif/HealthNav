"""Generates the hospital illustrations in static/img (SVG, no external files needed).
Run again only if you want to regenerate them: python scripts/make_images.py"""
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "img"


def windows(x, y, w, h, cols, rows, gap, fill, lit="#dff0ff"):
    cw, rh = (w - gap * (cols + 1)) / cols, (h - gap * (rows + 1)) / rows
    out = []
    for r in range(rows):
        for c in range(cols):
            f = lit if (r * 7 + c * 3) % 5 == 0 else fill
            out.append(f'<rect x="{x + gap + c * (cw + gap):.1f}" y="{y + gap + r * (rh + gap):.1f}" width="{cw:.1f}" height="{rh:.1f}" rx="2" fill="{f}"/>')
    return "".join(out)


def tree(x, y, s, shade):
    return (f'<rect x="{x - 3 * s}" y="{y - 22 * s}" width="{6 * s}" height="{24 * s}" fill="#6b4f3a"/>'
            f'<circle cx="{x}" cy="{y - 44 * s}" r="{24 * s}" fill="{shade}"/><circle cx="{x - 14 * s}" cy="{y - 32 * s}" r="{16 * s}" fill="{shade}" opacity=".9"/>'
            f'<circle cx="{x + 15 * s}" cy="{y - 33 * s}" r="{17 * s}" fill="{shade}" opacity=".85"/>')


def scene(w, h, sky, wall, glass, accent, variant, big=False):
    g = h * 0.82
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="Illustration of a hospital building">',
         f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{sky[0]}"/><stop offset="1" stop-color="{sky[1]}"/></linearGradient>'
         f'<linearGradient id="gl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{glass[0]}"/><stop offset="1" stop-color="{glass[1]}"/></linearGradient></defs>',
         f'<rect width="{w}" height="{h}" fill="url(#sky)"/>']
    for cx, cy, r in ((w * .15, h * .16, 26), (w * .8, h * .1, 20), (w * .55, h * .22, 16)):
        s.append(f'<g fill="#fff" opacity=".75"><ellipse cx="{cx}" cy="{cy}" rx="{r * 2.2}" ry="{r}"/><ellipse cx="{cx + r}" cy="{cy - r * .5}" rx="{r * 1.4}" ry="{r * .9}"/></g>')
    # buildings
    if variant == 0:    # tall tower + wing
        s.append(f'<rect x="{w * .52}" y="{h * .22}" width="{w * .34}" height="{g - h * .22}" fill="{wall}"/>')
        s.append(windows(w * .52, h * .30, w * .34, g - h * .30 - 10, 5, 6, 5, "url(#gl)"))
        s.append(f'<rect x="{w * .12}" y="{h * .44}" width="{w * .42}" height="{g - h * .44}" fill="{wall}" stroke="#e4ecf8"/>')
        s.append(windows(w * .12, h * .50, w * .42, g - h * .50 - 8, 6, 4, 5, "url(#gl)"))
        sign_x, sign_y = w * .56, h * .25
    elif variant == 1:  # wide low building with central block
        s.append(f'<rect x="{w * .08}" y="{h * .40}" width="{w * .84}" height="{g - h * .40}" fill="{wall}"/>')
        s.append(f'<rect x="{w * .36}" y="{h * .22}" width="{w * .28}" height="{g - h * .22}" fill="{wall}" stroke="#e4ecf8"/>')
        s.append(windows(w * .08, h * .46, w * .28, g - h * .46 - 8, 3, 4, 5, "url(#gl)"))
        s.append(windows(w * .64, h * .46, w * .28, g - h * .46 - 8, 3, 4, 5, "url(#gl)"))
        s.append(windows(w * .36, h * .36, w * .28, g - h * .36 - 8, 3, 5, 5, "url(#gl)"))
        sign_x, sign_y = w * .38, h * .25
    else:               # L-shape with glass front
        s.append(f'<rect x="{w * .14}" y="{h * .30}" width="{w * .50}" height="{g - h * .30}" fill="url(#gl)"/>')
        for i in range(1, 6):
            s.append(f'<rect x="{w * .14 + i * w * .5 / 6}" y="{h * .30}" width="3" height="{g - h * .30}" fill="#fff" opacity=".7"/>')
        s.append(f'<rect x="{w * .62}" y="{h * .42}" width="{w * .26}" height="{g - h * .42}" fill="{wall}"/>')
        s.append(windows(w * .62, h * .48, w * .26, g - h * .48 - 8, 3, 4, 5, "url(#gl)"))
        sign_x, sign_y = w * .16, h * .33
    # sign with cross
    sw = w * .27
    s.append(f'<rect x="{sign_x}" y="{sign_y}" width="{sw}" height="{h * .085}" rx="4" fill="{accent}"/>')
    s.append(f'<rect x="{sign_x + 8}" y="{sign_y + h * .02}" width="{h * .045}" height="{h * .045}" rx="3" fill="#fff"/>'
             f'<path d="M{sign_x + 8 + h * .0225 - 2} {sign_y + h * .026}h4v{h * .012}h{h * .012}v4h-{h * .012}v{h * .012}h-4v-{h * .012}h-{h * .012}v-4h{h * .012}z" fill="{accent}"/>')
    s.append(f'<text x="{sign_x + h * .075}" y="{sign_y + h * .058}" font-family="Segoe UI,Arial,sans-serif" font-weight="800" font-size="{h * .042:.1f}" fill="#fff" letter-spacing="1">HOSPITAL</text>')
    # entrance canopy
    ex = w * .30 if variant != 2 else w * .30
    s.append(f'<rect x="{ex}" y="{g - h * .13}" width="{w * .2}" height="8" fill="{accent}"/><rect x="{ex + 6}" y="{g - h * .13 + 8}" width="{w * .2 - 12}" height="{h * .13 - 8}" fill="#cfe6ff" opacity=".9"/>')
    # ground, road, trees
    s.append(f'<rect y="{g}" width="{w}" height="{h - g}" fill="#cfe8c6"/><rect y="{g + (h - g) * .55}" width="{w}" height="{(h - g) * .45}" fill="#9fb2c9"/>')
    rnd = random.Random(variant * 11 + w)
    for i in range(5 if big else 4):
        s.append(tree(w * (0.04 + .22 * i) + rnd.randint(-8, 8), g + 6, 1.1 if big else .8, rnd.choice(["#2f7d4f", "#3b8f5c", "#277046"])))
    s.append("</svg>")
    return "".join(s)


def write(name, svg):
    (OUT / name).write_text(svg, encoding="utf-8")


OUT.mkdir(parents=True, exist_ok=True)
write("hospital-hero.svg", scene(760, 560, ("#9cc9ff", "#e9f3ff"), "#f6f9ff", ("#4d93e6", "#1e4fa8"), "#1d5fd0", 0, big=True))
write("hospital-a.svg", scene(520, 300, ("#a8d1ff", "#eaf4ff"), "#f7faff", ("#5aa0ee", "#2a62bd"), "#1d5fd0", 1))
write("hospital-b.svg", scene(520, 300, ("#b5dcff", "#f0f7ff"), "#f3f7fd", ("#69afee", "#2d6fc9"), "#176bb8", 0))
write("hospital-c.svg", scene(520, 300, ("#9fc8f5", "#e6f0fc"), "#f8fbff", ("#4f98e0", "#1f58b4"), "#2358c4", 2))
print("images written to", OUT)
