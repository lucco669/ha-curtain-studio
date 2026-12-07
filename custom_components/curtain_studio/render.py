"""Turn text, clocks and images into 20x20 row-major frames of LED colour bytes."""

from __future__ import annotations

import io
from collections.abc import Sequence

from .color import RAINBOW, resolve, rgb_to_byte
from .const import HEIGHT, OFF, PIXELS, WIDTH
from .font import FONTS, Font, text_mask, text_width, used_rows

Frame = list[int]


def blank(bg: int = OFF) -> Frame:
    return [bg] * PIXELS


def get_font(name: str) -> Font:
    try:
        return FONTS[name]
    except KeyError as err:
        raise ValueError(f"unknown font {name!r}; use one of {', '.join(FONTS)}") from err


def draw_mask(
    frame: Frame,
    mask: Sequence[Sequence[bool]],
    x0: int,
    y0: int,
    color: int | str,
    *,
    phase: int = 0,
    src_x: int = 0,
) -> None:
    """Paint lit mask cells onto frame; colour may be 'rainbow'."""
    for my, row in enumerate(mask):
        y = y0 + my
        if not 0 <= y < HEIGHT:
            continue
        for x in range(WIDTH):
            mx = src_x + x - x0
            if 0 <= mx < len(row) and row[mx]:
                frame[y * WIDTH + x] = resolve(color, x + src_x, y, phase)


def wrap_lines(text: str, font: Font, scale: int = 1, width: int = WIDTH) -> list[str]:
    lines: list[str] = []
    for paragraph in text.replace("\r", "").split("\n"):
        current = ""
        for word in paragraph.split(" "):
            if not word:
                continue
            candidate = f"{current} {word}" if current else word
            if text_width(candidate, font, scale) <= width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            # Break words longer than the canvas.
            while text_width(word, font, scale) > width:
                cut = len(word)
                while cut > 1 and text_width(word[:cut], font, scale) > width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        if current or not lines:
            lines.append(current)
    return lines


