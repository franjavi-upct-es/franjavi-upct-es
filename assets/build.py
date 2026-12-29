"""Draws the animated profile header and the tool badges.

The header is an error curve. Its band and its letters swell when a model meets
a concept drift, stay wide while labels are missing, and settle as the model
recovers. It is a schematic, not measured data.

    pip install fonttools brotli
    npm install simple-icons
    python assets/build.py Anybody.woff2 node_modules/simple-icons/icons

The font is Anybody (SIL Open Font License), with its wdth and wght axes:
https://github.com/Etcetera-Type-Co/Anybody
The icons are Simple Icons (CC0): https://github.com/simple-icons/simple-icons
"""

import math
import re
import sys
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
BLUE, MAGENTA, PLUM, TEAL = "#1D5377", "#B0246B", "#64397F", "#17695F"
CAPTION_COLORS = {"light": "#4A5560", "dark": "#A3AEB9"}

# (letter, error): 0 is a stable model, 1 is the peak after the drift.
NAME = [
    ("F", 0), ("r", 0), ("a", 0), ("n", 0), (" ", 0),
    ("M", 1), ("e", 1), ("r", 1), ("c", 1),
    ("a", 0.62), ("d", 0.32), ("e", 0.12), ("r", 0),
]  # fmt: skip
DRIFT, LABELS = 5, 9  # letters where the drift hits and where labels arrive

# File suffix: captions under the curve, rotating lines, text for screen readers.
LANGUAGES = {
    "": {
        "captions": ("stable", "drift, and no labels yet", "recovery"),
        "lines": (
            "Finishing Data Science at UPCT",
            "Models that leave the notebook",
            "Open to work, Murcia, Spain",
        ),
        "description": "An animated coloured band shaped like an error curve. It swells, with the letters, when a concept drift hits, stays wide while labels are missing, and settles as the model recovers.",
    },
    ".es": {
        "captions": ("estable", "drift, y aún sin etiquetas", "recuperación"),
        "lines": (
            "Ciencia de Datos en la UPCT",
            "Modelos que salen del notebook",
            "Busco trabajo, Murcia, España",
        ),
        "description": "Una banda de color animada con forma de curva de error. Se ensancha, igual que las letras, cuando llega un concept drift, sigue ancha mientras faltan etiquetas y vuelve a su forma cuando el modelo se recupera.",
    },
}

# Badge file: label, Simple Icons name if there is one, colour of its group.
BADGES = {
    "python": ("Python", "python", BLUE),
    "typescript": ("TypeScript", "typescript", BLUE),
    "dart": ("Dart", "dart", BLUE),
    "latex": ("LaTeX", "latex", BLUE),
    "pytorch": ("PyTorch", "pytorch", MAGENTA),
    "monai": ("MONAI", None, MAGENTA),
    "xgboost": ("XGBoost", None, MAGENTA),
    "shap": ("SHAP", None, MAGENTA),
    "mlflow": ("MLflow", "mlflow", MAGENTA),
    "kafka": ("Kafka", "apachekafka", PLUM),
    "spark": ("Spark", "apachespark", PLUM),
    "fastapi": ("FastAPI", "fastapi", PLUM),
    "postgresql": ("PostgreSQL", "postgresql", PLUM),
    "docker": ("Docker", "docker", PLUM),
    "aws": ("AWS", None, PLUM),
    "react": ("React", "react", TEAL),
    "flutter": ("Flutter", "flutter", TEAL),
}

WIDTH, HEIGHT = 1000, 360
BASELINE, FLOOR, PEAK, INSET = 150, 205, 300, 28


