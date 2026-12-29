"""Draws the profile header: a name set as an error curve.

Each letter's width and weight follow the error of a model that meets a concept
drift, waits for labels, and recovers. It is a schematic, not measured data.

    pip install fonttools brotli
    python assets/build_header.py Anybody.woff2

The font is Anybody (SIL Open Font License), with its wdth and wght axes:
https://github.com/Etcetera-Type-Co/Anybody
"""

import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

# (letter, error): 0 is a stable model, 1 is the peak after the drift.
NAME = [
    ("F", 0), ("r", 0), ("a", 0), ("n", 0), (" ", 0),
    ("M", 1), ("e", 1), ("r", 1), ("c", 1),
    ("a", 0.62), ("d", 0.32), ("e", 0.12), ("r", 0),
]  # fmt: skip
DRIFT, LABELS = 5, 9  # letters where the drift hits and where labels arrive

THEMES = {
    "light": {"steady": "#17405C", "drift": "#B0246B", "text": "#4A5560"},
    "dark": {"steady": "#A9CDE6", "drift": "#FF7DB4", "text": "#A3AEB9"},
}
# File suffix: the three captions, then the description for screen readers.
LANGUAGES = {
    "": (
        "stable", "drift, and no labels yet", "recovery",
        "The letters swell when a concept drift hits, stay wide while labels are missing, and settle as the model recovers. An error curve below follows the same shape.",
    ),
    ".es": (
        "estable", "drift, y aún sin etiquetas", "recuperación",
        "Las letras se ensanchan cuando llega un concept drift, siguen anchas mientras faltan etiquetas y vuelven a su forma cuando el modelo se recupera. Debajo, una curva de error sigue la misma forma.",
    ),
}  # fmt: skip
WIDTH, HEIGHT, MARGIN = 1000, 300, 4
BASELINE, FLOOR, PEAK, CAPTION = 128, 232, 172, 280


def mix(a, b, t):
    pairs = zip(bytes.fromhex(a[1:]), bytes.fromhex(b[1:]))
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in pairs)


class Type:
    def __init__(self, path):
        self.path = path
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

    def line(self, text, x, y, scale, wdth=100, wght=500, anchor="start"):
        width = sum(self.glyph(c, wdth, wght)[2] for c in text) * scale
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        out = []
        for c in text:
            out.append(self.path_at(c, wdth, wght, x, y, scale))
            x += self.glyph(c, wdth, wght)[2] * scale
        return "".join(out)


def build(face, theme, language):
    stable, drift, recovery, description = LANGUAGES[language]
    c = THEMES[theme]
    axes = [(75 + 75 * e, 330 + 570 * e) for _, e in NAME]
    advances = [face.glyph(ch, *a)[2] for (ch, _), a in zip(NAME, axes)]
    scale = (WIDTH - 2 * MARGIN) / sum(advances)

    x, starts, letters = MARGIN, [], []
    for (ch, err), a, adv in zip(NAME, axes, advances):
        starts.append(x)
        d = face.path_at(ch, *a, x, BASELINE, scale)
        if d:
            letters.append(f'<path fill="{mix(c["steady"], c["drift"], err)}" d="{d}"/>')
        x += adv * scale

    t0, t1, end = starts[DRIFT], starts[LABELS], WIDTH - MARGIN
    drop = (end - t1) / 3
    curve = (
        f"M{MARGIN} {FLOOR}H{t0:.1f}V{PEAK}H{t1:.1f}"
        f"C{t1 + drop:.1f} {PEAK} {t1 + drop:.1f} {FLOOR} {end} {FLOOR}"
    )
    s = 27 / 1000 * (1000 / TTFont(face.path)["head"].unitsPerEm)
    captions = "".join([
        face.line(stable, MARGIN, CAPTION, s),
        face.line(drift, t0, CAPTION, s),
        face.line(recovery, end, CAPTION, s, anchor="end"),
    ])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="t d">
<title id="t">Fran Mercader</title>
<desc id="d">{description}</desc>
{chr(10).join(letters)}
<path fill="none" stroke="{c["text"]}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" d="{curve}"/>
<path fill="{c["text"]}" d="{captions}"/>
</svg>
"""


if __name__ == "__main__":
    face = Type(sys.argv[1])
    for theme in THEMES:
        for language in LANGUAGES:
            out = Path(__file__).parent / f"header-{theme}{language}.svg"
            out.write_text(build(face, theme, language), encoding="utf-8")
            print(out, f"{out.stat().st_size / 1024:.0f} KB")