def render_static(
    text: str,
    *,
    font: str = "normal",
    color: int | str = 255,
    bg: int = OFF,
    scale: int = 1,
    line_gap: int = 1,
) -> list[Frame]:
    """Centred, word-wrapped text; returns one or more pages."""
    f = get_font(font)
    lines = [ln for ln in wrap_lines(text, f, scale)] or [""]
    line_h = f.height * scale
    per_page = max(1, (HEIGHT + line_gap) // (line_h + line_gap))
    pages: list[Frame] = []
    for start in range(0, len(lines), per_page):
        chunk = lines[start : start + per_page]
        # Tight vertical size: trim unused descender rows on the last line.
        tops, bottoms = zip(*(used_rows(ln or " ", f) for ln in chunk))
        top = min(tops) * scale
        last_bottom = (bottoms[-1] + 1) * scale
        total = (len(chunk) - 1) * (line_h + line_gap) + last_bottom - top
        y = (HEIGHT - total) // 2 - top
        frame = blank(bg)
        for ln in chunk:
            mask = text_mask(ln, f, scale)
            w = len(mask[0]) if mask and mask[0] else 0
            draw_mask(frame, mask, (WIDTH - w) // 2, y, color)
            y += line_h + line_gap
        pages.append(frame)
    return pages


def render_marquee(
    text: str,
    *,
    font: str = "normal",
    color: int | str = 255,
    bg: int = OFF,
    scale: int = 1,
    step: int = 1,
    y: int | None = None,
) -> list[Frame]:
    """Frames that scroll one line of text from right to left across the curtain."""
    f = get_font(font)
    line = " ".join(text.split())
    mask = text_mask(line, f, scale)
    w = len(mask[0]) if mask and mask[0] else 0
    if y is None:
        top, bottom = used_rows(line or " ", f)
        h = (bottom - top + 1) * scale
        y = (HEIGHT - h) // 2 - top * scale
    frames: list[Frame] = []
    step = max(1, int(step))
    for offset in range(0, w + WIDTH + 1, step):
        frame = blank(bg)
        # Text starts just off the right edge and leaves past the left edge.
        draw_mask(frame, mask, WIDTH - offset, y, color, phase=offset)
        frames.append(frame)
    return frames


def render_clock(
    hours: int,
    minutes: int,
    *,
    hours_color: int | str = 255,
    minutes_color: int | str = 30,
    bg: int = OFF,
    style: str = "big",
) -> Frame:
    frame = blank(bg)
    if style == "small":
        f = FONTS["small"]
        text = f"{hours:02d}:{minutes:02d}"
        mask = text_mask(text, f)
        w = len(mask[0])
        x0 = (WIDTH - w) // 2
        # Hours in one colour, minutes in the other.
        split = text_width(f"{hours:02d}:", f)
        draw_mask(frame, [row[:split] for row in mask], x0, 7, hours_color)
        draw_mask(frame, [[False] * split + row[split:] for row in mask], x0, 7, minutes_color)
        return frame
    f = FONTS["normal"]
    for text, y, color in ((f"{hours:02d}", 1, hours_color), (f"{minutes:02d}", 12, minutes_color)):
        mask = text_mask(text, f)
        w = len(mask[0])
        draw_mask(frame, mask, (WIDTH - w) // 2, y, color)
    return frame


def image_to_frames(
    data: bytes,
    *,
    fit: str = "contain",
    black: float = 0.20,
    white_sat: float = 0.25,
    saturation: float = 1.6,
    max_frames: int = 300,
    rotate: int = 0,
    zoom: float = 1.0,
    pan_x: float = 0.0,
    pan_y: float = 0.0,
    hue_shift: int = 0,
    frame_step: int = 1,
    mirror: bool = False,
) -> list[tuple[Frame, int]]:
    """Decode a still or animated image into frames with durations (ms).

    rotate: 0/90/180/270 degrees clockwise. zoom >= 1 crops into the picture;
    pan_x/pan_y (-1..1) move that crop window. hue_shift turns every colour
    (degrees). frame_step keeps every Nth GIF frame (durations are summed).
    """
    from PIL import Image, ImageEnhance, ImageOps, ImageSequence

    img = Image.open(io.BytesIO(data))
    frames: list[tuple[Frame, int]] = []
    step = max(1, int(frame_step))
    pending_ms = 0
    shift = int(round((hue_shift % 360) / 2))
    for index, src in enumerate(ImageSequence.Iterator(img)):
        duration = int(src.info.get("duration", img.info.get("duration", 100)) or 100)
        pending_ms += duration
        if index % step:
            if frames:
                frames[-1] = (frames[-1][0], frames[-1][1] + duration)
                pending_ms = 0
            continue
        if len(frames) >= max_frames:
            break
        rgba = src.convert("RGBA")
        base = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
        base.alpha_composite(rgba)
        rgb = base.convert("RGB")
        if rotate % 360:
            rgb = rgb.rotate(-(rotate % 360), expand=True)
        if mirror:
            rgb = ImageOps.mirror(rgb)
        if zoom and zoom > 1.0:
            cw, ch = max(1, round(rgb.width / zoom)), max(1, round(rgb.height / zoom))
            cx = (rgb.width - cw) / 2 * (1 + max(-1.0, min(1.0, pan_x)))
            cy = (rgb.height - ch) / 2 * (1 + max(-1.0, min(1.0, pan_y)))
            rgb = rgb.crop((round(cx), round(cy), round(cx) + cw, round(cy) + ch))
        small_source = rgb.width <= 2 * WIDTH and rgb.height <= 2 * HEIGHT
        resample = Image.Resampling.NEAREST if small_source else Image.Resampling.BOX
        if fit == "cover":
            pic = ImageOps.fit(rgb, (WIDTH, HEIGHT), method=resample)
        elif fit == "stretch":
            pic = rgb.resize((WIDTH, HEIGHT), resample)
        else:
            pic = ImageOps.contain(rgb, (WIDTH, HEIGHT), method=resample)
            canvas = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
            canvas.paste(pic, ((WIDTH - pic.width) // 2, (HEIGHT - pic.height) // 2))
            pic = canvas
        if saturation and saturation != 1.0:
            pic = ImageEnhance.Color(pic).enhance(saturation)
        px = pic.load()
        frame = [
            rgb_to_byte(*px[x, y], black=black, white_sat=white_sat)
            for y in range(HEIGHT)
            for x in range(WIDTH)
        ]
        if shift:
            frame = [(p + shift) % 180 if p <= 180 else p for p in frame]
        if frames and frames[-1][0] == frame:
            frames[-1] = (frame, frames[-1][1] + pending_ms)
        else:
            frames.append((frame, pending_ms))
        pending_ms = 0
    if not frames:
        raise ValueError("image has no frames")
    return frames


def validate_frame(pixels: Sequence[int]) -> Frame:
    if len(pixels) != PIXELS:
        raise ValueError(f"a frame needs exactly {PIXELS} pixels, got {len(pixels)}")
    out: Frame = []
    for p in pixels:
        if isinstance(p, bool) or not isinstance(p, int) or not (0 <= p <= 180 or p in (254, 255)):
            raise ValueError(f"invalid pixel value {p!r}")
        out.append(p)
    return out


__all__ = [
    "RAINBOW",
    "Frame",
    "blank",
    "image_to_frames",
    "render_clock",
    "render_marquee",
    "render_static",
    "validate_frame",
    "wrap_lines",
]
