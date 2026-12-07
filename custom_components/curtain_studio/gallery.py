"""Built-in 20x20 pictures and small animations.

Simple geometric shapes are drawn from maths so they stay crisp; detailed sprites
are pixel art (one character per LED, see INK). All artwork is original.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import cache
from typing import Any

from .const import HEIGHT, OFF, PIXELS, WHITE, WIDTH

Frame = list[int]

R, O, A, Y, L, G, T, C, S, B, I, P, M, K = 0, 15, 20, 30, 45, 60, 75, 90, 100, 120, 135, 140, 150, 165
INK = {
    ".": None, "x": OFF, "W": WHITE, "R": R, "O": O, "A": A, "Y": Y, "L": L, "G": G,
    "T": T, "C": C, "S": S, "B": B, "I": I, "P": P, "M": M, "K": K,
}

CATEGORIES = {
    "christmas": "Christmas",
    "weather": "Weather",
    "love": "Love",
    "faces": "Faces",
    "animals": "Animals",
    "symbols": "Symbols",
    "food": "Food & party",
}


class Canvas:
    def __init__(self, bg: int = OFF) -> None:
        self.px: Frame = [bg] * PIXELS

    def copy(self) -> Canvas:
        c = Canvas()
        c.px = list(self.px)
        return c

    def set(self, x: float, y: float, c: int) -> None:
        xi, yi = int(math.floor(x)), int(math.floor(y))
        if 0 <= xi < WIDTH and 0 <= yi < HEIGHT:
            self.px[yi * WIDTH + xi] = c

    def each(self, test: Callable[[float, float], bool], c: int) -> Canvas:
        """Colour every LED whose centre passes test(x, y)."""
        for yi in range(HEIGHT):
            for xi in range(WIDTH):
                if test(xi + 0.5, yi + 0.5):
                    self.px[yi * WIDTH + xi] = c
        return self

    def disc(self, cx: float, cy: float, r: float, c: int) -> Canvas:
        return self.each(lambda x, y: math.hypot(x - cx, y - cy) <= r, c)

    def ring(self, cx: float, cy: float, r1: float, r2: float, c: int, arc: tuple[float, float] | None = None) -> Canvas:
        def test(x: float, y: float) -> bool:
            d = math.hypot(x - cx, y - cy)
            if not r1 <= d <= r2:
                return False
            if arc is None:
                return True
            a = math.degrees(math.atan2(y - cy, x - cx)) % 360
            lo, hi = arc
            return lo <= a <= hi if lo <= hi else (a >= lo or a <= hi)

        return self.each(test, c)

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, c: int) -> Canvas:
        return self.each(lambda x, y: ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1, c)

    def rect(self, x0: float, y0: float, x1: float, y1: float, c: int) -> Canvas:
        return self.each(lambda x, y: x0 <= x <= x1 and y0 <= y <= y1, c)

    def line(self, x0: float, y0: float, x1: float, y1: float, w: float, c: int) -> Canvas:
        dx, dy = x1 - x0, y1 - y0
        ll = dx * dx + dy * dy or 1e-9

        def test(x: float, y: float) -> bool:
            t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / ll))
            return math.hypot(x - (x0 + t * dx), y - (y0 + t * dy)) <= w / 2

        return self.each(test, c)

    def poly(self, pts: list[tuple[float, float]], c: int) -> Canvas:
        def inside(x: float, y: float) -> bool:
            hit = False
            j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]
                xj, yj = pts[j]
                if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                    hit = not hit
                j = i
            return hit

        return self.each(inside, c)

    def heart(self, cx: float, cy: float, size: float, c: int) -> Canvas:
        def test(x: float, y: float) -> bool:
            u = (x - cx) / size * 1.25
            v = -(y - cy) / size * 1.25 + 0.25
            return (u * u + v * v - 1) ** 3 - u * u * v ** 3 <= 0

        return self.each(test, c)

    def art(self, rows: list[str], x0: int = 0, y0: int = 0) -> Canvas:
        """Paint pixel art; '.' is transparent, 'x' paints off."""
        for dy, row in enumerate(rows):
            for dx, ch in enumerate(row):
                color = INK[ch]
                if color is not None:
                    self.set(x0 + dx, y0 + dy, color)
        return self

    def shift(self, dx: int, dy: int) -> Canvas:
        out = Canvas()
        for y in range(HEIGHT):
            for x in range(WIDTH):
                sx, sy = x - dx, y - dy
                if 0 <= sx < WIDTH and 0 <= sy < HEIGHT:
                    out.px[y * WIDTH + x] = self.px[sy * WIDTH + sx]
        return out

    def recolor(self, mapping: dict[int, int]) -> Canvas:
        out = self.copy()
        out.px = [mapping.get(p, p) for p in out.px]
        return out


def art(rows: list[str]) -> Canvas:
    if len(rows) != HEIGHT or any(len(r) != WIDTH for r in rows):
        bad = [i for i, r in enumerate(rows) if len(r) != WIDTH]
        raise ValueError(f"pixel art must be 20x20 (rows {bad or len(rows)})")
    return Canvas().art(rows)


def rows(spec: dict[int, str]) -> list[str]:
    """Sparse pixel art: only the listed rows, the rest transparent."""
    out = ["." * WIDTH for _ in range(HEIGHT)]
    for y, row in spec.items():
        if len(row) != WIDTH:
            raise ValueError(f"row {y} is {len(row)} wide")
        out[y] = row
    return out


# =================================================================== christmas
TREE = [
    ".........YY.........",
    "........YYYY........",
    ".........YY.........",
    ".........GG.........",
    "........GGGG........",
    ".......GGRGGG.......",
    "......GGGGGGGG......",
    ".......GGGGBG.......",
    "......GGYGGGGG......",
    ".....GGGGGGRGGG.....",
    "....GGGGGGGGGGGG....",
    "......GGGGGGGG......",
    ".....GGGMGGGGGG.....",
    "....GGGGGGGGYGGG....",
    "...GGRGGGGGGGGGGG...",
    "..GGGGGGGGGGGGBGGG..",
    ".........OO.........",
    ".........OO.........",
    "......RRRRRRRR......",
    ".......RRRRRR.......",
]


def xmas_tree() -> Canvas:
    return art(TREE)


def tree_twinkle() -> list[Canvas]:
    base = art(TREE)
    bulbs = [R, B, Y, M]
    frames = []
    for k in range(4):
        mapping = {bulbs[i]: bulbs[(i + k + 1) % 4] for i in range(4)}
        frame = base.copy()
        # Only recolour the bulbs (rows 5-15), not the star or the pot.
        for i in range(5 * WIDTH, 16 * WIDTH):
            frame.px[i] = mapping.get(base.px[i], base.px[i])
        frames.append(frame)
    return frames


def star_points(cx: float, cy: float, r1: float, r2: float, n: int = 5, rot: float = -90) -> list[tuple[float, float]]:
    pts = []
    for k in range(n * 2):
        r = r1 if k % 2 == 0 else r2
        a = math.radians(rot + k * 180 / n)
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


def xmas_star() -> Canvas:
    c = Canvas().poly(star_points(10, 10.8, 10, 4.2), Y)
    c.poly(star_points(10, 10.8, 4.5, 1.9), WHITE)
    return c


def snowman() -> Canvas:
    return art([
        "........IIII........",
        "........IIII........",
        "......IIIIIIII......",
        "........WWWW........",
        ".......WxWWxW.......",
        ".......WWOOWW.......",
        "........WWWW........",
        ".......RRRRRR.......",
        "......WWWWWRRW......",
        "..O..WWWWWWRWWW..O..",
        "...OWWWWWxWWWWWWO...",
        "....WWWWWWWWWWWW....",
        "....WWWWWxWWWWWW....",
        ".....WWWWWWWWWW.....",
        "....WWWWWWWWWWWW....",
        "...WWWWWWWWWWWWWW...",
        "...WWWWWWWWWWWWWW...",
        "...WWWWWWWWWWWWWW...",
        "....WWWWWWWWWWWW....",
        ".....WWWWWWWWWW.....",
    ])


def gift() -> Canvas:
    return art([
        "....................",
        "......YY....YY......",
        ".....Y..Y..Y..Y.....",
        ".....Y...YY...Y.....",
        "......YYYYYYYY......",
        "...RRRRRRYYRRRRRR...",
        "...RRRRRRYYRRRRRR...",
        "...YYYYYYYYYYYYYY...",
        "...RRRRRRYYRRRRRR...",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....RRRRRYYRRRRR....",
        "....................",
    ])


def bell() -> Canvas:
    return art([
        "....................",
        ".......RR..RR.......",
        "........RRRR........",
        ".........YY.........",
        "........YYYY........",
        ".......YYYYYY.......",
        "......YYYYYYYY......",
        "......YYWYYYYY......",
        "......YYWYYYYY......",
        ".....YYYWYYYYYY.....",
        ".....YYYYYYYYYY.....",
        ".....YYYYYYYYYY.....",
        "....YYYYYYYYYYYY....",
        "....YYYYYYYYYYYY....",
        "...YYYYYYYYYYYYYY...",
        "..AAAAAAAAAAAAAAAA..",
        ".........OO.........",
        ".........OO.........",
        "....................",
        "....................",
    ])


def candy_cane() -> Canvas:
    c = Canvas()
    path: list[tuple[float, float]] = []
    cx, cy, r = 8.0, 6.5, 4.0
    for k in range(0, 181, 6):
        a = math.radians(180 + k)
        path.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    for k in range(1, 50):
        path.append((cx + r, cy + k * 0.25))
    path.insert(0, (cx - r, cy + 1.5))
    dist = 0.0
    prev = path[0]
    for p in path:
        dist += math.hypot(p[0] - prev[0], p[1] - prev[1])
        prev = p
        color = R if int(dist / 1.6) % 2 == 0 else WHITE
        c.disc(p[0], p[1], 1.25, color)
    return c


def santa_hat() -> Canvas:
    return art([
        "....................",
        "....................",
        "................WW..",
        "...............WWWW.",
        "............RRRWWWW.",
        "..........RRRRR.WW..",
        "........RRRRRRR.....",
        "......RRRRRRRRR.....",
        ".....RRRRRRRRRR.....",
        "....RRRRRRRRRRRR....",
        "...RRRRRRRRRRRRRR...",
        "...RRRRRRRRRRRRRR...",
        "..WWWWWWWWWWWWWWWW..",
        "..WWWWWWWWWWWWWWWW..",
        "..WWWWWWWWWWWWWWWW..",
        "....................",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def bauble() -> Canvas:
    c = Canvas()
    c.line(10, 0, 10, 3, 1, Y)
    c.rect(8, 2.5, 12, 4.5, A)
    c.disc(10, 11.5, 7.6, R)
    c.rect(2, 9.2, 18, 10.4, Y)
    c.rect(2, 13.2, 18, 14.4, Y)
    c.disc(7, 8, 1.3, WHITE)
    return c


def snowflake(color: int = WHITE) -> Canvas:
    c = Canvas()
    cx = cy = 10
    for k in range(6):
        a = math.radians(k * 60 - 90)
        ex, ey = cx + math.cos(a) * 9, cy + math.sin(a) * 9
        c.line(cx, cy, ex, ey, 1.2, color)
        for along, length in ((4.5, 2.8), (7.0, 2.0)):
            bx, by = cx + math.cos(a) * along, cy + math.sin(a) * along
            for side in (-1, 1):
                b = a + side * math.radians(55)
                c.line(bx, by, bx + math.cos(b) * length, by + math.sin(b) * length, 1.1, color)
    c.disc(cx, cy, 1.4, C if color == WHITE else WHITE)
    return c


def gingerbread() -> Canvas:
    return art([
        "....................",
        "........AAAA........",
        ".......AAAAAA.......",
        ".......AxAAxA.......",
        ".......AAAAAA.......",
        ".......AWWWWA.......",
        "........AAAA........",
        "..AAAAAAAAAAAAAAAA..",
        "..WAAAAAARRAAAAAAW..",
        "..AAAAAAAAAAAAAAAA..",
        ".......AAAAAA.......",
        ".......AARRAA.......",
        ".......AAAAAA.......",
        "......AAAAAAAA......",
        "......AAA..AAA......",
        ".....AAA....AAA.....",
        ".....WAA....AAW.....",
        "....AAA......AAA....",
        "....................",
        "....................",
    ])


def stocking() -> Canvas:
    return art([
        "....................",
        "....................",
        ".....WWWWWWWW.......",
        ".....WWWWWWWW.......",
        ".....WWWWWWWW.......",
        ".....RRRRRRRR.......",
        ".....RRRRRRRR.......",
        ".....GGGGGGGG.......",
        ".....RRRRRRRR.......",
        ".....GGGGGGGG.......",
        ".....RRRRRRRR.......",
        ".....RRRRRRRR.......",
        ".....RRRRRRRRRR.....",
        "....RRRRRRRRRRRRR...",
        "....RRRRRRRRRRRRRR..",
        "....RRRRRRRRRRRRRR..",
        ".....RRRRRRRRRRRR...",
        "......RRRRRRRRRR....",
        "....................",
        "....................",
    ])


def wreath() -> Canvas:
    c = Canvas().ring(10, 10, 5.0, 9.3, G)
    for a in range(15, 360, 40):
        r = 7.2 + (0.9 if a % 80 == 15 else -0.6)
        c.disc(10 + math.cos(math.radians(a)) * r, 10 + math.sin(math.radians(a)) * r, 0.9, R)
    c.art(rows({
        15: "......RRR..RRR......",
        16: ".......RRRRRR.......",
        17: "........RRRR........",
        18: ".......RR..RR.......",
        19: "......RR....RR......",
    }))
    return c


def candle() -> list[Canvas]:
    body = rows({
        9: "......RRRRRRRR......",
        10: "......RWRRRRRR......",
        11: "......RWRRRRRR......",
        12: "......RRRRRRRR......",
        13: "......RRRRRRRR......",
        14: "......RRRRRRRR......",
        15: "......RRRRRRRR......",
        16: "......RRRRRRRR......",
        17: "......RRRRRRRR......",
        18: "....AAAAAAAAAAAA....",
        19: "...AAAAAAAAAAAAAA...",
    })
    flames = [
        {2: ".........Y..........", 3: ".........YY.........", 4: "........YYOY........", 5: "........YOOY........", 6: "........YOWY........", 7: ".........YY........."},
        {2: "..........Y.........", 3: ".........YY.........", 4: ".........YOYY.......", 5: "........YOOY........", 6: "........YWOY........", 7: ".........YY........."},
        {3: ".........Y..........", 4: "........YYY.........", 5: "........YOOY........", 6: "........YOWY........", 7: ".........YY........."},
    ]
    return [Canvas().art(body).art(rows(f)) for f in flames]


# ===================================================================== weather
CLOUD = [
    ".......WWWW.........",
    "......WWWWWW..WW....",
    ".....WWWWWWWWWWWW...",
    "...WWWWWWWWWWWWWWW..",
    "..WWWWWWWWWWWWWWWWW.",
    ".WWWWWWWWWWWWWWWWWWW",
    ".WWWWWWWWWWWWWWWWWWW",
    "..WWWWWWWWWWWWWWWWW.",
    "...WWWWWWWWWWWWWWW..",
]


def sun() -> Canvas:
    c = Canvas()
    for k in range(8):
        a = math.radians(k * 45)
        c.line(10 + math.cos(a) * 6.5, 10 + math.sin(a) * 6.5, 10 + math.cos(a) * 9.6, 10 + math.sin(a) * 9.6, 1.6, O if k % 2 else A)
    c.disc(10, 10, 5.2, Y)
    return c


def cloud() -> Canvas:
    return Canvas().art(CLOUD, 0, 5)


def rain(phase: int = 0) -> Canvas:
    c = Canvas().art(CLOUD, 0, 1)
    for x, y in ((3, 12), (7, 14), (11, 12), (15, 14), (5, 17), (9, 18), (13, 17), (17, 18)):
        yy = 11 + (y - 11 + phase * 2) % 9
        c.line(x + 0.5, yy, x + 0.5, yy + 1.2, 1, S)
    return c


def storm() -> Canvas:
    c = Canvas().art(CLOUD, 0, 1)
    c.art(rows({
        10: "..........YYY.......",
        11: ".........YYY........",
        12: "........YYYYYY......",
        13: "...........YY.......",
        14: "..........YY........",
        15: ".........YY.........",
        16: "........Y...........",
    }))
    for x, y in ((3, 12), (5, 16), (15, 12), (16, 16)):
        c.line(x + 0.5, y, x + 0.5, y + 1.2, 1, S)
    return c


def snow_cloud() -> Canvas:
    c = Canvas().art(CLOUD, 0, 1)
    for x, y in ((3, 12), (8, 13), (13, 12), (17, 14), (5, 16), (11, 17), (15, 18), (2, 19)):
        c.set(x, y, WHITE)
        c.set(x - 1, y, C)
        c.set(x + 1, y, C)
        c.set(x, y - 1, C)
        c.set(x, y + 1, C)
    return c


def moon() -> Canvas:
    c = Canvas().disc(9, 10.5, 7.5, Y)
    c.disc(12.5, 8, 6.6, OFF)
    for x, y in ((15, 3), (17, 9), (13, 15), (4, 2)):
        c.set(x, y, WHITE)
    c.set(17, 15, C)
    return c


def rainbow() -> Canvas:
    c = Canvas()
    for i, color in enumerate((R, O, Y, G, S, B, P)):
        c.ring(10, 16, 9.6 - i, 10.6 - i, color, arc=(180, 360))
    c.art(rows({
        15: "WWW..............WWW",
        16: "WWWW............WWWW",
        17: ".WWW............WWW.",
    }))
    return c


def umbrella() -> Canvas:
    return art([
        "..C.......C......C..",
        "....................",
        ".....C..............",
        "........MMMM......C.",
        "......MMMMMMMM......",
        "....MMMMPPPPMMMM....",
        "...MMMMMPPPPMMMMM...",
        "..MMMMMMPPPPMMMMMM..",
        ".MMMMMMMPPPPMMMMMMM.",
        ".M..M...M..M...M..M.",
        ".........WW.........",
        ".........WW.........",
        ".........WW.........",
        ".........WW.........",
        ".........WW.........",
        ".........WW.........",
        ".....WW..WW.........",
        "......WWWW..........",
        "....................",
        "....................",
    ])


# ======================================================================== love
BIG_HEART = rows({
    2: "...RRRR......RRRR...",
    3: "..RRRRRR....RRRRRR..",
    4: ".RRRRRRRR..RRRRRRRR.",
    5: ".RRWWRRRRRRRRRRRRRR.",
    6: ".RWWRRRRRRRRRRRRRRR.",
    7: ".RRRRRRRRRRRRRRRRRR.",
    8: ".RRRRRRRRRRRRRRRRRR.",
    9: "..RRRRRRRRRRRRRRRR..",
    10: "...RRRRRRRRRRRRRR...",
    11: "....RRRRRRRRRRRR....",
    12: ".....RRRRRRRRRR.....",
    13: "......RRRRRRRR......",
    14: ".......RRRRRR.......",
    15: "........RRRR........",
    16: ".........RR.........",
})
SMALL_HEART = rows({
    5: ".....RRR....RRR.....",
    6: "....RRRRR..RRRRR....",
    7: "....RRRRRRRRRRRR....",
    8: "....RRRRRRRRRRRR....",
    9: ".....RRRRRRRRRR.....",
    10: "......RRRRRRRR......",
    11: ".......RRRRRR.......",
    12: "........RRRR........",
    13: ".........RR.........",
})


def heart(color: int = R) -> Canvas:
    return Canvas().art(BIG_HEART).recolor({R: color})


def small_heart(color: int = R) -> Canvas:
    return Canvas().art(SMALL_HEART).recolor({R: color})


def two_hearts() -> Canvas:
    c = Canvas().heart(7.5, 7.8, 6.2, R)
    c.heart(13.2, 13.0, 6.0, OFF)
    c.heart(13.2, 13.0, 5.2, K)
    return c


def heart_outline() -> Canvas:
    c = heart(M)
    inner = small_heart(OFF)
    for i, v in enumerate(inner.px):
        if v == OFF and SMALL_HEART[i // WIDTH][i % WIDTH] == "R":
            c.px[i] = OFF
    c.art(rows({
        7: "........K..K........",
        8: ".......KKKKKK.......",
        9: "........KKKK........",
        10: ".........KK.........",
    }))
    return c


# ======================================================================= faces
def face(features: dict[int, str], color: int = Y) -> Canvas:
    return Canvas().disc(10, 10, 9.6, color).art(rows(features))


EYES = {6: "......xx....xx......", 7: "......xx....xx......", 8: "......xx....xx......"}
SMILE = {12: "....x..........x....", 13: ".....x........x.....", 14: "......xxxxxxxx......"}


def smile() -> Canvas:
    return face({**EYES, **SMILE})


def blink() -> list[Canvas]:
    return [smile(), face({8: "......xx....xx......", **SMILE})]


def wink() -> Canvas:
    return face({6: "............xx......", 7: "............xx......", 8: ".....xxx....xx......", **SMILE})


def laugh() -> Canvas:
    return face({
        6: "......x......x......",
        7: ".....x.x....x.x.....",
        11: "....xxxxxxxxxxxx....",
        12: ".....xRRRRRRRRx.....",
        13: "......xRRRRRRx......",
        14: ".......xxxxxx.......",
    })


def sad() -> Canvas:
    return face({
        **EYES,
        9: "......C.............",
        10: "......C.............",
        13: "......xxxxxxxx......",
        14: ".....x........x.....",
        15: "....x..........x....",
    })


def love_eyes() -> Canvas:
    return face({
        5: ".....R.R....R.R.....",
        6: "....RRRRR..RRRRR....",
        7: ".....RRR....RRR.....",
        8: "......R......R......",
        **SMILE,
    })


def surprised() -> Canvas:
    return face({
        **EYES,
        11: "........xxxx........",
        12: ".......xxxxxx.......",
        13: ".......xxxxxx.......",
        14: "........xxxx........",
    })


def sleepy() -> Canvas:
    c = face({8: ".....xxx....xxx.....", 13: ".......xxxxxx......."})
    c.art(rows({0: "...............WWW..", 1: "................W...", 2: "...............WWW.."}))
    return c


def cool() -> Canvas:
    return face({
        6: "....xxxxxxxxxxxx....",
        7: "....xxxxx..xxxxx....",
        8: ".....xxx....xxx.....",
        12: "..............x.....",
        13: "......xxxxxxxx......",
    })


# ===================================================================== animals
def cat() -> Canvas:
    return art([
        "....................",
        "..O..............O..",
        "..OO............OO..",
        "..OKO..........OKO..",
        "..OKKO........OKKO..",
        "..OOOOOOOOOOOOOOOO..",
        ".OOOOOOOOOOOOOOOOOO.",
        ".OOOOOOOOOOOOOOOOOO.",
        ".OOOGGGOOOOOOGGGOOO.",
        ".OOOGxGOOOOOOGxGOOO.",
        ".OOOGGGOOOOOOGGGOOO.",
        ".OOOOOOOOOOOOOOOOOO.",
        "WW.OOOOOOKKOOOOOO.WW",
        "..WOOOOOxOOxOOOOOW..",
        "...OOOOOOxxOOOOOO...",
        "....OOOOOOOOOOOO....",
        "......OOOOOOOO......",
        "....................",
        "....................",
        "....................",
    ])


def dog() -> Canvas:
    return art([
        "....................",
        "....................",
        "..OOO..AAAAAA..OOO..",
        ".OOOO.AAAAAAAA.OOOO.",
        ".OOOOAAAAAAAAAAOOOO.",
        ".OOOOAAAAAAAAAAOOOO.",
        ".OOOAAxAAAAAAxAAOOO.",
        ".OOOAAxAAAAAAxAAOOO.",
        ".OOOAAAAAAAAAAAAOOO.",
        "..OOAAAAWWWWAAAAOO..",
        "..OO.AAAWWWWAAA.OO..",
        ".....AAWWxxWWAA.....",
        ".....AAWWWWWWAA.....",
        "......AAWKKWAA......",
        ".......AAKKAA.......",
        "........AAAA........",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def fish() -> Canvas:
    return art([
        "....................",
        ".C..................",
        "....................",
        "C...................",
        "....................",
        "......OOOOOO........",
        "....OOOOOOOOOO....OO",
        "...OOOOOOOOOOOO..OOO",
        "..OOWxOOOOOOOOOOOOO.",
        ".OOOOOOOOYOOOOOOOOO.",
        ".OOOOOOOOYOOOOOOOOO.",
        "..OOOOOOOOOOOOOOOOO.",
        "...OOOOOOOOOOOO..OOO",
        "....OOOOOOOOOO....OO",
        "......OOOOOO........",
        "....................",
        "..........C.........",
        "....................",
        "BBBBBBBBBBBBBBBBBBBB",
        "....................",
    ])


def butterfly() -> Canvas:
    return art([
        ".......W....W.......",
        "........W..W........",
        ".PPP............PPP.",
        "PPPPP..........PPPPP",
        "PPYYPP...WW...PPYYPP",
        "PPYYPPP..WW..PPPYYPP",
        "PPPPPPPP.WW.PPPPPPPP",
        ".PPPPPPPPWWPPPPPPPP.",
        "..PPPPPPPWWPPPPPPP..",
        "....PPPPPWWPPPPP....",
        "....MMMMMWWMMMMM....",
        "...MMMMMMWWMMMMMM...",
        "..MMKKMMMWWMMMKKMM..",
        "..MMKKMM.WW.MMKKMM..",
        "..MMMMM..WW..MMMMM..",
        "...MMM...WW...MMM...",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def bunny() -> Canvas:
    return art([
        "......WW....WW......",
        ".....WKKW..WKKW.....",
        ".....WKKW..WKKW.....",
        ".....WKKW..WKKW.....",
        ".....WKKW..WKKW.....",
        ".....WKKW..WKKW.....",
        "......WW....WW......",
        ".....WWWWWWWWWW.....",
        "....WWWWWWWWWWWW....",
        "....WW.WWWWWW.WW....",
        "....WWWWWWWWWWWW....",
        "....WWWWWKKWWWWW....",
        ".....WWWW..WWWW.....",
        "......WWWWWWWW......",
        ".....WWWWWWWWWW.....",
        "....WWWWWWWWWWWW....",
        "....WWWWWWWWWWWW....",
        "....WWWWWWWWWWWW....",
        ".....WWW....WWW.....",
        "....................",
    ])


def owl() -> Canvas:
    return art([
        "....................",
        "...A............A...",
        "...AA..........AA...",
        "...AAAAAAAAAAAAAA...",
        "..AAWWWWAAAAWWWWAA..",
        "..AWWWWWWAAWWWWWWA..",
        "..AWWxxWWAAWWxxWWA..",
        "..AWWxxWWAAWWxxWWA..",
        "..AWWWWWWOOWWWWWWA..",
        "..AAWWWWAOOAWWWWAA..",
        "..AAAAAAAAAAAAAAAA..",
        "..AAAYAYAYAYAYAYAA..",
        "..AAYAYAYAYAYAYAAA..",
        "..AAAYAYAYAYAYAYAA..",
        "...AAAAAAAAAAAAAA...",
        "....AAAAAAAAAAAA....",
        ".....OO......OO.....",
        "...OOOOOOOOOOOOOO...",
        "....................",
        "....................",
    ])


GHOST = [
    "....................",
    "....................",
    ".......WWWWWW.......",
    ".....WWWWWWWWWW.....",
    "....WWWWWWWWWWWW....",
    "...WWWWWWWWWWWWWW...",
    "...WWWxxWWWWxxWWW...",
    "...WWWxxWWWWxxWWW...",
    "..WWWWWWWWWWWWWWWW..",
    "..WWWWWWWxxWWWWWWW..",
    "..WWWWWWWxxWWWWWWW..",
    "..WWWWWWWWWWWWWWWW..",
    "..WWWWWWWWWWWWWWWW..",
    "..WWWWWWWWWWWWWWWW..",
    "..WWWWWWWWWWWWWWWW..",
    "..WWWWWWWWWWWWWWWW..",
    "..WWWWWWWWWWWWWWWW..",
    "..WW.WWW.WWW.WWW.W..",
    "..W...W...W...W.....",
    "....................",
]


def ghost() -> Canvas:
    return art(GHOST)


def ghost_float() -> list[Canvas]:
    g = art(GHOST)
    return [g, g.shift(0, -1), g.shift(0, -2), g.shift(0, -1)]


def pumpkin() -> Canvas:
    return art([
        "....................",
        "....................",
        ".........GG.........",
        "........GG..........",
        "....OOOOOOOOOOOO....",
        "..OOOOOOOOOOOOOOOO..",
        ".OOOOOOOOOOOOOOOOOO.",
        ".OOOxxOOOOOOOOxxOOO.",
        "OOOOxxOOOOOOOOxxOOOO",
        "OOOOOOOOOxxOOOOOOOOO",
        "OOOOOOOOOOOOOOOOOOOO",
        "OOOOxxxxxxxxxxxxOOOO",
        "OOOOOxOOxOOxOOxOOOOO",
        ".OOOOOOOOOOOOOOOOOO.",
        "..OOOOOOOOOOOOOOOO..",
        "....OOOOOOOOOOOO....",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


# ===================================================================== symbols
def check() -> Canvas:
    c = Canvas()
    c.line(3.5, 10.5, 8, 15, 2.8, G)
    c.line(8, 15, 16.5, 4.5, 2.8, G)
    return c


def cross() -> Canvas:
    c = Canvas()
    c.line(4, 4, 16, 16, 2.8, R)
    c.line(16, 4, 4, 16, 2.8, R)
    return c


def warning() -> Canvas:
    c = Canvas().poly([(10, 1.5), (19.2, 18), (0.8, 18)], Y)
    c.rect(9, 6.5, 11, 12.6, OFF)
    c.rect(9, 14.5, 11, 16.4, OFF)
    return c


def exclamation() -> Canvas:
    c = Canvas().disc(10, 10, 9.6, R)
    c.rect(8.6, 3.5, 11.4, 11.8, WHITE)
    c.rect(8.6, 13.8, 11.4, 16.4, WHITE)
    return c


def question() -> Canvas:
    c = Canvas().disc(10, 10, 9.6, B)
    c.art(rows({
        3: "........WWWW........",
        4: ".......WWWWWW.......",
        5: ".......WW..WW.......",
        6: "...........WW.......",
        7: "..........WWW.......",
        8: ".........WWW........",
        9: ".........WW.........",
        10: ".........WW.........",
        13: ".........WW.........",
        14: ".........WW.........",
    }))
    return c


def arrow(direction: str) -> Canvas:
    pts = [(2, 8), (10, 8), (10, 3), (18, 10), (10, 17), (10, 12), (2, 12)]
    rot = {"right": 0, "down": 90, "left": 180, "up": 270}[direction]
    a = math.radians(rot)
    turned = [
        (10 + (x - 10) * math.cos(a) - (y - 10) * math.sin(a), 10 + (x - 10) * math.sin(a) + (y - 10) * math.cos(a))
        for x, y in pts
    ]
    return Canvas().poly(turned, C)


def music() -> Canvas:
    return art([
        "....................",
        "....................",
        ".......CCCCCCCCCC...",
        ".......CCCCCCCCCC...",
        ".......CC......CC...",
        ".......CC......CC...",
        ".......CC......CC...",
        ".......CC......CC...",
        ".......CC......CC...",
        ".......CC......CC...",
        ".......CC......CC...",
        ".....CCCC....CCCC...",
        "....CCCCC...CCCCC...",
        "....CCCCC...CCCCC...",
        ".....CCC.....CCC....",
        "....................",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def lightning() -> Canvas:
    return art([
        "....................",
        "...........YYYYYY...",
        "..........YYYYYY....",
        ".........YYYYYY.....",
        "........YYYYYY......",
        ".......YYYYYY.......",
        "......YYYYYYYYYYY...",
        ".....YYYYYYYYYYY....",
        "...........YYYY.....",
        "..........YYYY......",
        ".........YYYY.......",
        "........YYY.........",
        ".......YYY..........",
        "......YY............",
        ".....YY.............",
        "....Y...............",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def home() -> Canvas:
    return art([
        "....................",
        "....................",
        ".........RR.........",
        "........RRRR..OO....",
        ".......RRRRRR.OO....",
        "......RRRRRRRROO....",
        ".....RRRRRRRRRR.....",
        "....RRRRRRRRRRRR....",
        "...RRRRRRRRRRRRRR...",
        "..RRRRRRRRRRRRRRRR..",
        "....WWWWWWWWWWWW....",
        "....WYYWWWWWWYYW....",
        "....WYYWWWWWWYYW....",
        "....WWWWWOOWWWWW....",
        "....WWWWWOOWWWWW....",
        "....WWWWWOOWWWWW....",
        "....WWWWWOOWWWWW....",
        "GGGGGGGGGGGGGGGGGGGG",
        "....................",
        "....................",
    ])


def wifi() -> Canvas:
    c = Canvas()
    for r in (4.5, 8.5, 12.5):
        c.ring(10, 17, r - 1.3, r, C, arc=(225, 315))
    c.disc(10, 16.6, 1.6, C)
    return c


def power() -> Canvas:
    c = Canvas().ring(10, 11, 5.6, 7.8, G, arc=(300, 240))
    c.rect(9, 1.5, 11, 10, G)
    return c


def flag_pl() -> Canvas:
    return Canvas().rect(0, 3, 20, 10, WHITE).rect(0, 10, 20, 17, R)


def spinner() -> list[Canvas]:
    frames = []
    for k in range(8):
        c = Canvas()
        for i in range(8):
            a = math.radians(i * 45 - 90)
            age = (k - i) % 8
            color = WHITE if age == 0 else (C if age < 3 else (B if age < 5 else OFF))
            if color != OFF:
                c.disc(10 + math.cos(a) * 6.5, 10 + math.sin(a) * 6.5, 1.6, color)
        frames.append(c)
    return frames


# ================================================================= food & party
def coffee() -> Canvas:
    return art([
        "....................",
        ".......W...W........",
        "........W...W.......",
        ".......W...W........",
        "........W...W.......",
        "....................",
        "...WWWWWWWWWWWW.....",
        "...WAAAAAAAAAAW.....",
        "...WWWWWWWWWWWWWW...",
        "...WWWWWWWWWWWW..W..",
        "...WWWWRRWWWWWW..W..",
        "...WWWWWWWWWWWWWW...",
        "....WWWWWWWWWW......",
        ".....WWWWWWWW.......",
        "..OOOOOOOOOOOOOO....",
        "....................",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def pizza() -> Canvas:
    return art([
        "....................",
        "....................",
        "..OOOOOOOOOOOOOOOO..",
        "..OOOOOOOOOOOOOOOO..",
        "...YYYYYYYYYYYYYY...",
        "...YYRRYYYYYYYYYY...",
        "....YRRYYYYYRRYY....",
        "....YYYYYYYYRRYY....",
        ".....YYYYYYYYYY.....",
        ".....YYYRRYYYGY.....",
        "......YYRRYYYY......",
        "......YGYYYYYY......",
        ".......YYYYYY.......",
        ".......YYYRRY.......",
        "........YYYY........",
        "........YYYY........",
        ".........YY.........",
        ".........YY.........",
        "....................",
        "....................",
    ])


def ice_cream() -> Canvas:
    return art([
        "....................",
        "........KKKK........",
        ".......KKKKKK.......",
        "......KKWKKKKK......",
        "......KWKKKKKK......",
        "......KKKKKKKK......",
        ".....TTTTTTTTTT.....",
        "....TTTTTTTTTTTT....",
        "....TTWTTTTTTTTT....",
        "....TTTTTTTTTTTT....",
        "....AAAAAAAAAAAA....",
        ".....AOAAOAAOAA.....",
        "......AAOAAOAA......",
        "......AOAAOAAA......",
        ".......AAOAAA.......",
        ".......AOAAOA.......",
        "........AAAA........",
        "........AOAA........",
        ".........AA.........",
        "....................",
    ])


def cake() -> Canvas:
    return art([
        "....................",
        "....................",
        "......Y..Y..Y.......",
        "......O..O..O.......",
        "......C..C..C.......",
        "......C..C..C.......",
        "...KKKKKKKKKKKKKK...",
        "...KWKKWKKWKKWKKK...",
        "...WWWWWWWWWWWWWW...",
        "...WWWWWWWWWWWWWW...",
        "...RRRRRRRRRRRRRR...",
        "...WWWWWWWWWWWWWW...",
        "...WWWWWWWWWWWWWW...",
        "...WWWWWWWWWWWWWW...",
        ".BBBBBBBBBBBBBBBBBB.",
        "....................",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def beer() -> Canvas:
    return art([
        "....................",
        "....................",
        "....WWWWWWWWWW......",
        "...WWWWWWWWWWWW.....",
        "....WYYYYYYYYW......",
        "....WYYYYYYYYWWWW...",
        "....WYYYWYYYYW..W...",
        "....WYYYYYYYYW..W...",
        "....WYYYYYWYYW..W...",
        "....WYYYYYYYYW..W...",
        "....WYYWYYYYYW..W...",
        "....WYYYYYYYYWWWW...",
        "....WYYYYYYYYW......",
        "....WYYYYYYYYW......",
        "....WWWWWWWWWW......",
        "....................",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def cocktail() -> Canvas:
    return art([
        "....................",
        "..............G.....",
        "..WWWWWWWWWWWWWRWW..",
        "...WKKKKKKKKKKKKW...",
        "....WKKKKKKKKKKW....",
        ".....WKKKKKKKKW.....",
        "......WKKKKKKW......",
        ".......WKKKKW.......",
        "........WKKW........",
        ".........WW.........",
        ".........WW.........",
        ".........WW.........",
        ".........WW.........",
        ".........WW.........",
        ".........WW.........",
        "......WWWWWWWW......",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def apple() -> Canvas:
    return art([
        "....................",
        "..........GG........",
        ".........OGGG.......",
        ".........O..........",
        "....RRRRR.RRRRR.....",
        "...RRRRRRRRRRRRR....",
        "..RRWRRRRRRRRRRRR...",
        "..RWWRRRRRRRRRRRRR..",
        "..RWRRRRRRRRRRRRRR..",
        "..RRRRRRRRRRRRRRRR..",
        "..RRRRRRRRRRRRRRRR..",
        "..RRRRRRRRRRRRRRRR..",
        "...RRRRRRRRRRRRRR...",
        "...RRRRRRRRRRRRRR...",
        "....RRRRRRRRRRRR....",
        ".....RRRR..RRRR.....",
        "....................",
        "....................",
        "....................",
        "....................",
    ])


def donut() -> Canvas:
    c = Canvas().ring(10, 10, 3.2, 9.2, A)
    c.ring(10, 10, 3.2, 7.8, K)
    for x, y, col in ((6, 5, Y), (13, 4, C), (15, 8, WHITE), (4, 10, L), (15, 13, Y), (6, 14, C), (10, 16, WHITE), (11, 5, L), (4, 7, WHITE)):
        c.set(x, y, col)
    return c


def balloon() -> Canvas:
    c = Canvas().ellipse(10, 7.5, 6.2, 7.0, R)
    c.disc(7.4, 4.6, 1.1, WHITE)
    c.poly([(9, 14), (11, 14), (10, 15.6)], R)
    for k in range(4):
        c.set(10 + (k % 2), 15 + k, WHITE)
    return c


# ================================================================== catalogue
def _still(fn: Callable[[], Canvas]) -> Callable[[], list[Canvas]]:
    return lambda: [fn()]


_ENTRIES: list[tuple[str, str, str, Callable[[], list[Canvas]], int]] = [
    # id, name, category, frames, ms per frame (animations)
    ("xmas_tree", "Christmas tree", "christmas", _still(xmas_tree), 0),
    ("tree_twinkle", "Twinkling tree", "christmas", tree_twinkle, 700),
    ("xmas_star", "Star", "christmas", _still(xmas_star), 0),
    ("snowman", "Snowman", "christmas", _still(snowman), 0),
    ("gift", "Gift", "christmas", _still(gift), 0),
    ("bell", "Bell", "christmas", _still(bell), 0),
    ("candy_cane", "Candy cane", "christmas", _still(candy_cane), 0),
    ("santa_hat", "Santa hat", "christmas", _still(santa_hat), 0),
    ("bauble", "Bauble", "christmas", _still(bauble), 0),
    ("snowflake", "Snowflake", "christmas", _still(snowflake), 0),
    ("gingerbread", "Gingerbread", "christmas", _still(gingerbread), 0),
    ("stocking", "Stocking", "christmas", _still(stocking), 0),
    ("wreath", "Wreath", "christmas", _still(wreath), 0),
    ("candle", "Candle", "christmas", candle, 500),
    ("sun", "Sun", "weather", _still(sun), 0),
    ("cloud", "Cloud", "weather", _still(cloud), 0),
    ("rain", "Rain", "weather", lambda: [rain(k) for k in range(3)], 600),
    ("storm", "Thunderstorm", "weather", _still(storm), 0),
    ("snow", "Snow", "weather", _still(snow_cloud), 0),
    ("moon", "Moon", "weather", _still(moon), 0),
    ("rainbow", "Rainbow", "weather", _still(rainbow), 0),
    ("umbrella", "Umbrella", "weather", _still(umbrella), 0),
    ("heart", "Heart", "love", _still(heart), 0),
    ("heartbeat", "Heartbeat", "love", lambda: [heart(), small_heart()], 600),
    ("two_hearts", "Two hearts", "love", _still(two_hearts), 0),
    ("heart_outline", "Heart in heart", "love", _still(heart_outline), 0),
    ("smile", "Smile", "faces", _still(smile), 0),
    ("blink", "Blinking smile", "faces", blink, 0),
    ("wink", "Wink", "faces", _still(wink), 0),
    ("laugh", "Laugh", "faces", _still(laugh), 0),
    ("sad", "Sad", "faces", _still(sad), 0),
    ("love_eyes", "In love", "faces", _still(love_eyes), 0),
    ("surprised", "Surprised", "faces", _still(surprised), 0),
    ("sleepy", "Sleepy", "faces", _still(sleepy), 0),
    ("cool", "Cool", "faces", _still(cool), 0),
    ("cat", "Cat", "animals", _still(cat), 0),
    ("dog", "Dog", "animals", _still(dog), 0),
    ("fish", "Fish", "animals", _still(fish), 0),
    ("butterfly", "Butterfly", "animals", _still(butterfly), 0),
    ("bunny", "Bunny", "animals", _still(bunny), 0),
    ("owl", "Owl", "animals", _still(owl), 0),
    ("ghost", "Ghost", "animals", _still(ghost), 0),
    ("ghost_float", "Floating ghost", "animals", ghost_float, 450),
    ("pumpkin", "Pumpkin", "animals", _still(pumpkin), 0),
    ("check", "Check", "symbols", _still(check), 0),
    ("cross", "Cross", "symbols", _still(cross), 0),
    ("warning", "Warning", "symbols", _still(warning), 0),
    ("exclamation", "Attention", "symbols", _still(exclamation), 0),
    ("question", "Question", "symbols", _still(question), 0),
    ("arrow_up", "Arrow up", "symbols", _still(lambda: arrow("up")), 0),
    ("arrow_down", "Arrow down", "symbols", _still(lambda: arrow("down")), 0),
    ("arrow_left", "Arrow left", "symbols", _still(lambda: arrow("left")), 0),
    ("arrow_right", "Arrow right", "symbols", _still(lambda: arrow("right")), 0),
    ("music", "Music", "symbols", _still(music), 0),
    ("lightning", "Lightning", "symbols", _still(lightning), 0),
    ("home", "Home", "symbols", _still(home), 0),
    ("wifi", "Wi-Fi", "symbols", _still(wifi), 0),
    ("power", "Power", "symbols", _still(power), 0),
    ("flag_pl", "Polish flag", "symbols", _still(flag_pl), 0),
    ("spinner", "Spinner", "symbols", spinner, 250),
    ("coffee", "Coffee", "food", _still(coffee), 0),
    ("pizza", "Pizza", "food", _still(pizza), 0),
    ("ice_cream", "Ice cream", "food", _still(ice_cream), 0),
    ("cake", "Birthday cake", "food", _still(cake), 0),
    ("beer", "Beer", "food", _still(beer), 0),
    ("cocktail", "Cocktail", "food", _still(cocktail), 0),
    ("apple", "Apple", "food", _still(apple), 0),
    ("donut", "Donut", "food", _still(donut), 0),
    ("balloon", "Balloon", "food", _still(balloon), 0),
]

# Per-frame timing for animations whose frames should not be equal.
_DURATIONS = {"blink": [2200, 220]}


@cache
def catalogue() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for gid, name, category, make, ms in _ENTRIES:
        frames = [c.px for c in make()]
        out[gid] = {
            "id": gid,
            "name": name,
            "category": category,
            "frames": frames,
            "durations": _DURATIONS.get(gid) or [ms or 1000] * len(frames),
        }
    return out


def get_entry(gid: str) -> dict[str, Any]:
    try:
        return catalogue()[gid]
    except KeyError as err:
        raise ValueError(f"unknown gallery picture {gid!r}") from err


def gallery_list() -> list[dict[str, Any]]:
    return list(catalogue().values())
