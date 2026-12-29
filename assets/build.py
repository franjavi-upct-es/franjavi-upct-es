"""Draws the profile header and the tool badges.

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

import re
import sys
from pathlib import Path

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
        "description": "A coloured band shaped like an error curve. It swells, with the letters, when a concept drift hits, stays wide while labels are missing, and settles as the model recovers.",
    },
    ".es": {
        "captions": ("estable", "drift, y aún sin etiquetas", "recuperación"),
        "lines": (
            "Ciencia de Datos en la UPCT",
            "Modelos que salen del notebook",
            "Busco trabajo, Murcia, España",
        ),
        "description": "Una banda de color con forma de curva de error. Se ensancha, igual que las letras, cuando llega un concept drift, sigue ancha mientras faltan etiquetas y vuelve a su forma cuando el modelo se recupera.",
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
        self.path = path
        self.upm = TTFont(path)["head"].unitsPerEm
        self.cache = {}

    def glyph(self, char, wdth, wght):
        """Glyph set, glyph name and advance at one point of the design space."""
        key = (wdth, wght)
        if key not in self.cache:
            font = TTFont(self.path)
            self.cache[key] = (
                font.getGlyphSet(location={"wdth": wdth, "wght": wght}),
                font.getBestCmap(),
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


def header(face, theme, language):
    words = LANGUAGES[language]
    axes = [(75 + 75 * e, 330 + 570 * e) for _, e in NAME]
    advances = [face.glyph(ch, *a)[2] for (ch, _), a in zip(NAME, axes)]
    scale = (WIDTH - 2 * INSET) / sum(advances)

    x, starts, name = INSET, [], ""
    for (ch, _), a, adv in zip(NAME, axes, advances):
        starts.append(x)
        name += face.path_at(ch, *a, x, BASELINE, scale)
        x += adv * scale
    t0, t1 = starts[DRIFT] - 14, starts[LABELS]
    drop = (WIDTH - t1) / 3

    def band(peak):
        return (
            f"M0 0H{WIDTH}V{FLOOR}"
            f"C{t1 + drop:.1f} {FLOOR} {t1 + drop:.1f} {peak} {t1:.1f} {peak}"
            f"H{t0:.1f}V{FLOOR}H0Z"
        )

    # Lines take turns. Without motion only the first one shows.
    turn, step = 5, 0.04
    cycle = turn * len(words["lines"])
    lines = ""
    for i, text in enumerate(words["lines"]):
        lines += f'<g class="l{i}">'
        for j, d in enumerate(face.letters(text, t0 + 16, 252, 33, wght=600)):
            if d:
                delay = i * turn + j * step
                lines += f'<path style="animation-delay:{delay:.2f}s" d="{d}"/>'
        lines += "</g>\n"

    stable, drift, recovery = words["captions"]
    size = 27
    captions = "".join(
        face.letters(stable, INSET, FLOOR + 40, size)
        + face.letters(drift, t0, PEAK + 40, size)
        + face.letters(
            recovery, WIDTH - INSET - face.width(recovery, size), PEAK + 40, size
        )
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="t d">
<title id="t">Fran Mercader</title>
<desc id="d">{words["description"]}</desc>
<style>
.l1,.l2{{visibility:hidden}}
@media (prefers-reduced-motion:no-preference){{
.l1,.l2{{visibility:visible}}
.l0 path,.l1 path,.l2 path{{opacity:0;animation:turn {cycle}s step-end infinite}}
.band{{animation:drift 1.4s cubic-bezier(.2,.8,.2,1)}}
}}
@keyframes turn{{0%{{opacity:1}}{(turn - 1.2) / cycle:.2%}{{opacity:0}}}}
@keyframes drift{{from{{d:path("{band(FLOOR)}")}}to{{d:path("{band(PEAK)}")}}}}
</style>
<linearGradient id="g" gradientUnits="userSpaceOnUse" x1="0" x2="{WIDTH}" y1="0" y2="0">
<stop offset="{(t0 - 60) / WIDTH:.3f}" stop-color="{BLUE}"/><stop offset="{(t0 + 60) / WIDTH:.3f}" stop-color="{MAGENTA}"/>
<stop offset="{t1 / WIDTH:.3f}" stop-color="{MAGENTA}"/><stop offset="1" stop-color="{BLUE}"/>
</linearGradient>
<path class="band" fill="url(#g)" d="{band(PEAK)}"/>
<path fill="#fff" d="{name}"/>
<g fill="#fff">
{lines}</g>
<path fill="{CAPTION_COLORS[theme]}" d="{captions}"/>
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
