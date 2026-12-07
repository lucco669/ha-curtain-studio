"""7x7 pixel icons for clocks and Home screens.

One character per pixel: '.' off, '#' the tint (the value's colour), letters fixed colours.
"""

from __future__ import annotations

from .const import HEIGHT, OFF, WHITE, WIDTH

LETTERS = {
    "W": WHITE, "R": 0, "O": 15, "A": 20, "Y": 30, "L": 45, "G": 60, "M": 75, "C": 90, "S": 100,
    "B": 120, "I": 135, "P": 140, "K": 165,
}

ICONS: dict[str, list[str]] = {
    "sun": ["...Y...", ".Y...Y.", "..YYY..", "Y.YYY.Y", "..YYY..", ".Y...Y.", "...Y..."],
    "moon": ["..YYY..", ".YY....", "YY.....", "YY.....", "YY.....", ".YY....", "..YYY.."],
    "partly": ["Y.Y....", ".YY....", "YYYWW..", ".YWWWW.", "WWWWWWW", "WWWWWWW", "......."],
    "cloud": [".......", ".......", "..WW...", ".WWWWW.", "WWWWWWW", ".WWWWW.", "......."],
    "rain": ["..WW...", ".WWWWW.", "WWWWWWW", ".WWWWW.", ".......", ".C.C.C.", "C.C.C.."],
    "pouring": ["..WW...", ".WWWWW.", "WWWWWWW", ".......", "B.B.B.B", ".B.B.B.", "B.B.B.B"],
    "snow": ["..WW...", ".WWWWW.", "WWWWWWW", ".......", ".W.W.W.", ".......", "W.W.W.W"],
    "storm": ["..WW...", ".WWWWW.", "WWWWWWW", "...Y...", "..YY...", "...YY..", "...Y..."],
    "fog": [".......", "WWWWWW.", ".......", ".WWWWWW", ".......", "WWWWWW.", "......."],
    "wind": ["....WW.", "WWWW..W", "......W", "WWWWWW.", ".......", "WWWW...", "....W.."],
    "snowflake": ["...W...", ".W.W.W.", "..WWW..", "WWWWWWW", "..WWW..", ".W.W.W.", "...W..."],
    "thermometer": ["...W...", "..W.W..", "..W#W..", "..W#W..", ".W###W.", ".W###W.", "..WWW.."],
    "drop": ["...#...", "..###..", ".#####.", ".#####.", "#######", ".#####.", "..###.."],
    "bolt": ["...YY..", "..YY...", ".YY....", "YYYYYY.", "...YY..", "..YY...", ".Y....."],
    "solar": [".Y.Y.Y.", "..YYY..", "SSSSSSS", "SBSBSBS", "SSSSSSS", "SBSBSBS", "..W.W.."],
    "home": ["...#...", "..#.#..", ".#...#.", "#######", ".#...#.", ".#.A.#.", ".#.A.#."],
    "battery": ["..WWW..", ".W...W.", ".W...W.", ".W...W.", ".W...W.", ".W...W.", ".WWWWW."],
    "door": [".WWWWW.", ".W...W.", ".W...W.", ".W..YW.", ".W...W.", ".W...W.", ".WWWWW."],
    "door_open": ["WWWWW..", "W...WA.", "W...WAA", "W...WAA", "W...WAA", "W...WA.", "WWWWW.."],
    "window": ["WWWWWWW", "W..W..W", "W..W..W", "WWWWWWW", "W..W..W", "W..W..W", "WWWWWWW"],
    "window_open": ["WWWWWWW", "WSSWSSW", "WSSWSSW", "WWWWWWW", "WSSWSSW", "WSSWSSW", "WWWWWWW"],
    "person": ["...#...", "..###..", "...#...", ".#####.", "...#...", "..#.#..", ".#...#."],
    "leaf": [".....GG", "...GGGG", "..GGGG.", ".GGGG..", ".GGG...", ".G.....", "G......"],
    "bulb": ["..YYY..", ".YYYYY.", ".YYYYY.", "..YYY..", "..WWW..", "..WWW..", "...W..."],
    "fire": ["...O...", "..OR...", "..ROR..", ".RYOR.R", ".RYYOR.", ".ROYOR.", "..RRR.."],
    "gauge": ["..WWW..", ".W...W.", "W....#W", "W...#.W", "W..#..W", ".W...W.", "..WWW.."],
    "plug": [".W...W.", ".W...W.", "WWWWWWW", "WWWWWWW", ".WWWWW.", "..WWW..", "...W..."],
    "water": ["...C...", "..CCC..", ".CCCCC.", "CCCCCCC", "CCWCCCC", ".CCWCC.", "..CCC.."],
    "dot": [".......", "..###..", ".#####.", ".#####.", ".#####.", "..###..", "......."],
}

WEATHER_ICONS = {
    "clear-night": "moon", "cloudy": "cloud", "exceptional": "storm", "fog": "fog", "hail": "snow",
    "lightning": "storm", "lightning-rainy": "storm", "partlycloudy": "partly", "pouring": "pouring",
    "rainy": "rain", "snowy": "snow", "snowy-rainy": "snow", "sunny": "sun", "windy": "wind", "windy-variant": "wind",
}


def draw_icon(frame: list[int], name: str, x0: int, y0: int, tint: int = WHITE, scale: int = 1, level: float | None = None) -> None:
    """Paint icon `name` with its top-left at x0,y0. `level` (0..1) fills a battery."""
    rows = ICONS.get(name)
    if rows is None:
        return
    if name == "battery" and level is not None:
        fill = round(max(0.0, min(1.0, level)) * 5)
        rows = [r if not 1 <= i <= 5 or 6 - i > fill else ".W###W." for i, r in enumerate(rows)]
    for dy, row in enumerate(rows):
        for dx, ch in enumerate(row):
            if ch == ".":
                continue
            c = tint if ch == "#" else LETTERS.get(ch, WHITE)
            for sy in range(scale):
                for sx in range(scale):
                    x, y = x0 + dx * scale + sx, y0 + dy * scale + sy
                    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
                        frame[y * WIDTH + x] = c


ICON_NAMES = list(ICONS)
__all__ = ["ICONS", "ICON_NAMES", "OFF", "WEATHER_ICONS", "draw_icon"]
