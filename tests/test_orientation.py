"""Orientation: frames are turned for how the curtain hangs, right before upload.

Runs without Home Assistant: the few HA modules the engine touches are stubbed,
and a fake Bluetooth link records the messages the real upload code sends.
Run with: python -m pytest tests
"""

from __future__ import annotations

import asyncio
import importlib
import sys
import types
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "curtain_studio"


def _stub(name: str, **attrs) -> types.ModuleType:
    module = sys.modules.get(name) or types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


def _load():
    """Import the engine without the package __init__ (which needs Home Assistant)."""
    _stub("homeassistant")
    _stub("homeassistant.core", HomeAssistant=object, callback=lambda f: f)
    _stub("homeassistant.helpers")
    _stub("homeassistant.helpers.dispatcher", async_dispatcher_send=lambda *a, **k: None)
    _stub("homeassistant.util")
    _stub("homeassistant.util.dt", utcnow=lambda: datetime.now(UTC))
    sys.modules["homeassistant.util"].dt = sys.modules["homeassistant.util.dt"]
    package = _stub("curtain_studio", __path__=[str(ROOT)])

    class CurtainLinkError(Exception):
        pass

    _stub("curtain_studio.ble", CurtainLink=object, CurtainLinkError=CurtainLinkError)
    # The real sources pull in templates and the recorder; the engine only needs these names.
    _stub("curtain_studio.sources", Show=tuple, action_source=None, library=None)
    del package
    return (
        importlib.import_module("curtain_studio.render"),
        importlib.import_module("curtain_studio.protocol"),
        importlib.import_module("curtain_studio.player"),
    )


render, proto, player = _load()
NO_WAIT = dict.fromkeys(("init", "draw", "packet", "process", "commit", "show"), 0.0)
MOVEMENT_NAMES = {v: k for k, v in proto.MOVEMENTS.items()}