class Type:
    def __init__(self, path):
        self.font = TTFont(path)
        self.upm = self.font["head"].unitsPerEm
        self.cache = {}

    def glyph(self, char, wdth, wght):
        """Glyph set, glyph name and advance at one point of the design space."""
        key = (wdth, wght)
        if key not in self.cache:
            self.cache[key] = (
                self.font.getGlyphSet(location={"wdth": wdth, "wght": wght}),
                self.font.getBestCmap(),
            )
        glyphs, cmap = self.cache[key]
        name = cmap[ord(char)]
        return glyphs, name, glyphs[name].width

    def path_at(self, char, wdth, wght, x, y, scale):
        glyphs, name, _ = self.glyph(char, wdth, wght)
        pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        return pen.getCommands()

    def width(self, text, size, wdth=100, wght=500):
        return sum(self.glyph(c, wdth, wght)[2] for c in text) * size / self.upm

    def letters(self, text, x, y, size, wdth=100, wght=500):
        out = []
        for c in text:
            out.append(self.path_at(c, wdth, wght, x, y, size / self.upm))
            x += self.width(c, size, wdth, wght)
        return out


class ShapePen(BasePen):
    """Writes every curve the same way, so that two widths of a letter can morph."""

    def __init__(self, glyphs, x, y, scale):
        super().__init__(glyphs)
        self.place = lambda p: f"{x + p[0] * scale:.1f} {y - p[1] * scale:.1f}"
        self.out = []

    def _moveTo(self, p):
        self.out.append("M" + self.place(p))

    def _lineTo(self, p):
        self.out.append("L" + self.place(p))

    def _qCurveToOne(self, a, b):
        self.out.append(f"Q{self.place(a)} {self.place(b)}")

    def _curveToOne(self, a, b, c):
        self.out.append(f"C{self.place(a)} {self.place(b)} {self.place(c)}")

    def _closePath(self):
        self.out.append("Z")


# One cycle, in seconds. The data sweeps from left to right, the band holds while
# three lines take turns, and everything settles back before the next sweep.
START, SWEEP, SETTLED, RELAX, CYCLE = 0.5, 2.6, 4.0, 20.0, 21.0
REST = (112.0, 500.0)  # width and weight of a letter the drift has not reached


def spring(t):
    """0 before the drift arrives, then a rise to 1 with a small overshoot."""
    return 0.0 if t <= 0 else 1 - math.exp(-5.5 * t) * math.cos(8 * t)


def settle(position, t):
    """How far a point of the header (0 left, 1 right) has moved at time t."""
    if t >= RELAX:
        k = min(1, (t - RELAX) / (CYCLE - RELAX))
        return 1 - k * k * (3 - 2 * k)
    if t >= SETTLED:
        return 1.0
    return spring(t - START - position * SWEEP)


def name_frame(face, amounts):
    """Letters, at one moment, always filling the same total width."""
    final = [(75 + 75 * e, 330 + 570 * e) for _, e in NAME]
    advance = lambda i, a: face.glyph(NAME[i][0], *a)[2]
    total = sum(advance(i, a) for i, a in enumerate(final))
    scale = (WIDTH - 2 * INSET) / total

    def axes(rest):
        out = []
        for (wdth, wght), s in zip(final, amounts):
            w = rest + (wdth - rest) * s
            g = REST[1] + (wght - REST[1]) * s
            out.append((round(min(150, max(50, w)), 1), round(min(900, max(100, g)))))
        return out

    # Letters still waiting give up, or take, the width that the others need.
    low, high = 50.0, 150.0
    for _ in range(9):
        rest = (low + high) / 2
        wide = sum(advance(i, a) for i, a in enumerate(axes(rest))) > total
        low, high = (low, rest) if wide else (rest, high)
    now = axes(rest)
    advances = [advance(i, a) for i, a in enumerate(now)]
    gap = (total - sum(advances)) / (len(NAME) - 1)

    x, starts, shapes = INSET, [], []
    for (ch, _), a, adv in zip(NAME, now, advances):
        starts.append(x)
        glyphs, name, _ = face.glyph(ch, *a)
        pen = ShapePen(glyphs, x, BASELINE, scale)
        glyphs[name].draw(pen)
        shapes.append("".join(pen.out))
        x += (adv + gap) * scale
    return starts, shapes


