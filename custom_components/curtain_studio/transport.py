"""Frame transport on top of Hello Fairy's Bluetooth connection.

Reuses the hello_fairy_ble HelloFairyAPI object (connection, preflight, locking) and
replaces only the pacing of the six-packet picture upload, so speed can be tuned.
Tied to hello_fairy_ble 2.1.x internals; checked at runtime.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import HF_DOMAIN, MOVEMENTS, PIXELS, PROFILES, WIDTH

_LOGGER = logging.getLogger(__name__)

_REQUIRED_API = (
    "_command_lock",
    "_prepare_diy_locked",
    "_write_packet_locked",
    "_diy_transfer_client",
    "_client",
)


def _hf_modules():
    from custom_components.hello_fairy_ble import pixel_protocol  # noqa: PLC0415

    return pixel_protocol


def find_api(hass: HomeAssistant, address: str):
    """Return the HelloFairyAPI object for a configured curtain address."""
    wanted = address.strip().upper()
    for entry in hass.config_entries.async_entries(HF_DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        coordinator = getattr(runtime, "coordinator", None)
        if coordinator is None:
            continue
        if str(getattr(coordinator, "device_address", "")).upper() == wanted:
            api = getattr(coordinator, "_api", None)
            missing = [a for a in _REQUIRED_API if not hasattr(api, a)]
            if api is None or missing:
                raise RuntimeError(
                    "hello_fairy_ble version is not compatible with Curtain Studio "
                    f"(missing {', '.join(missing) or 'api'})"
                )
            return api, coordinator
    raise ValueError(f"Hello Fairy curtain {address} is not configured or not loaded")


def curtain_addresses(hass: HomeAssistant) -> list[dict[str, str]]:
    out = []
    for entry in hass.config_entries.async_entries(HF_DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        coordinator = getattr(runtime, "coordinator", None)
        if coordinator is None:
            continue
        out.append({"address": coordinator.device_address, "name": entry.title})
    return out


@dataclass
class UploadResult:
    seconds: float
    packets: int
    delta: bool = False
    timings: dict[str, float] = field(default_factory=dict)


async def upload_frame(
    api: Any,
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
    A full upload sends all 400 pixels; clear=False skips the D0 03 "clear
    matrix" first, so the old picture is painted over without going dark.
    """
    pp = _hf_modules()
    if len(frame) != PIXELS:
        raise ValueError("frame must have 400 pixels")
    pace = PROFILES[profile] if isinstance(profile, str) else profile
    if movement not in MOVEMENTS:
        raise ValueError(f"unknown movement {movement!r}")
    speed = max(0, min(100, int(speed)))
    brightness = max(1, min(100, int(brightness)))

    if delta and previous is not None and len(previous) == PIXELS:
        changed = [i for i in range(PIXELS) if frame[i] != previous[i]]
        updates = [(i % WIDTH, i // WIDTH, frame[i]) for i in changed]
        if not updates:
            return UploadResult(0.0, 0, True)
    else:
        delta = False
        updates = pp.row_major_frame_to_updates(frame)
    updates.sort(key=lambda p: p[0] * 20 + p[1])
    packets = list(pp.iter_pixel_update_packets(updates))
    show = pp.build_packet(0xD0, [MOVEMENTS[movement], brightness, speed, 0x01])

    loop = asyncio.get_running_loop()
    async with api._command_lock:
        await api._prepare_diy_locked()
        api._diy_transfer_client = api._client
        started = loop.time()
        marks: dict[str, float] = {}
        stage = "power"
        try:
            if not getattr(api, "state", True):
                await api._write_packet_locked(bytes.fromhex("aa 02 01 01 ae"), expect_ack=True)
                api.state = True
                await asyncio.sleep(0.1)
            stage = "begin"
            if not delta and clear:
                # D0 03 clears the whole matrix (a visible blink); deltas and
                # repaints must keep the old lights.
                await api._write_packet_locked(pp.build_d0_packet(0x03))
                await asyncio.sleep(pace["init"])
            await api._write_packet_locked(pp.build_d0_packet(0x00))
            await asyncio.sleep(pace["draw"])
            marks["begin"] = loop.time() - started
            for number, packet in enumerate(packets, 1):
                stage = f"DA {number}/{len(packets)}"
                await api._write_packet_locked(packet)
                if number < len(packets):
                    await asyncio.sleep(pace["packet"])
            marks["pixels"] = loop.time() - started
            stage = "processing"
            await asyncio.sleep(pace["process"])
            stage = "commit"
            await api._write_packet_locked(pp.build_d0_packet(0x04))
            await asyncio.sleep(pace["commit"])
            stage = "show"
            await api._write_packet_locked(show)
            await asyncio.sleep(pace["show"])
        except BaseException:
            api._verified_diy_client = None
            api._verified_diy_source = None
            _LOGGER.warning("Curtain Studio upload aborted at %s", stage)
            raise
        finally:
            api._diy_transfer_client = None
            if hasattr(api, "_in_draw_mode"):
                api._in_draw_mode = False
        seconds = loop.time() - started
    # Keep Hello Fairy's own bookkeeping in step (Studio shows the last upload).
    api._diy_frame = list(frame)
    api._last_upload = {
        "kind": "picture",
        "frames": [list(frame)],
        "sent_at": dt_util.utcnow().isoformat(),
        "source": "curtain_studio",
    }
    api._last_playback = None
    marks["total"] = seconds
    return UploadResult(seconds, len(packets), delta, marks)


def monotonic() -> float:
    return time.monotonic()


NATIVE_SCENES = 106


async def native_scene(api: Any, preset: int, *, brightness: int = 100, speed: int | None = None) -> None:
    """Run one of the curtain's built-in scenes (it animates them itself)."""
    if not 1 <= int(preset) <= NATIVE_SCENES:
        raise ValueError(f"scene must be 1-{NATIVE_SCENES}")
    await api.set_preset(int(preset), brightness=max(1, min(100, int(brightness))))
    if speed is not None:
        pp = _hf_modules()
        async with api._command_lock:
            await api._write_packet_locked(pp.build_packet(0x0C, [max(0, min(100, int(speed)))]))


async def native_music(
    api: Any,
    *,
    mode: int = 1,
    sensitivity: int = 60,
    brightness: int = 100,
    hue: int = 0,
    saturation: int = 100,
    auto: bool = True,
) -> None:
    """Music mode with the curtain's own microphone (modes 1-4)."""
    pp = _hf_modules()
    mode = max(1, min(4, int(mode)))
    auto = bool(auto) or mode == 1
    payload = [3, mode << 4 | int(auto), max(1, min(100, int(sensitivity)))]
    for value in (max(1, min(100, int(brightness))) * 10, max(0, min(360, int(hue))), max(0, min(100, int(saturation))) * 10):
        payload += list(value.to_bytes(2, "big"))
    async with api._command_lock:
        if not getattr(api, "state", True):
            await api._write_packet_locked(bytes.fromhex("aa 02 01 01 ae"), expect_ack=True)
            api.state = True
            await asyncio.sleep(0.1)
        await api._write_packet_locked(pp.build_packet(0x03, payload))
    if hasattr(api, "mode"):
        api.mode = 3