class FakeLink:
    """Collects what would go over Bluetooth and rebuilds what the curtain holds."""

    def __init__(self) -> None:
        self.address = "AA:BB:CC:DD:EE:FF"
        self.state: dict = {}
        self.available = self.connected = True
        self.last_error = None
        self.sent: list[bytes] = []
        self.leds: dict[int, int] = {}  # row-major position -> colour, as wired
        self.movement: str | None = None

    def add_listener(self, cb):
        return lambda: None

    @asynccontextmanager
    async def session(self, pictures: bool = False):
        yield

    async def ensure_on(self) -> None:
        pass

    async def send(self, message: bytes) -> None:
        assert proto.valid(message)
        self.sent.append(message)
        command, payload = message[1], message[3:-1]
        if command == proto.CMD_PICTURE and payload[3] == proto.CLEAR:
            self.leds.clear()
        elif command == proto.CMD_PIXELS:
            body = payload[1:]
            for i in range(0, len(body), 3):
                index = body[i] << 8 | body[i + 1]
                x, y = divmod(index, proto.HEIGHT)  # column-major on the curtain
                self.leds[y * proto.WIDTH + x] = body[i + 2]
        elif command == proto.CMD_PICTURE and payload[3] == 0x01:
            self.movement = MOVEMENT_NAMES[payload[0]]

    def pixel_count(self, since: int) -> int:
        return sum((len(m) - 5) // 3 for m in self.sent[since:] if m[1] == proto.CMD_PIXELS)

    def picture(self) -> list[int]:
        return [self.leds.get(i, -1) for i in range(proto.PIXELS)]


def make_engine() -> tuple[object, FakeLink]:
    link = FakeLink()
    engine = player.CurtainEngine(object(), link, "test")
    engine.profile = "test"
    player.PROFILES["test"] = NO_WAIT
    return engine, link


def marker() -> list[int]:
    """A picture that looks different turned every way: a red top-left corner pixel
    and a green pixel one step right of it, on black."""
    frame = render.blank(0)
    frame[0] = 1
    frame[1] = 60
    return frame


def at(x: int, y: int) -> int:
    return y * 20 + x


def run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------------------ the transform
@pytest.mark.parametrize(
    ("orientation", "red", "green"),
    [
        ("normal", at(0, 0), at(1, 0)),
        ("mirror", at(19, 0), at(18, 0)),
        ("flip", at(0, 19), at(1, 19)),
        ("rotate", at(19, 19), at(18, 19)),
    ],
)
def test_orient_moves_pixels(orientation: str, red: int, green: int) -> None:
    out = render.orient(marker(), orientation)
    assert len(out) == 400
    assert out[red] == 1
    assert out[green] == 60
    assert sorted(out) == sorted(marker())


@pytest.mark.parametrize("orientation", ["normal", "mirror", "flip", "rotate"])
def test_orient_twice_is_the_same_picture(orientation: str) -> None:
    frame = list(range(200)) * 2
    assert render.orient(render.orient(frame, orientation), orientation) == frame


def test_rotate_is_mirror_then_flip() -> None:
    frame = [i % 251 for i in range(400)]
    assert render.orient(frame, "rotate") == render.orient(render.orient(frame, "mirror"), "flip")


def test_orient_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        render.orient(render.blank(), "sideways")


def test_text_reads_mirrored() -> None:
    page = render.render_static("12", font="normal", color=255, bg=254)[0]
    out = render.orient(page, "mirror")
    for y in range(20):
        assert out[y * 20 : y * 20 + 20] == page[y * 20 : y * 20 + 20][::-1]


@pytest.mark.parametrize(
    ("orientation", "movement", "expected"),
    [
        ("normal", "loop_left", "loop_left"),
        ("mirror", "loop_left", "loop_right"),
        ("mirror", "right", "left"),
        ("mirror", "up", "up"),
        ("flip", "loop_up", "loop_down"),
        ("flip", "left", "left"),
        ("rotate", "loop_left", "loop_right"),
        ("rotate", "down", "up"),
        ("rotate", "still", "still"),
        ("mirror", "blink", "blink"),
        ("flip", "breathe", "breathe"),
    ],
)
def test_movements_follow(orientation: str, movement: str, expected: str) -> None:
    assert render.orient_movement(movement, orientation) == expected


def test_every_movement_maps_to_a_known_one() -> None:
    for orientation in ("normal", "mirror", "flip", "rotate"):
        for movement in proto.MOVEMENTS:
            assert render.orient_movement(movement, orientation) in proto.MOVEMENTS


# ------------------------------------------------------- the engine's upload path
def test_engine_sends_mirrored_picture_and_keeps_the_room_view() -> None:
    engine, link = make_engine()
    engine.orientation = "mirror"
    run(engine.send(marker()))
    assert link.picture() == render.orient(marker(), "mirror")
    assert link.picture()[at(19, 0)] == 1
    # The page's preview shows the picture the way the room sees it.
    assert engine.last_frame == marker()
    assert engine.snapshot()["frame"] == marker()
    assert engine.snapshot()["orientation"] == "mirror"


def test_normal_sends_unchanged() -> None:
    engine, link = make_engine()
    run(engine.send(marker()))
    assert link.picture() == marker()


def test_deltas_are_turned_too() -> None:
    engine, link = make_engine()
    engine.orientation = "rotate"
    first = marker()
    run(engine.send(first))
    second = list(first)
    second[at(5, 2)] = 30
    before = len(link.sent)
    result = run(engine.send(second))
    assert result.delta
    assert link.pixel_count(before) == 1
    assert link.picture() == render.orient(second, "rotate")
    assert link.picture()[at(14, 17)] == 30


def test_changing_orientation_repaints_the_picture() -> None:
    engine, link = make_engine()
    run(engine.send(marker()))
    run(engine.set_orientation("flip"))
    assert link.picture() == render.orient(marker(), "flip")
    assert engine.last_frame == marker()
    # The next unchanged frame is a delta against the flipped picture: nothing to send.
    before = len(link.sent)
    result = run(engine.send(marker()))
    assert result.packets == 0
    assert len(link.sent) == before


def test_orientation_change_during_a_job_forces_a_full_frame() -> None:
    engine, link = make_engine()
    run(engine.send(marker()))
    engine.orientation = "mirror"  # as set_orientation does while a job runs
    before = len(link.sent)
    result = run(engine.send(marker()))
    assert not result.delta
    assert link.pixel_count(before) == 400
    assert link.picture() == render.orient(marker(), "mirror")


def test_native_movement_is_turned() -> None:
    engine, link = make_engine()
    engine.orientation = "mirror"
    run(engine.send(marker(), movement="loop_left"))
    assert link.movement == "loop_right"


def test_set_orientation_stores_and_validates() -> None:
    engine, _ = make_engine()
    stored: list[str] = []
    engine.on_orientation = stored.append
    run(engine.set_orientation("rotate"))
    run(engine.set_orientation("rotate"))
    assert stored == ["rotate"]
    with pytest.raises(ValueError):
        run(engine.set_orientation("sideways"))
    assert engine.orientation == "rotate"


def test_set_orientation_leaves_native_scenes_alone() -> None:
    engine, link = make_engine()
    engine.showing = "scene"
    run(engine.set_orientation("mirror"))
    assert link.sent == []
