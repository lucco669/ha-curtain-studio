"""Animated effects for the 20x20 curtain.

Every LED can only be a vivid hue (byte 0..180), white (255) or off (254) – there
is no per-LED dimming – so effects work with colour and shape, not brightness.

Two kinds:
  live   – Home Assistant computes every frame and uploads it (only changed LEDs
           are sent, ~0.7 s per frame on the fast profile).
  smooth – one tileable picture that the curtain itself moves (loop up/down/left/
           right, blink, breathe). Perfectly fluid, no uploads after the first.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any

from .color import NAMED, parse_color
from .const import HEIGHT, OFF, PIXELS, WHITE, WIDTH

Frame = list[int]

RED, ORANGE, AMBER, YELLOW, LIME, GREEN, MINT, CYAN, SKY, BLUE, INDIGO, PURPLE, MAGENTA, PINK = (
    0, 15, 20, 30, 45, 60, 75, 90, 100, 120, 135, 140, 150, 165,
)

PALETTES: dict[str, list[int]] = {
    "rainbow": [RED, ORANGE, YELLOW, LIME, GREEN, CYAN, BLUE, PURPLE, MAGENTA, PINK],
    "christmas": [RED, GREEN, WHITE, AMBER],
    "warm": [RED, ORANGE, AMBER, YELLOW, PINK],
    "cool": [CYAN, SKY, BLUE, INDIGO, PURPLE, MINT],
    "aurora": [GREEN, MINT, CYAN, SKY, PURPLE, MAGENTA],
    "party": [MAGENTA, CYAN, YELLOW, LIME, PINK, BLUE],
    "ice": [WHITE, CYAN, SKY, BLUE],
    "fire": [RED, ORANGE, AMBER, YELLOW],
    "polska": [WHITE, RED],
}
# Colour params accept a palette name, "multi" (= rainbow palette) or any single colour.
PALETTE_CHOICES = ["rainbow", "christmas", "warm", "cool", "aurora", "party", "ice", "fire", "polska"]
COLOR_CHOICES = ["white", *[c for c in NAMED if c not in ("off", "black", "none", "white")]]


@dataclass
class Param:
    key: str
    label: str
    kind: str  # "palette" | "color" | "int" | "choice" | "bool"
    default: Any
    min: int | None = None
    max: int | None = None
    options: list[str] | None = None

    def as_dict(self) -> dict[str, Any]:
        d = {"key": self.key, "label": self.label, "kind": self.kind, "default": self.default}
        if self.min is not None:
            d["min"] = self.min
            d["max"] = self.max
        if self.kind == "palette":
            d["options"] = PALETTE_CHOICES + COLOR_CHOICES
        elif self.kind == "color":
            d["options"] = COLOR_CHOICES
        elif self.options:
            d["options"] = self.options
        return d


def palette(value: Any) -> list[int]:
    """A palette name, 'multi', or one colour (→ a one-colour palette)."""
    if value in (None, "", "multi"):
        return PALETTES["rainbow"]
    if isinstance(value, str) and value in PALETTES:
        return PALETTES[value]
    c = parse_color(value, WHITE)
    return [c if isinstance(c, int) else WHITE]


def one_color(value: Any, default: int = WHITE) -> int:
    c = parse_color(value, default)
    return c if isinstance(c, int) else default


def blank() -> Frame:
    return [OFF] * PIXELS


def put(frame: Frame, x: float, y: float, color: int) -> None:
    xi, yi = int(round(x)), int(round(y))
    if 0 <= xi < WIDTH and 0 <= yi < HEIGHT:
        frame[yi * WIDTH + xi] = color


class Effect:
    id = ""
    name = ""
    kind = "live"  # live | smooth
    icon = "mdi:creation"
    description = ""
    params: list[Param] = []
    # Seconds between frames (0 = as fast as the curtain takes them).
    interval = 0.0
    # Smooth effects: native movement + speed of the curtain.
    movement = "still"

    def __init__(self, seed: int | None = None, **values: Any) -> None:
        self.rng = random.Random(seed)
        self.p = {p.key: values.get(p.key, p.default) for p in self.params}
        for p in self.params:
            if p.kind == "int":
                try:
                    v = int(self.p[p.key])
                except (TypeError, ValueError):
                    v = int(p.default)
                self.p[p.key] = max(p.min, min(p.max, v))
            elif p.kind == "bool":
                self.p[p.key] = bool(self.p[p.key])
            elif p.kind == "choice" and self.p[p.key] not in (p.options or []):
                self.p[p.key] = p.default
        self.t = 0
        self.setup()

    def setup(self) -> None:
        pass

    def next(self) -> Frame:
        frame = self.render()
        self.t += 1
        return frame

    def render(self) -> Frame:
        raise NotImplementedError

    @property
    def native_speed(self) -> int:
        return int(self.p.get("speed", 40))

    @classmethod
    def describe(cls) -> dict[str, Any]:
        return {
            "id": cls.id,
            "name": cls.name,
            "kind": cls.kind,
            "icon": cls.icon,
            "description": cls.description,
            "movement": cls.movement,
            "params": [p.as_dict() for p in cls.params],
        }


EFFECTS: dict[str, type[Effect]] = {}


def register(cls: type[Effect]) -> type[Effect]:
    EFFECTS[cls.id] = cls
    return cls


def make_effect(effect_id: str, params: dict[str, Any] | None = None, seed: int | None = None) -> Effect:
    try:
        cls = EFFECTS[effect_id]
    except KeyError as err:
        raise ValueError(f"unknown effect {effect_id!r}; use one of {', '.join(EFFECTS)}") from err
    return cls(seed=seed, **(params or {}))


SPEED = Param("speed", "Curtain speed", "int", 40, 0, 100)


# ============================================================================ live
@register
class Fire(Effect):
    id = "fire"
    name = "Fire"
    icon = "mdi:fire"
    description = "Flickering flames rising from the bottom."
    params = [
        Param("scheme", "Colours", "choice", "fire", options=["fire", "blue", "green", "purple", "rainbow"]),
        Param("height", "Flame height", "int", 2, 1, 3),
    ]
    SCHEMES = {
        "fire": [RED, RED, ORANGE, ORANGE, AMBER, YELLOW, YELLOW, WHITE],
        "blue": [INDIGO, BLUE, BLUE, SKY, CYAN, CYAN, WHITE, WHITE],
        "green": [GREEN, GREEN, LIME, LIME, YELLOW, YELLOW, WHITE, WHITE],
        "purple": [MAGENTA, PURPLE, PURPLE, PINK, PINK, WHITE, WHITE, WHITE],
        "rainbow": [PURPLE, BLUE, CYAN, GREEN, YELLOW, ORANGE, RED, WHITE],
    }

    def setup(self) -> None:
        self.heat = [[0] * WIDTH for _ in range(HEIGHT)]
        self.colors = self.SCHEMES[self.p["scheme"]]

    def render(self) -> Frame:
        top = len(self.colors)
        cool = {1: 0.8, 2: 0.55, 3: 0.4}[self.p["height"]]
        for x in range(WIDTH):
            self.heat[HEIGHT - 1][x] = top if self.rng.random() < 0.82 else top - 2
        for y in range(HEIGHT - 1):
            for x in range(WIDTH):
                src = self.heat[y + 1][min(WIDTH - 1, max(0, x + self.rng.randint(-1, 1)))]
                drop = 1 if self.rng.random() < cool else 0
                if self.rng.random() < cool * 0.25:
                    drop += 1
                self.heat[y][x] = max(0, src - drop)
        frame = blank()
        for y in range(HEIGHT):
            for x in range(WIDTH):
                h = self.heat[y][x]
                if h > 0:
                    frame[y * WIDTH + x] = self.colors[min(top, h) - 1]
        return frame


@register
class Plasma(Effect):
    id = "plasma"
    name = "Plasma"
    icon = "mdi:blur"
    description = "Slowly flowing waves of colour over the whole curtain."
    params = [
        Param("palette", "Colours", "choice", "rainbow", options=["rainbow", "warm", "cool", "aurora", "party"]),
        Param("zoom", "Wave size", "int", 2, 1, 4),
        Param("flow", "Flow speed", "int", 2, 1, 5),
    ]
    RANGES = {"rainbow": (0, 180), "warm": (-25, 35), "cool": (85, 150), "aurora": (55, 150), "party": (120, 200)}

    def render(self) -> Frame:
        lo, hi = self.RANGES[self.p["palette"]]
        k = 0.55 / self.p["zoom"]
        t = self.t * 0.22 * self.p["flow"]
        frame = blank()
        for y in range(HEIGHT):
            for x in range(WIDTH):
                v = (
                    math.sin(x * k + t)
                    + math.sin(y * k * 1.3 - t * 0.8)
                    + math.sin((x + y) * k * 0.7 + t * 0.6)
                    + math.sin(math.hypot(x - 9.5 + 4 * math.sin(t * 0.3), y - 9.5) * k * 1.6 - t)
                )
                hue = lo + (v + 4) / 8 * (hi - lo)
                hue = int(round(hue / 6)) * 6  # coarser steps = fewer LEDs change per frame
                frame[y * WIDTH + x] = hue % 181 if hue >= 0 else 180 + hue
        return frame


@register
class Matrix(Effect):
    id = "matrix"
    name = "Code rain"
    icon = "mdi:matrix"
    description = "Falling streams of code with bright heads."
    params = [
        Param("color", "Colour", "color", "green"),
        Param("density", "Streams", "int", 3, 1, 5),
    ]

    def setup(self) -> None:
        self.drops: list[list[float]] = []  # x, y, length, speed
        self.color = one_color(self.p["color"], GREEN)

    def render(self) -> Frame:
        want = 3 + self.p["density"] * 2
        while len(self.drops) < want:
            self.drops.append([self.rng.randrange(WIDTH), -self.rng.randint(0, 12), self.rng.randint(4, 9), self.rng.choice([1, 1, 2])])
        frame = blank()
        alive = []
        for d in self.drops:
            x, y, length, speed = d
            for i in range(int(length)):
                put(frame, x, y - i, WHITE if i == 0 else self.color)
            d[1] += speed
            if d[1] - length < HEIGHT:
                alive.append(d)
        self.drops = alive
        return frame


@register
class Twinkle(Effect):
    id = "twinkle"
    name = "Twinkle"
    icon = "mdi:shimmer"
    description = "Lights sparkle on and off at random, like fairy lights."
    params = [
        Param("colors", "Colours", "palette", "christmas"),
        Param("density", "How many", "int", 3, 1, 6),
        Param("background", "Background", "choice", "off", options=["off", "red", "green", "blue", "purple", "white"]),
    ]

    def setup(self) -> None:
        self.colors = palette(self.p["colors"])
        bg = self.p["background"]
        self.bg = OFF if bg in (None, "", "off") else one_color(bg, OFF)
        self.lit: dict[int, list[int]] = {}

    def render(self) -> Frame:
        for i in list(self.lit):
            self.lit[i][1] -= 1
            if self.lit[i][1] <= 0:
                del self.lit[i]
        for _ in range(self.p["density"] * 3):
            i = self.rng.randrange(PIXELS)
            if i not in self.lit:
                self.lit[i] = [self.rng.choice(self.colors), self.rng.randint(2, 6)]
        frame = [self.bg] * PIXELS
        for i, (c, _) in self.lit.items():
            frame[i] = c
        return frame


@register
class Fireworks(Effect):
    id = "fireworks"
    name = "Fireworks"
    icon = "mdi:firework"
    description = "Rockets climb and burst into colourful sparks."
    params = [
        Param("colors", "Colours", "palette", "rainbow"),
        Param("rockets", "Rockets at once", "int", 2, 1, 4),
    ]

    def setup(self) -> None:
        self.colors = palette(self.p["colors"])
        self.rockets: list[list[float]] = []  # x, y, apex
        self.sparks: list[list[float]] = []  # x, y, vx, vy, life, color

    def render(self) -> Frame:
        if len(self.rockets) < self.p["rockets"] and self.rng.random() < 0.5:
            self.rockets.append([self.rng.randint(3, WIDTH - 4), HEIGHT - 1, self.rng.randint(3, 8)])
        frame = blank()
        flying = []
        for r in self.rockets:
            put(frame, r[0], r[1], WHITE)
            put(frame, r[0], r[1] + 1, AMBER)
            r[1] -= 2
            if r[1] <= r[2]:
                color = self.rng.choice(self.colors)
                n = self.rng.randint(14, 20)
                for k in range(n):
                    a = 2 * math.pi * k / n + self.rng.uniform(-0.15, 0.15)
                    sp = self.rng.uniform(1.0, 1.9)
                    self.sparks.append([r[0], r[2], math.cos(a) * sp, math.sin(a) * sp, self.rng.randint(5, 7), color])
            else:
                flying.append(r)
        self.rockets = flying
        alive = []
        for s in self.sparks:
            put(frame, s[0] - s[2] * 0.6, s[1] - s[3] * 0.6, s[5])
            put(frame, s[0], s[1], s[5] if s[4] > 1 else WHITE)
            s[0] += s[2]
            s[1] += s[3]
            s[2] *= 0.85
            s[3] = s[3] * 0.85 + 0.18
            s[4] -= 1
            if s[4] > 0:
                alive.append(s)
        self.sparks = alive
        return frame


@register
class Aurora(Effect):
    id = "aurora"
    name = "Aurora"
    icon = "mdi:weather-night"
    description = "Northern lights: soft bands of green, cyan and violet drifting across the sky."
    params = [
        Param("palette", "Colours", "choice", "aurora", options=["aurora", "cool", "warm", "rainbow"]),
        Param("stars", "Stars", "bool", True),
    ]

    def setup(self) -> None:
        self.colors = {
            "aurora": [GREEN, MINT, CYAN, SKY, PURPLE, MAGENTA],
            "cool": [CYAN, SKY, BLUE, INDIGO, PURPLE, MAGENTA],
            "warm": [YELLOW, AMBER, ORANGE, RED, PINK, MAGENTA],
            "rainbow": [RED, YELLOW, GREEN, CYAN, BLUE, PURPLE],
        }[self.p["palette"]]
        self.star_cells = [self.rng.randrange(PIXELS) for _ in range(9)]

    def render(self) -> Frame:
        t = self.t * 0.35
        frame = blank()
        if self.p["stars"]:
            for i in self.star_cells:
                if self.rng.random() < 0.85:
                    frame[i] = WHITE
        for band, (base, amp, k, sp) in enumerate(((7.0, 3.0, 0.42, 1.0), (11.0, 2.4, 0.31, -0.7))):
            for x in range(WIDTH):
                yc = base + amp * math.sin(x * k + t * sp) + 1.2 * math.sin(x * 0.9 - t * 0.6 + band)
                thick = 2.2 + 1.2 * math.sin(x * 0.5 + t * 0.8 + band * 2)
                for y in range(HEIGHT):
                    d = y - yc
                    if -thick <= d <= thick * 1.6:
                        idx = int((d + thick) / (thick * 2.6) * (len(self.colors) - 1) + band)
                        frame[y * WIDTH + x] = self.colors[max(0, min(len(self.colors) - 1, idx))]
        return frame


@register
class Ripple(Effect):
    id = "ripple"
    name = "Ripples"
    icon = "mdi:water-outline"
    description = "Rings spread out like drops falling into water."
    params = [Param("colors", "Colours", "palette", "cool"), Param("drops", "Drops", "int", 2, 1, 4)]

    def setup(self) -> None:
        self.colors = palette(self.p["colors"])
        self.rings: list[list[float]] = []  # cx, cy, r, color

    def render(self) -> Frame:
        if len(self.rings) < self.p["drops"] * 2 and self.rng.random() < 0.45:
            self.rings.append([self.rng.uniform(3, 16), self.rng.uniform(3, 16), 0.0, self.rng.choice(self.colors)])
        frame = blank()
        alive = []
        for ring in self.rings:
            cx, cy, r, c = ring
            for y in range(HEIGHT):
                for x in range(WIDTH):
                    if abs(math.hypot(x - cx, y - cy) - r) < 0.55:
                        frame[y * WIDTH + x] = c
            ring[2] += 1.3
            if ring[2] < 16:
                alive.append(ring)
        self.rings = alive
        return frame


@register
class Rainbow(Effect):
    id = "rainbow"
    name = "Rainbow"
    icon = "mdi:looks"
    description = "A rainbow that keeps shifting – every LED changes, so it updates about once a second."
    params = [
        Param("shape", "Shape", "choice", "diagonal", options=["diagonal", "horizontal", "vertical", "circle", "spiral"]),
        Param("flow", "Flow speed", "int", 2, 1, 5),
    ]

    def render(self) -> Frame:
        shape = self.p["shape"]
        shift = self.t * 6 * self.p["flow"]
        frame = blank()
        for y in range(HEIGHT):
            for x in range(WIDTH):
                if shape == "horizontal":
                    v = x * 9
                elif shape == "vertical":
                    v = y * 9
                elif shape == "circle":
                    v = math.hypot(x - 9.5, y - 9.5) * 13
                elif shape == "spiral":
                    v = (math.atan2(y - 9.5, x - 9.5) / math.pi + 1) * 90 + math.hypot(x - 9.5, y - 9.5) * 6
                else:
                    v = (x + y) * 4.5
                frame[y * WIDTH + x] = int(v + shift) % 180
        return frame


@register
class Life(Effect):
    id = "life"
    name = "Game of Life"
    icon = "mdi:grid"
    description = "Conway's cellular automaton; colour shows how old each cell is. Restarts when it settles."
    params = [Param("colors", "Colours", "choice", "cool", options=["cool", "warm", "rainbow", "aurora"])]

    def setup(self) -> None:
        self.age_colors = {
            "cool": [WHITE, CYAN, SKY, BLUE, INDIGO, PURPLE],
            "warm": [WHITE, YELLOW, AMBER, ORANGE, RED, PINK],
            "rainbow": [WHITE, YELLOW, GREEN, CYAN, BLUE, MAGENTA],
            "aurora": [WHITE, LIME, GREEN, MINT, CYAN, PURPLE],
        }[self.p["colors"]]
        self._seed()

    def _seed(self) -> None:
        self.age = [1 if self.rng.random() < 0.33 else 0 for _ in range(PIXELS)]
        self.history: list[tuple[int, ...]] = []

    def render(self) -> Frame:
        frame = blank()
        for i, a in enumerate(self.age):
            if a:
                frame[i] = self.age_colors[min(a, len(self.age_colors)) - 1]
        alive = [1 if a else 0 for a in self.age]
        nxt = [0] * PIXELS
        for y in range(HEIGHT):
            for x in range(WIDTH):
                n = 0
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dx or dy:
                            n += alive[((y + dy) % HEIGHT) * WIDTH + (x + dx) % WIDTH]
                i = y * WIDTH + x
                if alive[i] and n in (2, 3):
                    nxt[i] = self.age[i] + 1
                elif not alive[i] and n == 3:
                    nxt[i] = 1
        key = tuple(1 if a else 0 for a in nxt)
        if sum(key) < 6 or key in self.history:
            self._seed()
        else:
            self.age = nxt
            self.history = (self.history + [key])[-8:]
        return frame


@register
class Bounce(Effect):
    id = "bounce"
    name = "Bouncing balls"
    icon = "mdi:basketball"
    description = "Little balls bounce around and leave a short trail."
    params = [
        Param("colors", "Colours", "palette", "party"),
        Param("balls", "Balls", "int", 4, 1, 8),
        Param("trail", "Trails", "bool", True),
    ]

    def setup(self) -> None:
        colors = palette(self.p["colors"])
        self.balls = []
        for i in range(self.p["balls"]):
            a = self.rng.uniform(0, 2 * math.pi)
            sp = self.rng.uniform(0.9, 1.6)
            self.balls.append([self.rng.uniform(1, 18), self.rng.uniform(1, 18), math.cos(a) * sp, math.sin(a) * sp, colors[i % len(colors)], []])

    def render(self) -> Frame:
        frame = blank()
        for b in self.balls:
            if self.p["trail"]:
                for tx, ty in b[5]:
                    put(frame, tx, ty, b[4])
            # 2x2 ball
            for dx in (0, 1):
                for dy in (0, 1):
                    put(frame, b[0] + dx, b[1] + dy, WHITE if (dx, dy) == (0, 0) else b[4])
            b[5] = (b[5] + [(b[0], b[1])])[-3:]
            b[0] += b[2]
            b[1] += b[3]
            if b[0] < 0 or b[0] > WIDTH - 2:
                b[2] = -b[2]
                b[0] = max(0, min(WIDTH - 2, b[0]))
            if b[1] < 0 or b[1] > HEIGHT - 2:
                b[3] = -b[3]
                b[1] = max(0, min(HEIGHT - 2, b[1]))
        return frame


@register
class Snowfall(Effect):
    id = "snowfall"
    name = "Snowfall"
    icon = "mdi:weather-snowy-heavy"
    description = "Snowflakes drift down and pile up; when the drift gets deep it melts and starts again."
    params = [
        Param("density", "Snow", "int", 3, 1, 5),
        Param("color", "Snow colour", "color", "white"),
        Param("sky", "Sky", "choice", "off", options=["off", "blue", "indigo"]),
    ]

    def setup(self) -> None:
        self.flakes: list[list[float]] = []
        self.ground = [HEIGHT] * WIDTH  # first snow row per column
        self.color = one_color(self.p["color"], WHITE)
        self.sky = {"off": OFF, "blue": BLUE, "indigo": INDIGO}[self.p["sky"]]

    def render(self) -> Frame:
        for _ in range(self.p["density"]):
            if self.rng.random() < 0.6:
                self.flakes.append([self.rng.randrange(WIDTH), 0.0])
        frame = [self.sky] * PIXELS
        for x in range(WIDTH):
            for y in range(self.ground[x], HEIGHT):
                frame[y * WIDTH + x] = self.color
        alive = []
        for f in self.flakes:
            f[0] = min(WIDTH - 1, max(0, f[0] + self.rng.choice((-1, 0, 0, 1))))
            f[1] += 1
            x, y = int(f[0]), int(f[1])
            if y >= self.ground[x] - 1:
                self.ground[x] = max(0, self.ground[x] - 1)
                # Let piles slide so the drift stays smooth.
                for nx in (x - 1, x + 1):
                    if 0 <= nx < WIDTH and self.ground[nx] - self.ground[x] > 2:
                        self.ground[x] += 1
                        self.ground[nx] -= 1
                        break
            else:
                frame[y * WIDTH + x] = self.color
                alive.append(f)
        self.flakes = alive
        if min(self.ground) <= HEIGHT - 9:
            self.ground = [HEIGHT] * WIDTH
        return frame


@register
class Storm(Effect):
    id = "storm"
    name = "Rain storm"
    icon = "mdi:weather-lightning-rainy"
    description = "Slanted rain with the odd lightning bolt."
    params = [Param("rain", "Rain", "int", 3, 1, 5), Param("lightning", "Lightning", "bool", True)]

    def setup(self) -> None:
        self.drops: list[list[int]] = []

    def render(self) -> Frame:
        frame = blank()
        for _ in range(self.p["rain"] + 1):
            self.drops.append([self.rng.randrange(-4, WIDTH), 0])
        alive = []
        for d in self.drops:
            put(frame, d[0], d[1], SKY)
            put(frame, d[0] - 1, d[1] - 1, BLUE)
            d[0] += 1
            d[1] += 2
            if d[1] < HEIGHT + 1:
                alive.append(d)
        self.drops = alive
        if self.p["lightning"] and self.rng.random() < 0.09:
            x = self.rng.randint(4, 15)
            for y in range(0, 15):
                put(frame, x, y, WHITE if y % 4 else YELLOW)
                x += self.rng.choice((-1, 0, 1))
        return frame


@register
class Radar(Effect):
    id = "radar"
    name = "Radar"
    icon = "mdi:radar"
    description = "A sweeping radar beam with blips."
    params = [Param("color", "Colour", "color", "green")]

    def setup(self) -> None:
        self.color = one_color(self.p["color"], GREEN)
        self.blips = [(self.rng.uniform(2, 9), self.rng.uniform(0, 2 * math.pi)) for _ in range(4)]

    def render(self) -> Frame:
        frame = blank()
        cx = cy = 9.5
        a = self.t * 0.45
        for y in range(HEIGHT):
            for x in range(WIDTH):
                r = math.hypot(x - cx, y - cy)
                if 9.0 < r < 10.2:
                    frame[y * WIDTH + x] = self.color
        for k, col in ((0.0, WHITE), (0.18, self.color), (0.36, self.color)):
            ang = a - k
            for s in range(1, 10):
                put(frame, cx + math.cos(ang) * s, cy + math.sin(ang) * s, col)
        for r, ang in self.blips:
            diff = (a - ang) % (2 * math.pi)
            if diff < 1.6:
                put(frame, cx + math.cos(ang) * r, cy + math.sin(ang) * r, RED)
        return frame


HEART = [".#.#.", "#####", "#####", ".###.", "..#.."]


@register
class Hearts(Effect):
    id = "hearts"
    name = "Floating hearts"
    icon = "mdi:heart-multiple"
    description = "Little hearts float up the curtain."
    params = [Param("colors", "Colours", "palette", "warm"), Param("count", "Hearts", "int", 3, 1, 5)]

    def setup(self) -> None:
        self.colors = palette(self.p["colors"])
        self.hearts: list[list[float]] = []

    def render(self) -> Frame:
        if len(self.hearts) < self.p["count"] and self.rng.random() < 0.4:
            self.hearts.append([self.rng.randint(0, WIDTH - 5), HEIGHT, self.rng.choice(self.colors), self.rng.uniform(0, 6)])
        frame = blank()
        alive = []
        for h in self.hearts:
            x0 = h[0] + round(math.sin(h[3] + self.t * 0.6))
            for dy, row in enumerate(HEART):
                for dx, ch in enumerate(row):
                    if ch == "#":
                        put(frame, x0 + dx, h[1] + dy, h[2])
            h[1] -= 1
            if h[1] > -5:
                alive.append(h)
        self.hearts = alive
        return frame


@register
class Warp(Effect):
    id = "warp"
    name = "Warp stars"
    icon = "mdi:star-shooting"
    description = "Flying through space – stars stream out from the centre."
    params = [Param("colors", "Colours", "palette", "ice"), Param("stars", "Stars", "int", 3, 1, 5)]

    def setup(self) -> None:
        self.colors = palette(self.p["colors"])
        self.stars: list[list[float]] = []

    def render(self) -> Frame:
        while len(self.stars) < 6 + self.p["stars"] * 4:
            a = self.rng.uniform(0, 2 * math.pi)
            self.stars.append([a, self.rng.uniform(0.5, 3.0), self.rng.choice(self.colors)])
        frame = blank()
        alive = []
        for s in self.stars:
            x = 9.5 + math.cos(s[0]) * s[1]
            y = 9.5 + math.sin(s[0]) * s[1]
            put(frame, x, y, s[2])
            if s[1] > 4:
                put(frame, 9.5 + math.cos(s[0]) * (s[1] - 1.2), 9.5 + math.sin(s[0]) * (s[1] - 1.2), s[2])
            s[1] *= 1.35
            if s[1] < 15:
                alive.append(s)
        self.stars = alive
        return frame


@register
class Lava(Effect):
    id = "lava"
    name = "Lava lamp"
    icon = "mdi:lava-lamp"
    description = "Blobs of colour slowly merge and split."
    params = [Param("palette", "Colours", "choice", "warm", options=["warm", "cool", "party", "aurora"]), Param("blobs", "Blobs", "int", 4, 2, 6)]

    def setup(self) -> None:
        self.colors = {
            "warm": [RED, ORANGE, YELLOW],
            "cool": [BLUE, CYAN, WHITE],
            "party": [PURPLE, MAGENTA, PINK],
            "aurora": [GREEN, MINT, CYAN],
        }[self.p["palette"]]
        self.blobs = [
            [self.rng.uniform(3, 16), self.rng.uniform(3, 16), self.rng.uniform(-0.5, 0.5), self.rng.uniform(-0.6, 0.6), self.rng.uniform(2.2, 3.4)]
            for _ in range(self.p["blobs"])
        ]

    def render(self) -> Frame:
        frame = blank()
        for y in range(HEIGHT):
            for x in range(WIDTH):
                v = sum(b[4] ** 2 / ((x - b[0]) ** 2 + (y - b[1]) ** 2 + 0.5) for b in self.blobs)
                if v > 2.6:
                    frame[y * WIDTH + x] = self.colors[2]
                elif v > 1.5:
                    frame[y * WIDTH + x] = self.colors[1]
                elif v > 0.95:
                    frame[y * WIDTH + x] = self.colors[0]
        for b in self.blobs:
            b[0] += b[2]
            b[1] += b[3]
            if not 1 < b[0] < 18:
                b[2] = -b[2]
            if not 1 < b[1] < 18:
                b[3] = -b[3]
        return frame


@register
class Equalizer(Effect):
    id = "equalizer"
    name = "Equalizer"
    icon = "mdi:equalizer"
    description = "Dancing music bars, green to red."
    params = [Param("style", "Colours", "choice", "classic", options=["classic", "rainbow", "ice"])]

    def setup(self) -> None:
        self.levels = [self.rng.randint(3, 12) for _ in range(10)]

    def render(self) -> Frame:
        frame = blank()
        style = self.p["style"]
        for i in range(10):
            target = int(self.rng.triangular(1, HEIGHT, 7))
            self.levels[i] = max(1, min(HEIGHT, self.levels[i] + max(-4, min(4, target - self.levels[i]))))
            for k in range(self.levels[i]):
                y = HEIGHT - 1 - k
                if style == "rainbow":
                    c = (i * 18) % 180
                elif style == "ice":
                    c = WHITE if k >= self.levels[i] - 1 else (CYAN if k > 9 else BLUE)
                else:
                    c = GREEN if k < 10 else (YELLOW if k < 15 else RED)
                for dx in (0, 1):
                    put(frame, i * 2 + dx, y, c)
        return frame


# ======================================================================= wow pack
def _line(frame: Frame, x0: float, y0: float, x1: float, y1: float, color: int) -> None:
    n = int(max(abs(x1 - x0), abs(y1 - y0), 1) * 1.2) + 1
    for k in range(n + 1):
        put(frame, x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, color)


def _flag_pixel(name: str, x: int, y: int) -> int:
    """One pixel of a 20x20 flag (colours the curtain can show; black = off)."""
    if name == "eu":
        return BLUE
    if name == "poland":
        return WHITE if y < 10 else RED
    if name == "ukraine":
        return SKY if y < 10 else YELLOW
    if name == "germany":
        return OFF if y < 7 else RED if y < 14 else AMBER
    if name == "france":
        return BLUE if x < 7 else WHITE if x < 13 else RED
    if name == "italy":
        return GREEN if x < 7 else WHITE if x < 13 else RED
    if name == "sweden":
        return YELLOW if 6 <= x <= 8 or 8 <= y <= 11 else BLUE
    if name == "norway":
        if 6 <= x <= 7 or 9 <= y <= 10:
            return BLUE
        if 5 <= x <= 8 or 8 <= y <= 11:
            return WHITE
        return RED
    if name == "uk":
        if 8 <= x <= 11 or 8 <= y <= 11:
            return RED if (9 <= x <= 10 or 9 <= y <= 10) else WHITE
        if abs(x - y) <= 1 or abs(x + y - 19) <= 1:
            return RED if (x == y or x + y == 19) else WHITE
        return BLUE
    if name == "usa":
        if x < 9 and y < 9:
            return WHITE if (x % 2 == 1 and y % 2 == 1) else BLUE
        return RED if (y // 2) % 2 == 0 else WHITE
    if name == "rainbow":
        return [RED, ORANGE, YELLOW, GREEN, BLUE, PURPLE][min(5, y * 6 // HEIGHT)]
    return WHITE


FLAGS = ["eu", "poland", "ukraine", "germany", "france", "italy", "sweden", "norway", "uk", "usa", "rainbow"]


@register
class Flag(Effect):
    id = "flag"
    name = "Waving flag"
    icon = "mdi:flag-variant"
    description = "A flag rippling in the wind. The EU flag's ring of stars slowly turns."
    params = [
        Param("flag", "Flag", "choice", "eu", options=FLAGS),
        Param("wave", "Wind", "int", 2, 0, 3),
    ]

    def setup(self) -> None:
        name = self.p["flag"]
        self.base = [_flag_pixel(name, x, y) for y in range(HEIGHT) for x in range(WIDTH)]

    def render(self) -> Frame:
        base = list(self.base)
        if self.p["flag"] == "eu":
            a0 = self.t * 0.12
            for k in range(12):
                a = a0 + k * math.pi / 6
                put(base, 9.5 + math.cos(a) * 6.3, 9.5 + math.sin(a) * 6.3, YELLOW)
        amp = self.p["wave"]
        if not amp:
            return base
        frame = blank()
        for x in range(WIDTH):
            # Waves travel left to right; the pole side (x=0) barely moves.
            off = round(amp * (0.35 + 0.65 * x / (WIDTH - 1)) * math.sin(x * 0.42 - self.t * 0.9))
            for y in range(HEIGHT):
                sy = y - off
                if 0 <= sy < HEIGHT:
                    frame[y * WIDTH + x] = base[sy * WIDTH + x]
        return frame


@register
class Cube(Effect):
    id = "cube"
    name = "Spinning cube"
    icon = "mdi:cube-outline"
    description = "A glowing 3D wireframe cube tumbling in space."
    params = [Param("color", "Colours", "palette", "cool"), Param("size", "Size", "int", 2, 1, 3)]

    def setup(self) -> None:
        self.colors = palette(self.p["color"])
        self.pts = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        self.edges = [(i, j) for i in range(8) for j in range(i + 1, 8) if sum(a != b for a, b in zip(self.pts[i], self.pts[j])) == 1]

    def render(self) -> Frame:
        frame = blank()
        ax, ay = self.t * 0.13, self.t * 0.2
        s = 3.6 + self.p["size"] * 1.2
        proj = []
        for x, y, z in self.pts:
            y, z = y * math.cos(ax) - z * math.sin(ax), y * math.sin(ax) + z * math.cos(ax)
            x, z = x * math.cos(ay) + z * math.sin(ay), -x * math.sin(ay) + z * math.cos(ay)
            f = 4.2 / (4.2 + z)
            proj.append((9.5 + x * s * f, 9.5 + y * s * f, z))
        # Far edges first so near ones are drawn on top.
        order = sorted(range(len(self.edges)), key=lambda n: -(proj[self.edges[n][0]][2] + proj[self.edges[n][1]][2]))
        for n in order:
            i, j = self.edges[n]
            c = self.colors[(n // 4 + self.t // 12) % len(self.colors)]
            _line(frame, proj[i][0], proj[i][1], proj[j][0], proj[j][1], c)
        return frame


@register
class Kaleidoscope(Effect):
    id = "kaleidoscope"
    name = "Kaleidoscope"
    icon = "mdi:flare"
    description = "Mirror-symmetric patterns that keep folding into new shapes."
    params = [Param("colors", "Colours", "palette", "party"), Param("pieces", "Pieces", "int", 5, 3, 8)]

    def setup(self) -> None:
        self.colors = palette(self.p["colors"])
        self.bits = [
            [self.rng.uniform(0, 9.5), self.rng.uniform(0, 9.5), self.rng.uniform(-0.6, 0.6), self.rng.uniform(-0.6, 0.6), self.rng.choice(self.colors)]
            for _ in range(self.p["pieces"])
        ]

    def render(self) -> Frame:
        frame = blank()
        for b in self.bits:
            b[0] += b[2]
            b[1] += b[3]
            for i, lim in ((0, 9.5), (1, 9.5)):
                if not 0 <= b[i] <= lim:
                    b[i + 2] = -b[i + 2]
                    b[i] = max(0.0, min(lim, b[i]))
            if self.rng.random() < 0.03:
                b[4] = self.rng.choice(self.colors)
            for dx, dy in ((0, 0), (1, 0), (0, 1)):
                x, y = int(b[0]) + dx, int(b[1]) + dy
                if x > 9 or y > 9:
                    continue
                for px, py in ((x, y), (y, x)):
                    for mx, my in ((px, py), (19 - px, py), (px, 19 - py), (19 - px, 19 - py)):
                        frame[my * WIDTH + mx] = b[4]
        return frame


@register
class Meteors(Effect):
    id = "meteors"
    name = "Meteor shower"
    icon = "mdi:meteor"
    description = "Shooting stars streak diagonally across a starry sky."
    params = [Param("color", "Colours", "palette", "ice"), Param("count", "Meteors", "int", 3, 1, 6), Param("stars", "Stars", "bool", True)]

    def setup(self) -> None:
        self.colors = palette(self.p["color"])
        self.stars = [self.rng.randrange(PIXELS) for _ in range(14)] if self.p["stars"] else []
        self.m: list[list[float]] = []

    def render(self) -> Frame:
        frame = blank()
        for i in self.stars:
            if self.rng.random() > 0.08:
                frame[i] = WHITE if i % 3 else SKY
        if len(self.m) < self.p["count"] and self.rng.random() < 0.35:
            self.m.append([self.rng.uniform(-6, 18), -1.0, self.rng.uniform(1.2, 2.0), self.rng.choice(self.colors)])
        alive = []
        for m in self.m:
            for k in range(5):
                put(frame, m[0] - k * 0.8, m[1] - k * 0.8, WHITE if k == 0 else m[3])
            m[0] += m[2]
            m[1] += m[2]
            if m[1] - 4 < HEIGHT and m[0] - 4 < WIDTH:
                alive.append(m)
        self.m = alive
        return frame


@register
class Helix(Effect):
    id = "helix"
    name = "DNA helix"
    icon = "mdi:dna"
    description = "A double helix twisting upward, with rungs between the strands."
    params = [Param("colors", "Colours", "choice", "classic", options=["classic", "rainbow", "ice"])]

    def render(self) -> Frame:
        frame = blank()
        style = self.p["colors"]
        a_col, b_col = {"classic": (CYAN, MAGENTA), "ice": (WHITE, SKY)}.get(style, (RED, BLUE))
        for y in range(HEIGHT):
            ph = y * 0.5 + self.t * 0.25
            xa = 9.5 + 6.5 * math.sin(ph)
            xb = 9.5 - 6.5 * math.sin(ph)
            front_a = math.cos(ph) > 0
            if (y + self.t) % 4 == 0 and abs(xa - xb) > 2:
                rung = PALETTES["rainbow"][(y + self.t) % 10] if style == "rainbow" else INDIGO if style != "ice" else BLUE
                lo, hi = sorted((xa, xb))
                for x in range(int(round(lo)) + 1, int(round(hi))):
                    frame[y * WIDTH + x] = rung
            ca = PALETTES["rainbow"][y % 10] if style == "rainbow" else a_col
            cb = PALETTES["rainbow"][(y + 5) % 10] if style == "rainbow" else b_col
            # Draw the back strand first.
            for x, c in ((xb, cb), (xa, ca)) if front_a else ((xa, ca), (xb, cb)):
                put(frame, x, y, c)
        return frame


@register
class Galaxy(Effect):
    id = "galaxy"
    name = "Spiral galaxy"
    icon = "mdi:creation"
    description = "A two-armed galaxy slowly turning around its bright core."
    params = [Param("colors", "Colours", "palette", "cool")]

    def setup(self) -> None:
        self.colors = palette(self.p["colors"])
        self.stars = []
        for arm in (0, math.pi):
            for k in range(40):
                r = 1.6 + k * 0.21
                self.stars.append((r, arm + r * 0.62 + self.rng.gauss(0, 0.1), self.colors[k * len(self.colors) // 40]))
        for _ in range(8):
            self.stars.append((self.rng.uniform(5, 11), self.rng.uniform(0, 2 * math.pi), WHITE))

    def render(self) -> Frame:
        frame = blank()
        rot = self.t * 0.09
        for r, a, c in self.stars:
            ang = a + rot
            put(frame, 9.5 + math.cos(ang) * r, 9.5 + math.sin(ang) * r * 0.85, c)
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            frame[(9 + dy) * WIDTH + 9 + dx] = WHITE
        for x, y in ((8, 9), (11, 10), (9, 8), (10, 11)):
            frame[y * WIDTH + x] = YELLOW
        return frame


@register
class Ocean(Effect):
    id = "ocean"
    name = "Ocean waves"
    icon = "mdi:waves"
    description = "Rolling sea with white crests under a sky – or a sunset."
    params = [Param("sky", "Sky", "choice", "sunset", options=["sunset", "night", "off"]), Param("waves", "Waves", "int", 2, 1, 3)]

    def render(self) -> Frame:
        frame = blank()
        sky = self.p["sky"]
        amp = 0.6 + self.p["waves"] * 0.55
        sun_y = 6
        for x in range(WIDTH):
            h = 11 + amp * math.sin(x * 0.5 - self.t * 0.6) + 0.6 * math.sin(x * 1.3 + self.t * 0.9)
            top = int(round(h))
            for y in range(HEIGHT):
                i = y * WIDTH + x
                if y < top:
                    if sky == "sunset":
                        if math.hypot(x - 13, y - sun_y) < 3.2:
                            frame[i] = YELLOW if math.hypot(x - 13, y - sun_y) < 2 else ORANGE
                        elif y >= top - 2:
                            frame[i] = OFF
                        else:
                            frame[i] = [PURPLE, MAGENTA, PINK, RED, ORANGE, AMBER, AMBER, AMBER, AMBER, AMBER, AMBER, AMBER][min(11, y)] if y < 9 else OFF
                    elif sky == "night" and (x * 7 + y * 13) % 23 == 0:
                        frame[i] = WHITE
                elif y == top:
                    frame[i] = WHITE
                elif y == top + 1:
                    frame[i] = CYAN
                else:
                    frame[i] = BLUE if (y + x + self.t // 3) % 7 else SKY
        return frame


@register
class Orbits(Effect):
    id = "orbits"
    name = "Solar system"
    icon = "mdi:orbit"
    description = "Planets circling the sun on their own orbits."
    params = [Param("rings", "Show orbits", "bool", False)]

    PLANETS = ((3.2, 0.30, CYAN, 0), (5.4, 0.19, RED, 1), (7.4, 0.12, GREEN, 0), (9.4, 0.08, AMBER, 1))

    def render(self) -> Frame:
        frame = blank()
        if self.p["rings"]:
            for y in range(HEIGHT):
                for x in range(WIDTH):
                    r = math.hypot(x - 9.5, y - 9.5)
                    if any(abs(r - p[0]) < 0.35 for p in self.PLANETS) and (x + y) % 2 == 0:
                        frame[y * WIDTH + x] = INDIGO
        for y in range(8, 12):
            for x in range(8, 12):
                if math.hypot(x - 9.5, y - 9.5) < 2:
                    frame[y * WIDTH + x] = YELLOW if math.hypot(x - 9.5, y - 9.5) < 1 else ORANGE
        for r, speed, c, big in self.PLANETS:
            a = self.t * speed + r
            px, py = 9.5 + math.cos(a) * r, 9.5 + math.sin(a) * r
            put(frame, px, py, c)
            if big:
                put(frame, px + 1, py, c)
                put(frame, px, py + 1, c)
                put(frame, px + 1, py + 1, c)
        return frame


@register
class Heartbeat(Effect):
    id = "heartbeat"
    name = "Heartbeat monitor"
    icon = "mdi:heart-pulse"
    description = "A hospital-monitor line drawing heartbeats across the curtain."
    params = [Param("color", "Colour", "color", "lime"), Param("heart", "Beating heart", "bool", True)]

    BEAT = [0, 0, 0, 0, 1, 0, -1, 7, -5, 0, 0, 1, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0]

    def setup(self) -> None:
        self.color = one_color(self.p["color"], LIME)
        self.trace = [None] * WIDTH

    def render(self) -> Frame:
        frame = blank()
        head = self.t % WIDTH
        self.trace[head] = self.BEAT[self.t % len(self.BEAT)]
        base = 13
        prev = None
        for x in range(WIDTH):
            v = self.trace[x]
            if v is None or x in ((head + 1) % WIDTH, (head + 2) % WIDTH):
                prev = None
                continue
            y = base - v
            c = WHITE if x == head else self.color
            if prev is not None and abs(prev - y) > 1:
                for yy in range(min(prev, y), max(prev, y) + 1):
                    put(frame, x, yy, c)
            put(frame, x, y, c)
            prev = y
        if self.p["heart"]:
            big = self.t % len(self.BEAT) in (7, 8, 9)
            rows = BIG_HEART_SMALL if big else HEART
            ox = 1 if big else 2
            for dy, row in enumerate(rows):
                for dx, ch in enumerate(row):
                    if ch == "#":
                        put(frame, ox + dx, 1 + dy, RED)
        return frame


BIG_HEART_SMALL = [".##.##.", "#######", "#######", ".#####.", "..###..", "...#..."]


@register
class Aquarium(Effect):
    id = "aquarium"
    name = "Aquarium"
    icon = "mdi:fish"
    description = "Little fish swim past swaying seaweed while bubbles rise."
    params = [Param("fish", "Fish", "int", 3, 1, 5), Param("water", "Water", "choice", "off", options=["off", "blue", "indigo"])]

    FISH = [".###.#", "######", ".###.#"]

    def setup(self) -> None:
        self.fish = [self._new_fish(start=True) for _ in range(self.p["fish"])]
        self.bubbles: list[list[float]] = []

    def _new_fish(self, start: bool = False) -> list:
        right = self.rng.random() < 0.5
        x = self.rng.uniform(-4, 18) if start else (-6 if right else WIDTH)
        return [x, self.rng.randint(1, 13), 1 if right else -1, self.rng.choice([ORANGE, YELLOW, RED, PINK, CYAN, LIME]), self.rng.uniform(0.5, 1.0)]

    def render(self) -> Frame:
        water = {"blue": BLUE, "indigo": INDIGO}.get(self.p["water"], OFF)
        frame = [water] * PIXELS
        for x in range(WIDTH):
            frame[19 * WIDTH + x] = AMBER
        for sx, h in ((2, 6), (6, 4), (14, 7), (17, 5)):
            for k in range(h):
                put(frame, sx + round(math.sin(self.t * 0.4 + k * 0.6 + sx) * 0.6 * (k / h)), 18 - k, GREEN)
        if self.rng.random() < 0.25:
            self.bubbles.append([self.rng.choice([3, 9, 15]), 18.0])
        alive = []
        for b in self.bubbles:
            put(frame, b[0] + round(math.sin(b[1])), b[1], WHITE if water == OFF else CYAN)
            b[1] -= 1
            if b[1] >= 0:
                alive.append(b)
        self.bubbles = alive
        for i, f in enumerate(self.fish):
            f[0] += f[2] * f[4]
            x0 = round(f[0])
            for dy, row in enumerate(self.FISH):
                for dx, ch in enumerate(row if f[2] < 0 else row[::-1]):
                    if ch == "#":
                        put(frame, x0 + dx, f[1] + dy, f[3])
            eye = x0 + (1 if f[2] < 0 else 4)
            put(frame, eye, f[1] + 1, WHITE)
            if (f[2] > 0 and f[0] > WIDTH + 1) or (f[2] < 0 and f[0] < -7):
                self.fish[i] = self._new_fish()
        return frame


# ========================================================================== smooth
class Smooth(Effect):
    kind = "smooth"

    def render(self) -> Frame:
        if not hasattr(self, "_picture"):
            self._picture = self.picture()
        return list(self._picture)

    def picture(self) -> Frame:
        raise NotImplementedError


@register
class SnowDrift(Smooth):
    id = "snow_drift"
    name = "Gentle snow"
    icon = "mdi:snowflake"
    description = "Snowflakes glide down smoothly – the curtain moves them itself."
    movement = "loop_down"
    params = [Param("color", "Colour", "palette", "white"), Param("density", "Snow", "int", 3, 1, 6), SPEED]

    def picture(self) -> Frame:
        colors = palette(self.p["color"])
        frame = blank()
        for x in range(WIDTH):
            for _ in range(self.p["density"] // 2 + (1 if self.rng.random() < (self.p["density"] % 2) / 2 + 0.3 else 0)):
                frame[self.rng.randrange(HEIGHT) * WIDTH + x] = self.rng.choice(colors)
        return frame


@register
class RainDrift(Smooth):
    id = "rain_drift"
    name = "Gentle rain"
    icon = "mdi:weather-pouring"
    description = "Streaks of rain falling smoothly."
    movement = "loop_down"
    params = [Param("color", "Colour", "palette", "ice"), Param("density", "Rain", "int", 3, 1, 6), SPEED]

    def picture(self) -> Frame:
        colors = palette(self.p["color"])
        frame = blank()
        for x in range(WIDTH):
            if self.rng.random() < 0.35 + self.p["density"] * 0.1:
                y0 = self.rng.randrange(HEIGHT)
                c = self.rng.choice(colors)
                for k in range(self.rng.randint(2, 4)):
                    frame[((y0 + k) % HEIGHT) * WIDTH + x] = c
        return frame


@register
class StarDrift(Smooth):
    id = "star_drift"
    name = "Passing stars"
    icon = "mdi:star-four-points"
    description = "A starry sky sliding slowly sideways."
    movement = "loop_left"
    params = [Param("color", "Colours", "palette", "ice"), Param("density", "Stars", "int", 3, 1, 6), SPEED]

    def picture(self) -> Frame:
        colors = palette(self.p["color"])
        frame = blank()
        for _ in range(12 + self.p["density"] * 6):
            frame[self.rng.randrange(PIXELS)] = self.rng.choice(colors)
        return frame


@register
class RainbowScroll(Smooth):
    id = "rainbow_scroll"
    name = "Rainbow river"
    icon = "mdi:looks"
    description = "Rainbow stripes flowing smoothly."
    movement = "loop_left"
    params = [Param("direction", "Direction", "choice", "left", options=["left", "right", "up", "down"]), SPEED]

    def setup(self) -> None:
        self.movement = "loop_" + self.p["direction"]

    def picture(self) -> Frame:
        vertical = self.p["direction"] in ("left", "right")
        return [int(((x if vertical else y) * 9)) % 180 for y in range(HEIGHT) for x in range(WIDTH)]


@register
class Bubbles(Smooth):
    id = "bubbles"
    name = "Bubbles"
    icon = "mdi:chart-bubble"
    description = "Bubbles rising smoothly."
    movement = "loop_up"
    params = [Param("color", "Colours", "palette", "cool"), Param("count", "Bubbles", "int", 4, 2, 7), SPEED]

    def picture(self) -> Frame:
        colors = palette(self.p["color"])
        frame = blank()
        for _ in range(self.p["count"]):
            cx, cy, r = self.rng.randrange(WIDTH), self.rng.randrange(HEIGHT), self.rng.choice((1, 1.5, 2))
            c = self.rng.choice(colors)
            for y in range(HEIGHT):
                for x in range(WIDTH):
                    dx = min(abs(x - cx), WIDTH - abs(x - cx))
                    dy = min(abs(y - cy), HEIGHT - abs(y - cy))
                    if abs(math.hypot(dx, dy) - r) < 0.5:
                        frame[y * WIDTH + x] = c
        return frame


@register
class Confetti(Smooth):
    id = "confetti"
    name = "Party blink"
    icon = "mdi:party-popper"
    description = "Colourful confetti blinking – the curtain does the blinking."
    movement = "blink"
    params = [Param("color", "Colours", "palette", "party"), Param("density", "Confetti", "int", 3, 1, 6), SPEED]

    def picture(self) -> Frame:
        colors = palette(self.p["color"])
        frame = blank()
        for _ in range(30 + self.p["density"] * 20):
            frame[self.rng.randrange(PIXELS)] = self.rng.choice(colors)
        return frame


@register
class Glow(Smooth):
    id = "glow"
    name = "Breathing glow"
    icon = "mdi:lightbulb-on-outline"
    description = "The whole curtain in one colour (or a gradient), gently breathing."
    movement = "breathe"
    params = [Param("color", "Colours", "palette", "warm"), Param("pattern", "Pattern", "choice", "gradient", options=["solid", "gradient", "stripes", "dots"]), SPEED]

    def picture(self) -> Frame:
        colors = palette(self.p["color"])
        pat = self.p["pattern"]
        frame = blank()
        for y in range(HEIGHT):
            for x in range(WIDTH):
                if pat == "solid":
                    c = colors[0]
                elif pat == "gradient":
                    c = colors[min(len(colors) - 1, y * len(colors) // HEIGHT)]
                elif pat == "stripes":
                    c = colors[(x // 2) % len(colors)]
                else:
                    c = colors[(x + y) % len(colors)] if (x + y) % 2 == 0 else OFF
                frame[y * WIDTH + x] = c
        return frame


def effect_list() -> list[dict[str, Any]]:
    return [cls.describe() for cls in EFFECTS.values()]


ROLL = {
    "loop_left": (1, 0),
    "loop_right": (-1, 0),
    "loop_up": (0, 1),
    "loop_down": (0, -1),
}


def simulate_movement(pic: Frame, movement: str) -> list[Frame]:
    """Frames that imitate the curtain's own native movement of one picture."""
    if movement in ROLL:
        dx, dy = ROLL[movement]
        return [
            [pic[((y + dy * k) % HEIGHT) * WIDTH + (x + dx * k) % WIDTH] for y in range(HEIGHT) for x in range(WIDTH)]
            for k in range(WIDTH)
        ]
    if movement in ("up", "down", "left", "right"):
        # Slides in once and stays.
        dx, dy = {"left": (1, 0), "right": (-1, 0), "up": (0, 1), "down": (0, -1)}[movement]
        out = []
        for k in range(WIDTH, -1, -1):
            out.append(
                [
                    pic[(y + dy * k) * WIDTH + x + dx * k]
                    if 0 <= x + dx * k < WIDTH and 0 <= y + dy * k < HEIGHT
                    else OFF
                    for y in range(HEIGHT)
                    for x in range(WIDTH)
                ]
            )
        return out
    if movement == "blink":
        return [pic, blank()] * 4
    return [pic]


def preview_frames(effect: Effect, count: int = 30) -> list[Frame]:
    """Frames for the page preview; smooth effects are simulated by rolling the picture."""
    if effect.kind != "smooth":
        return [effect.next() for _ in range(count)]
    return simulate_movement(effect.next(), effect.movement)