def animate(values, times):
    """A looping morph, without the frames that change nothing."""
    keep = [
        i
        for i, v in enumerate(values)
        if i in (0, len(values) - 1) or not values[i - 1] == v == values[i + 1]
    ]
    return (
        f'<animate attributeName="d" dur="{CYCLE}s" repeatCount="indefinite" '
        f'keyTimes="{";".join(f"{times[i] / CYCLE:.4f}" for i in keep)}" '
        f'values="{";".join(values[i] for i in keep)}"/>'
    )


def header(face, theme, language):
    words, caption = LANGUAGES[language], CAPTION_COLORS[theme]
    starts, still = name_frame(face, [1] * len(NAME))
    t0, t1 = starts[DRIFT] - 14, starts[LABELS]

    # The lower edge of the band: flat, a cliff, a plateau, and a way back up.
    edge = [(0, 0), (t0, 0), (t0, 1)]
    edge += [(t0 + (t1 - t0) * i / 30, 1) for i in range(1, 31)]
    for i in range(1, 25):
        k = i / 24
        edge.append((t1 + (WIDTH - t1) * k, 1 - k * k * (3 - 2 * k)))

    def band(t=None):
        points = [
            f"L{x:.1f} {FLOOR + (PEAK - FLOOR) * e * (1 if t is None else settle(x / WIDTH, t)):.1f}"
            for x, e in edge
        ]
        return f"M{WIDTH} 0L0 0{''.join(points)}Z"

    times = [0, START]
    while times[-1] < SETTLED - 0.01:
        times.append(round(times[-1] + 0.1, 2))
    times += [RELAX + (CYCLE - RELAX) * i / 6 for i in range(7)]
    middles = [(a + b) / 2 / WIDTH for a, b in zip(starts, starts[1:] + [WIDTH])]
    frames = [name_frame(face, [settle(m, t) for m in middles])[1] for t in times]
    letters = "".join(
        f'<path d="{still[i]}">{animate([f[i] for f in frames], times)}</path>\n'
        for i in range(len(NAME))
        if still[i]
    )

    # Three lines take turns while the band is down.
    turn = (RELAX - SETTLED) / len(words["lines"])
    lines = ""
    for i, text in enumerate(words["lines"]):
        for j, d in enumerate(face.letters(text, t0 + 16, 252, 33, wght=600)):
            if d:
                delay = SETTLED - 0.6 + i * turn + j * 0.035
                lines += f'<path class="k" style="animation-delay:{delay:.2f}s" d="{d}"/>'
    first = "".join(face.letters(words["lines"][0], t0 + 16, 252, 33, wght=600))

    size = 27
    stable, drift, recovery = words["captions"]
    end = WIDTH - INSET - face.width(recovery, size)
    captions = [
        ("".join(face.letters(stable, INSET, FLOOR + 40, size)), START),
        ("".join(face.letters(drift, t0, PEAK + 40, size)), START + 0.9),
        ("".join(face.letters(recovery, end, PEAK + 40, size)), START + SWEEP),
    ]

    # Flows run along the edge. They turn hollow while they have no label.
    route = "M" + "L".join(
        f"{x:.1f} {FLOOR + (PEAK - FLOOR) * e:.1f}" for x, e in edge
    )
    points = [(x, FLOOR + (PEAK - FLOOR) * e) for x, e in edge]
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    cliff, labels = lengths[0] / sum(lengths), sum(lengths[:32]) / sum(lengths)
    count, lap = 16, 12
    hollow = "#0D1117" if theme == "dark" else "#FFFFFF"
    flows = "".join(
        f'<circle r="6" fill="{caption}" stroke="{caption}" stroke-width="2.5">'
        f'<animateMotion dur="{lap}s" begin="{-i * lap / count:.2f}s" repeatCount="indefinite"><mpath href="#route"/></animateMotion>'
        f'<animate attributeName="fill" dur="{lap}s" begin="{-i * lap / count:.2f}s" repeatCount="indefinite" calcMode="discrete" keyTimes="0;{cliff:.4f};{labels:.4f}" values="{caption};{hollow};{caption}"/>'
        "</circle>"
        for i in range(count)
    )

    pct = lambda t: f"{t / CYCLE:.2%}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="t d">
