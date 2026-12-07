"""Picture uploads and native modes over a CurtainLink, with tunable pacing."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from . import protocol as proto
from .ble import CurtainLink
from .const import MOVEMENTS, PIXELS, PROFILES

NATIVE_SCENES = proto.SCENES


@dataclass
class UploadResult:
    seconds: float
    packets: int
    delta: bool = False
    timings: dict[str, float] = field(default_factory=dict)


async def upload_frame(
    link: CurtainLink,
    frame: list[int],
    *,
    profile: str | dict[str, float] = "safe",
    movement: str = "still",
    speed: int = 50,
    brightness: int = 100,
    previous: list[int] | None = None,
    delta: bool = False,
    clear: bool = True,
) -> UploadResult:
    """Upload one 20x20 frame with the given pacing; optional native movement.

    delta=True sends only pixels that differ from `previous`.
    A full upload sends all 400 pixels; clear=False skips the "clear matrix"
    step first, so the old picture is painted over without going dark.
    """
    if len(frame) != PIXELS:
        raise ValueError("frame must have 400 pixels")
    pace = PROFILES[profile] if isinstance(profile, str) else profile
    if movement not in MOVEMENTS:
        raise ValueError(f"unknown movement {movement!r}")

    if delta and previous is not None and len(previous) == PIXELS:
        pixels = {i: frame[i] for i in range(PIXELS) if frame[i] != previous[i]}
        if not pixels:
            return UploadResult(0.0, 0, True)
    else:
        delta = False
        pixels = proto.whole_frame(frame)
    messages = list(proto.pixel_messages(pixels))
    show = proto.picture_show(movement, brightness, speed)

    loop = asyncio.get_running_loop()
    marks: dict[str, float] = {}
    async with link.session(pictures=True):
        await link.ensure_on()
        started = loop.time()
        if not delta and clear:
            # Clearing blanks the whole matrix (a visible blink); deltas and
            # repaints must keep the old lights.
            await link.send(proto.picture_step(proto.CLEAR))
            await asyncio.sleep(pace["init"])
        await link.send(proto.picture_step(proto.DRAW))
        await asyncio.sleep(pace["draw"])
        marks["begin"] = loop.time() - started
        for number, message in enumerate(messages, 1):
            await link.send(message)
            if number < len(messages):
                await asyncio.sleep(pace["packet"])
        marks["pixels"] = loop.time() - started
        await asyncio.sleep(pace["process"])
        await link.send(proto.picture_step(proto.COMMIT))
        await asyncio.sleep(pace["commit"])
        await link.send(show)
        await asyncio.sleep(pace["show"])
        seconds = loop.time() - started
    link.state.update(power=True, mode=proto.MODE_SCENE, picture=True)
    link.state.pop("scene", None)
    marks["total"] = seconds
    return UploadResult(seconds, len(messages), delta, marks)


def monotonic() -> float:
    return time.monotonic()


async def native_scene(link: CurtainLink, number: int, *, brightness: int = 100, speed: int | None = None) -> None:
    """Run one of the curtain's built-in scenes (it animates them itself)."""
    if not 1 <= int(number) <= NATIVE_SCENES:
        raise ValueError(f"scene must be 1-{NATIVE_SCENES}")
    await link.set_scene(int(number), max(1, min(100, int(brightness))), speed)


async def native_music(
    link: CurtainLink,
    *,
    mode: int = 1,
    sensitivity: int = 60,
    brightness: int = 100,
    hue: int = 0,
    saturation: int = 100,
    auto: bool = True,
) -> None:
    """Music mode with the curtain's own microphone (modes 1-4)."""
    await link.set_music(
        mode=mode, sensitivity=sensitivity, brightness=brightness, hue=hue, saturation=saturation, auto_color=auto
    )