<title id="t">Fran Mercader</title>
<desc id="d">{words["description"]}</desc>
<style>
.moving{{display:none}}
@media (prefers-reduced-motion:no-preference){{.moving{{display:inline}}.still{{display:none}}}}
.k{{opacity:0;animation:line {CYCLE}s step-end infinite}}
.c{{opacity:0;animation:caption {CYCLE}s infinite}}
.f{{animation:flow {CYCLE}s infinite}}
@keyframes line{{0%{{opacity:1}}{pct(turn - 1.3)}{{opacity:0}}}}
@keyframes caption{{0%{{opacity:0}}{pct(0.4)}{{opacity:1}}{pct(RELAX - START - SWEEP)}{{opacity:1}}{pct(RELAX - START - SWEEP + 0.4)}{{opacity:0}}100%{{opacity:0}}}}
@keyframes flow{{0%,{pct(SETTLED - 0.3)}{{opacity:0}}{pct(SETTLED + 0.3)},{pct(RELAX - 0.4)}{{opacity:1}}{pct(RELAX)},100%{{opacity:0}}}}
</style>
<defs>
<path id="route" d="{route}"/>
<linearGradient id="g" gradientUnits="userSpaceOnUse" x1="0" x2="{WIDTH}" y1="0" y2="0">
<stop offset="{(t0 - 60) / WIDTH:.3f}" stop-color="{BLUE}"/><stop offset="{(t0 + 60) / WIDTH:.3f}" stop-color="{MAGENTA}"/>
<stop offset="{t1 / WIDTH:.3f}" stop-color="{MAGENTA}"/><stop offset="1" stop-color="{BLUE}"/>
</linearGradient>
</defs>
<g class="still">
<path fill="url(#g)" d="{band()}"/>
<path fill="#fff" d="{"".join(still)}{first}"/>
<path fill="{caption}" d="{"".join(d for d, _ in captions)}"/>
</g>
<g class="moving">
<path fill="url(#g)" d="{band()}">{animate([band(t) for t in times], times)}</path>
<g class="f">{flows}</g>
<g fill="#fff">
{letters}{lines}
</g>
{"".join(f'<path class="c" style="animation-delay:{t:.2f}s" fill="{caption}" d="{d}"/>' for d, t in captions)}
</g>
</svg>
"""


def badge(face, icons, label, icon, color):
    size, height, pad = 14, 30, 11
    x, art = pad, ""
    if icon:
        d = re.search(r' d="([^"]+)"', (icons / f"{icon}.svg").read_text())[1]
        art = f'<path fill="#fff" transform="translate({pad} 7) scale(.6667)" d="{d}"/>'
        x += 16 + 7
    text = "".join(face.letters(label, x, 20, size, wght=600))
    width = round(x + face.width(label, size, wght=600) + pad)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" role="img">'
        f"<title>{label}</title>"
        f'<rect width="{width}" height="{height}" rx="4" fill="{color}"/>'
        f'{art}<path fill="#fff" d="{text}"/></svg>\n'
    )


if __name__ == "__main__":
    face, icons = Type(sys.argv[1]), Path(sys.argv[2])
    for theme in CAPTION_COLORS:
        for language in LANGUAGES:
            out = HERE / f"header-{theme}{language}.svg"
            out.write_text(header(face, theme, language), encoding="utf-8")
    (HERE / "tools").mkdir(exist_ok=True)
    for file, spec in BADGES.items():
        (HERE / "tools" / f"{file}.svg").write_text(
            badge(face, icons, *spec), encoding="utf-8"
        )
