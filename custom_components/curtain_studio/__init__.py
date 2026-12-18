"""Curtain Studio: a standalone Home Assistant integration for Hello Fairy 20x20 LED curtains."""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import aiohttp
import voluptuous as vol
from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, Platform
from homeassistant.core import CoreState, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from . import protocol as proto
from .ble import CurtainLink
from .color import NAMED, RAINBOW, parse_color
from .const import (
    CONF_ADDRESS,
    CONF_ORIENTATION,
    DEFAULT_ORIENTATION,
    DOMAIN,
    HF_DOMAIN,
    MOVEMENTS,
    ORIENTATIONS,
    PANEL_COMPONENT,
    PANEL_URL,
    PROFILES,
    STATIC_URL,
)
from .font import FONTS
from .gallery import CATEGORIES
from .library import Library
from .player import CurtainEngine
from .render import image_to_frames, render_clock, render_marquee, render_static, validate_frame
from .scheduler import Scheduler
from .home import HOME_SCHEMA, action_from_service as home_action_from_service
from .render import CLOCK_STYLES, SECONDS_MODES
from .sources import validate_action
from .transport import NATIVE_SCENES

_LOGGER = logging.getLogger(__name__)
VERSION = "2.4.0"
PLATFORMS = [
    Platform.BUTTON,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def engines(hass: HomeAssistant) -> dict[str, CurtainEngine]:
    return hass.data.setdefault(DOMAIN, {}).setdefault("engines", {})


def resolve_engine(hass: HomeAssistant, curtain: str | None) -> CurtainEngine:
    pool = engines(hass)
    if not pool:
        raise ServiceValidationError("No Curtain Studio curtain is set up")
    if not curtain:
        return next(iter(pool.values()))
    key = curtain.strip()
    if key.upper() in pool:
        return pool[key.upper()]
    if "." in key:
        # Accept any entity of the curtain's device (the light, a sensor…).
        from homeassistant.helpers import device_registry as dr, entity_registry as er  # noqa: PLC0415

        ent = er.async_get(hass).async_get(key)
        if ent and ent.device_id:
            device = dr.async_get(hass).async_get(ent.device_id)
            for domain, ident in device.identifiers if device else ():
                if domain == DOMAIN and ident.upper() in pool:
                    return pool[ident.upper()]
            for conn_type, value in device.connections if device else ():
                if value.upper() in pool:
                    return pool[value.upper()]
    raise ServiceValidationError(f"Unknown curtain {curtain!r}")


def _color(value: Any, default: int | str) -> int | str:
    try:
        return parse_color(value, default)
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err


def _bg(value: Any) -> int:
    c = _color(value, 254)
    if c == RAINBOW:
        raise ServiceValidationError("background cannot be rainbow")
    return int(c)


def _read_limited(file: Path) -> bytes:
    """Read at most one byte past the limit, so oversized files are refused without loading them."""
    if not file.is_file():
        raise ServiceValidationError(f"{file} is not a file")
    with file.open("rb") as fh:
        return fh.read(MAX_IMAGE_BYTES + 1)


def _read_allowed_path(hass: HomeAssistant, path: str) -> bytes:
    """Executor job: the allowlist check resolves the path on disk, so it runs here with the read."""
    if not hass.config.is_allowed_path(path):
        raise ServiceValidationError(f"{path} is not in allowlist_external_dirs")
    return _read_limited(Path(path))


def _read_inside(base: str, relative: str) -> bytes:
    """Executor job: read `relative` below `base`, refusing anything that resolves outside it."""
    root = Path(base).resolve()
    target = (root / unquote(relative)).resolve()
    if not target.is_relative_to(root):
        raise ServiceValidationError("the image must be inside the folder its URL names")
    return _read_limited(target)


def _local_image(hass: HomeAssistant, url: str) -> tuple[str, str]:
    """Map /local/… and /media/<source>/… to (folder, path inside it)."""
    local = url.split("?", 1)[0]
    if local.startswith("/local/"):
        return hass.config.path("www"), local[len("/local/") :]
    if local.startswith("/media/"):
        source, _, rest = local[len("/media/") :].partition("/")
        folder = hass.config.media_dirs.get(source)
        if folder and rest:
            return folder, rest
    raise ServiceValidationError("relative URLs must start with /local/ or /media/<media folder>/")


async def _download_image(hass: HomeAssistant, url: str) -> bytes:
    session = async_get_clientsession(hass)
    chunks: list[bytes] = []
    size = 0
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            resp.raise_for_status()
            if (resp.content_length or 0) > MAX_IMAGE_BYTES:
                raise ServiceValidationError("image is larger than 8 MB")
            async for chunk in resp.content.iter_chunked(64 * 1024):
                size += len(chunk)
                if size > MAX_IMAGE_BYTES:
                    raise ServiceValidationError("image is larger than 8 MB")
                chunks.append(chunk)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(f"Could not download the image: {err}") from err
    return b"".join(chunks)


async def _fetch_image(hass: HomeAssistant, url: str | None, path: str | None, data_b64: str | None) -> bytes:
    if data_b64:
        raw = base64.b64decode(data_b64.split(",", 1)[-1])
    elif path:
        raw = await hass.async_add_executor_job(_read_allowed_path, hass, path)
    elif url:
        if url.startswith("/"):
            folder, relative = _local_image(hass, url)
            raw = await hass.async_add_executor_job(_read_inside, folder, relative)
        elif url.lower().startswith(("http://", "https://")):
            raw = await _download_image(hass, url)
        else:
            raise ServiceValidationError("the URL must start with http://, https://, /local/ or /media/")
    else:
        raise ServiceValidationError("give url, path or data")
    if len(raw) > MAX_IMAGE_BYTES:
        raise ServiceValidationError("image is larger than 8 MB")
    return raw


# --------------------------------------------------------------------------- services
CURTAIN = vol.Optional("curtain")
COLOR = vol.Any(int, str, [vol.Coerce(int)])
MOVEMENT = vol.In(list(MOVEMENTS))

TEXT_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Required("text"): cv.string,
        vol.Optional("mode", default="auto"): vol.In(["auto", "static", "scroll", "native"]),
        vol.Optional("font", default="normal"): vol.In(list(FONTS)),
        vol.Optional("color", default="white"): COLOR,
        vol.Optional("background", default="off"): COLOR,
        vol.Optional("scale", default=1): vol.All(vol.Coerce(int), vol.Range(1, 2)),
        vol.Optional("hold", default=3): vol.All(vol.Coerce(float), vol.Range(0, 86400)),
        vol.Optional("step", default=1): vol.All(vol.Coerce(int), vol.Range(1, 10)),
        vol.Optional("frame_interval", default=0): vol.All(vol.Coerce(float), vol.Range(0, 60)),
        vol.Optional("loops", default=1): vol.All(vol.Coerce(int), vol.Range(0, 1000)),
        vol.Optional("movement", default="loop_left"): MOVEMENT,
        vol.Optional("speed", default=40): vol.All(vol.Coerce(int), vol.Range(0, 100)),
    }
)
IMAGE_TUNING = {
    "white": vol.All(vol.Coerce(float), vol.Range(0, 1)),
    "rotate": vol.In([0, 90, 180, 270]),
    "zoom": vol.All(vol.Coerce(float), vol.Range(1, 8)),
    "pan_x": vol.All(vol.Coerce(float), vol.Range(-1, 1)),
    "pan_y": vol.All(vol.Coerce(float), vol.Range(-1, 1)),
    "hue_shift": vol.All(vol.Coerce(int), vol.Range(-360, 360)),
    "frame_step": vol.All(vol.Coerce(int), vol.Range(1, 20)),
    "mirror": cv.boolean,
}


def _image_options(d: dict[str, Any]) -> dict[str, Any]:
    opts = {
        "fit": d.get("fit", "contain"),
        "saturation": d.get("saturation", 1.6),
        "black": d.get("black", 0.2),
        "max_frames": d.get("max_frames", 120),
    }
    if "white" in d:
        opts["white_sat"] = d["white"]
    for key in ("rotate", "zoom", "pan_x", "pan_y", "hue_shift", "frame_step", "mirror"):
        if key in d:
            opts[key] = d[key]
    return opts


IMAGE_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Exclusive("url", "src"): cv.string,
        vol.Exclusive("path", "src"): cv.string,
        vol.Exclusive("data", "src"): cv.string,
        vol.Optional("fit", default="contain"): vol.In(["contain", "cover", "stretch"]),
        vol.Optional("saturation", default=1.6): vol.All(vol.Coerce(float), vol.Range(0, 4)),
        vol.Optional("black", default=0.2): vol.All(vol.Coerce(float), vol.Range(0, 1)),
        vol.Optional("loops", default=0): vol.All(vol.Coerce(int), vol.Range(0, 1000)),
        vol.Optional("frame_interval"): vol.All(vol.Coerce(float), vol.Range(0, 60)),
        vol.Optional("max_frames", default=120): vol.All(vol.Coerce(int), vol.Range(1, 600)),
        **{vol.Optional(k): v for k, v in IMAGE_TUNING.items()},
        vol.Optional("movement", default="still"): MOVEMENT,
        vol.Optional("speed", default=40): vol.All(vol.Coerce(int), vol.Range(0, 100)),
    }
)
PIXELS_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Required("pixels"): [COLOR],
        vol.Optional("movement", default="still"): MOVEMENT,
        vol.Optional("speed", default=40): vol.All(vol.Coerce(int), vol.Range(0, 100)),
    }
)
CLOCK_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Optional("hours_color", default="white"): COLOR,
        vol.Optional("minutes_color", default="yellow"): COLOR,
        vol.Optional("background", default="off"): COLOR,
        vol.Optional("style", default="big"): vol.In(CLOCK_STYLES),
        vol.Optional("accent_color", default="cyan"): COLOR,
        vol.Optional("seconds", default="off"): vol.In(SECONDS_MODES),
        vol.Optional("lang", default="auto"): vol.In(["auto", "en", "pl"]),
        vol.Optional("target"): cv.string,
        vol.Optional("label"): cv.string,
        vol.Optional("weather_entity"): cv.entity_id,
        vol.Optional("temperature_entity"): cv.entity_id,
        vol.Optional("duration"): vol.All(vol.Coerce(float), vol.Range(1, 7 * 86400)),
    }
)
LIVE_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Required("template"): cv.string,
        vol.Optional("mode", default="auto"): vol.In(["auto", "static", "scroll"]),
        vol.Optional("font", default="normal"): vol.In(list(FONTS)),
        vol.Optional("color", default="white"): COLOR,
        vol.Optional("background", default="off"): COLOR,
        vol.Optional("interval", default=30): vol.All(vol.Coerce(float), vol.Range(1, 86400)),
    }
)
SETTINGS_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Optional("profile"): vol.In(list(PROFILES)),
        vol.Optional("brightness"): vol.All(vol.Coerce(int), vol.Range(1, 100)),
        vol.Optional("orientation"): vol.In(ORIENTATIONS),
    }
)
EFFECT_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Required("effect"): cv.string,
        vol.Optional("params", default=dict): dict,
        vol.Optional("duration"): vol.All(vol.Coerce(float), vol.Range(1, 7 * 86400)),
    }
)
PICTURE_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Required("picture"): cv.string,
        vol.Optional("movement"): MOVEMENT,
        vol.Optional("speed"): vol.All(vol.Coerce(int), vol.Range(0, 100)),
        vol.Optional("duration"): vol.All(vol.Coerce(float), vol.Range(1, 7 * 86400)),
    }
)
PLAY_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Exclusive("item", "what"): cv.string,
        vol.Exclusive("playlist", "what"): cv.string,
        vol.Optional("duration"): vol.All(vol.Coerce(float), vol.Range(1, 7 * 86400)),
    }
)
SCENE_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Required("scene"): vol.All(vol.Coerce(int), vol.Range(1, NATIVE_SCENES)),
        vol.Optional("speed"): vol.All(vol.Coerce(int), vol.Range(0, 100)),
    }
)
MUSIC_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Optional("mode", default=1): vol.All(vol.Coerce(int), vol.Range(1, 4)),
        vol.Optional("sensitivity", default=60): vol.All(vol.Coerce(int), vol.Range(1, 100)),
        vol.Optional("color", default="auto"): cv.string,
    }
)
SPEED_SCHEMA = vol.Schema(
    {
        CURTAIN: cv.string,
        vol.Optional("profile", default="safe"): vol.In(list(PROFILES)),
        vol.Optional("frames", default=8): vol.All(vol.Coerce(int), vol.Range(2, 30)),
        vol.Optional("delta", default=False): cv.boolean,
    }
)


async def _text_call(engine: CurtainEngine, d: dict[str, Any]) -> dict[str, Any]:
    return await engine.show_text(
        d["text"],
        mode=d.get("mode", "auto"),
        font=d.get("font", "normal"),
        color=_color(d.get("color"), 255),
        bg=_bg(d.get("background")),
        scale=d.get("scale", 1),
        hold=d.get("hold", 3),
        step=d.get("step", 1),
        frame_interval=d.get("frame_interval", 0),
        loops=d.get("loops", 1),
        movement=d.get("movement", "loop_left"),
        speed=d.get("speed", 40),
    )


async def _image_call(hass: HomeAssistant, engine: CurtainEngine, d: dict[str, Any]) -> dict[str, Any]:
    raw = await _fetch_image(hass, d.get("url"), d.get("path"), d.get("data"))
    opts = _image_options(d)
    frames = await hass.async_add_executor_job(lambda: image_to_frames(raw, **opts))
    interval = d.get("frame_interval")
    plan = [(f, interval if interval is not None else ms / 1000.0) for f, ms in frames]
    await engine.play_frames(
        plan,
        loops=d.get("loops", 0) if len(plan) > 1 else 1,
        movement=d.get("movement", "still"),
        speed=d.get("speed", 40),
        job="image" if len(plan) == 1 else "animation",
    )
    return {"frames": len(plan)}


async def _register_services(hass: HomeAssistant) -> None:
    async def show_text(call: ServiceCall) -> None:
        await _text_call(resolve_engine(hass, call.data.get("curtain")), call.data)

    async def show_image(call: ServiceCall) -> None:
        await _image_call(hass, resolve_engine(hass, call.data.get("curtain")), call.data)

    async def show_pixels(call: ServiceCall) -> None:
        engine = resolve_engine(hass, call.data.get("curtain"))
        pixels = []
        for p in call.data["pixels"]:
            c = _color(p, 254)
            pixels.append(0 if c == RAINBOW else int(c))
        try:
            frame = validate_frame(pixels)
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        await engine.play_frames(
            [(frame, 0)], movement=call.data["movement"], speed=call.data["speed"], job="pixels"
        )

    async def show_clock(call: ServiceCall) -> None:
        keep = ("style", "hours_color", "minutes_color", "background", "accent_color", "seconds", "lang",
                "target", "label", "weather_entity", "temperature_entity")
        await _play(call, {"type": "clock", **{k: call.data[k] for k in keep if k in call.data}})

    async def show_home(call: ServiceCall) -> None:
        await _play(call, home_action_from_service(call.data))

    async def show_live(call: ServiceCall) -> None:
        engine = resolve_engine(hass, call.data.get("curtain"))
        await engine.show_live(
            call.data["template"],
            mode=call.data["mode"],
            font=call.data["font"],
            color=_color(call.data["color"], 255),
            bg=_bg(call.data["background"]),
            interval=call.data["interval"],
        )

    async def stop(call: ServiceCall) -> None:
        await resolve_engine(hass, call.data.get("curtain")).stop()

    async def settings(call: ServiceCall) -> None:
        engine = resolve_engine(hass, call.data.get("curtain"))
        if "profile" in call.data:
            engine.profile = call.data["profile"]
        engine._changed()  # noqa: SLF001
        if "orientation" in call.data:
            await engine.set_orientation(call.data["orientation"])
        if "brightness" in call.data:
            await engine.set_brightness(call.data["brightness"])

    async def speed_test(call: ServiceCall) -> ServiceResponse:
        engine = resolve_engine(hass, call.data.get("curtain"))
        try:
            return await engine.speed_test(
                profile=call.data["profile"], frames=call.data["frames"], delta=call.data["delta"]
            )
        except Exception as err:
            raise HomeAssistantError(f"Speed test failed: {err}") from err

    async def _play(call: ServiceCall, action: dict[str, Any]) -> None:
        engine = resolve_engine(hass, call.data.get("curtain"))
        try:
            validate_action(hass, action)
            await engine.play(action, duration=call.data.get("duration"))
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err

    async def show_effect(call: ServiceCall) -> None:
        await _play(call, {"type": "effect", "effect": call.data["effect"], "params": call.data["params"]})

    async def show_picture(call: ServiceCall) -> None:
        action = {"type": "gallery", "id": call.data["picture"]}
        for key in ("movement", "speed"):
            if key in call.data:
                action[key] = call.data[key]
        await _play(call, action)

    async def play(call: ServiceCall) -> None:
        if "playlist" in call.data:
            await _play(call, {"type": "playlist", "id": call.data["playlist"]})
        elif "item" in call.data:
            await _play(call, {"type": "item", "id": call.data["item"]})
        else:
            raise ServiceValidationError("give item or playlist")

    async def scene(call: ServiceCall) -> None:
        action = {"type": "scene", "scene": call.data["scene"]}
        if "speed" in call.data:
            action["speed"] = call.data["speed"]
        await _play(call, action)

    async def music(call: ServiceCall) -> None:
        await _play(call, {"type": "music", **{k: call.data[k] for k in ("mode", "sensitivity", "color")}})

    async def resume_schedule(call: ServiceCall) -> None:
        await hass.data[DOMAIN]["scheduler"].resume()

    hass.services.async_register(DOMAIN, "show_effect", show_effect, schema=EFFECT_SCHEMA)
    hass.services.async_register(DOMAIN, "show_picture", show_picture, schema=PICTURE_SCHEMA)
    hass.services.async_register(DOMAIN, "play", play, schema=PLAY_SCHEMA)
    hass.services.async_register(DOMAIN, "scene", scene, schema=SCENE_SCHEMA)
    hass.services.async_register(DOMAIN, "music", music, schema=MUSIC_SCHEMA)
    hass.services.async_register(DOMAIN, "resume_schedule", resume_schedule, schema=vol.Schema({}))
    hass.services.async_register(DOMAIN, "show_text", show_text, schema=TEXT_SCHEMA)
    hass.services.async_register(DOMAIN, "show_image", show_image, schema=IMAGE_SCHEMA)
    hass.services.async_register(DOMAIN, "show_pixels", show_pixels, schema=PIXELS_SCHEMA)
    hass.services.async_register(DOMAIN, "show_clock", show_clock, schema=CLOCK_SCHEMA)
    hass.services.async_register(DOMAIN, "show_live", show_live, schema=LIVE_SCHEMA)
    hass.services.async_register(DOMAIN, "show_home", show_home, schema=HOME_SCHEMA)
    hass.services.async_register(DOMAIN, "stop", stop, schema=vol.Schema({CURTAIN: cv.string}))
    hass.services.async_register(DOMAIN, "settings", settings, schema=SETTINGS_SCHEMA)
    hass.services.async_register(
        DOMAIN, "speed_test", speed_test, schema=SPEED_SCHEMA, supports_response=SupportsResponse.ONLY
    )


# -------------------------------------------------------------------------- websocket
def _ws_engine(hass: HomeAssistant, connection, msg) -> CurtainEngine | None:
    try:
        return resolve_engine(hass, msg.get("curtain"))
    except ServiceValidationError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return None


@websocket_api.websocket_command({vol.Required("type"): "curtain_studio/info"})
@callback
def ws_info(hass: HomeAssistant, connection, msg) -> None:
    connection.send_result(
        msg["id"],
        {
            "version": VERSION,
            "curtains": [e.snapshot() for e in engines(hass).values()],
            "fonts": list(FONTS),
            "profiles": list(PROFILES),
            "orientations": ORIENTATIONS,
            "movements": list(MOVEMENTS),
            "colors": [RAINBOW, *NAMED],
            "scenes": NATIVE_SCENES,
            "scene_names": proto.SCENE_NAMES,
            "categories": CATEGORIES,
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): "curtain_studio/subscribe", vol.Optional("curtain"): str}
)
@callback
def ws_subscribe(hass: HomeAssistant, connection, msg) -> None:
    engine = _ws_engine(hass, connection, msg)
    if engine is None:
        return

    @callback
    def push() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], engine.snapshot()))

    connection.subscriptions[msg["id"]] = engine.add_listener(push)
    connection.send_result(msg["id"])
    push()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "curtain_studio/render",
        vol.Required("kind"): vol.In(["text", "clock"]),
        vol.Optional("text", default=""): str,
        vol.Optional("mode", default="auto"): str,
        vol.Optional("font", default="normal"): vol.In(list(FONTS)),
        vol.Optional("color", default="white"): COLOR,
        vol.Optional("background", default="off"): COLOR,
        vol.Optional("scale", default=1): vol.All(int, vol.Range(1, 2)),
        vol.Optional("step", default=1): vol.All(int, vol.Range(1, 10)),
        vol.Optional("hours_color", default="white"): COLOR,
        vol.Optional("minutes_color", default="yellow"): COLOR,
        vol.Optional("style", default="big"): str,
    }
)
@callback
def ws_render(hass: HomeAssistant, connection, msg) -> None:
    try:
        bg = _bg(msg["background"])
        if msg["kind"] == "clock":
            from homeassistant.util import dt as dt_util  # noqa: PLC0415

            now = dt_util.now()
            frames = [
                render_clock(
                    now.hour,
                    now.minute,
                    hours_color=_color(msg["hours_color"], 255),
                    minutes_color=_color(msg["minutes_color"], 30),
                    bg=bg,
                    style=msg["style"],
                )
            ]
            connection.send_result(msg["id"], {"frames": frames, "mode": "static"})
            return
        color = _color(msg["color"], 255)
        pages = render_static(msg["text"], font=msg["font"], color=color, bg=bg, scale=msg["scale"])
        mode = msg["mode"]
        if mode == "auto":
            mode = "static" if len(pages) == 1 else "scroll"
        if mode == "scroll":
            frames = render_marquee(
                msg["text"], font=msg["font"], color=color, bg=bg, scale=msg["scale"], step=msg["step"]
            )
        else:
            frames = pages if mode == "static" else pages[:1]
        connection.send_result(msg["id"], {"frames": frames, "mode": mode})
    except (ValueError, ServiceValidationError) as err:
        connection.send_error(msg["id"], "invalid", str(err))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "curtain_studio/convert",
        vol.Required("data"): str,
        vol.Optional("fit", default="contain"): vol.In(["contain", "cover", "stretch"]),
        vol.Optional("saturation", default=1.6): vol.Coerce(float),
        vol.Optional("black", default=0.2): vol.Coerce(float),
        vol.Optional("max_frames", default=120): vol.All(int, vol.Range(1, 600)),
        **{vol.Optional(k): v for k, v in IMAGE_TUNING.items()},
    }
)
@websocket_api.async_response
async def ws_convert(hass: HomeAssistant, connection, msg) -> None:
    try:
        raw = await _fetch_image(hass, None, None, msg["data"])
        opts = _image_options(msg)
        frames = await hass.async_add_executor_job(lambda: image_to_frames(raw, **opts))
    except Exception as err:  # noqa: BLE001
        connection.send_error(msg["id"], "invalid", f"Could not read the image: {err}")
        return
    connection.send_result(
        msg["id"], {"frames": [f for f, _ in frames], "durations": [ms for _, ms in frames]}
    )


@websocket_api.websocket_command({vol.Required("type"): "curtain_studio/fetch_image", vol.Required("url"): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_fetch_image(hass: HomeAssistant, connection, msg) -> None:
    """Load an image by address for the page (the same rules as show_image's url)."""
    try:
        raw = await _fetch_image(hass, msg["url"].strip(), None, None)
    except (ServiceValidationError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], {"data": "data:image;base64," + base64.b64encode(raw).decode()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "curtain_studio/play",
        vol.Optional("curtain"): str,
        vol.Required("frames"): [[int]],
        vol.Optional("durations"): [vol.Coerce(float)],
        vol.Optional("hold", default=0): vol.Coerce(float),
        vol.Optional("loops", default=0): vol.All(int, vol.Range(0, 1000)),
        vol.Optional("movement", default="still"): MOVEMENT,
        vol.Optional("speed", default=40): vol.All(int, vol.Range(0, 100)),
        vol.Optional("delta", default=True): bool,
    }
)
@websocket_api.async_response
async def ws_play(hass: HomeAssistant, connection, msg) -> None:
    engine = _ws_engine(hass, connection, msg)
    if engine is None:
        return
    try:
        frames = [validate_frame(f) for f in msg["frames"]]
        durations = msg.get("durations")
        plan = [
            (f, (durations[i] / 1000.0) if durations and i < len(durations) else msg["hold"])
            for i, f in enumerate(frames)
        ]
        await engine.play_frames(
            plan,
            loops=msg["loops"] if len(plan) > 1 else 1,
            movement=msg["movement"],
            speed=msg["speed"],
            delta=msg["delta"],
            job="drawing" if len(plan) == 1 else "animation",
        )
    except Exception as err:  # noqa: BLE001
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"], {"frames": len(frames)})


from .ws import EXTRA_WS  # noqa: E402


# ------------------------------------------------------------------------------ setup
async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    data = hass.data.setdefault(DOMAIN, {})
    data.setdefault("engines", {})
    library = Library(hass)
    await library.async_load()
    data["library"] = library
    scheduler = Scheduler(hass)
    await scheduler.async_load()
    data["scheduler"] = scheduler
    await _register_services(hass)
    for cmd in (ws_info, ws_subscribe, ws_render, ws_convert, ws_fetch_image, ws_play, *EXTRA_WS):
        websocket_api.async_register_command(hass, cmd)

    async def _start_scheduler(_event=None) -> None:
        scheduler.start()

    if hass.state is CoreState.running:
        await _start_scheduler()
    else:
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _start_scheduler)
    hass.bus.async_listen_once("homeassistant_stop", lambda _e: scheduler.shutdown())
    frontend_dir = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(frontend_dir), False)]
    )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_COMPONENT,
        module_url=f"{STATIC_URL}/panel.js?v={await hass.async_add_executor_job(_frontend_hash)}",
        sidebar_title="Curtain Studio",
        sidebar_icon="mdi:string-lights",
        require_admin=True,
        embed_iframe=False,
    )
    return True


def _frontend_hash() -> str:
    """Short fingerprint of the page files, so browsers never run a stale copy."""
    import hashlib

    digest = hashlib.sha1()
    for path in sorted((Path(__file__).parent / "frontend").glob("*.js")):
        digest.update(path.read_bytes())
    return f"{VERSION}-{digest.hexdigest()[:10]}"


def hello_fairy_entry(hass: HomeAssistant, address: str) -> ConfigEntry | None:
    """An enabled Hello Fairy Bluetooth Lights entry for the same curtain, if any.

    Two integrations cannot share one curtain: each would hold its own
    Bluetooth connection and they would interrupt each other.
    """
    for other in hass.config_entries.async_entries(HF_DOMAIN):
        ids = {str(other.unique_id or "").upper(), str(other.data.get(CONF_ADDRESS, "")).upper()}
        if address in ids and other.disabled_by is None:
            return other
    return None


def _entry_orientation(entry: ConfigEntry) -> str:
    value = entry.options.get(CONF_ORIENTATION, DEFAULT_ORIENTATION)
    return value if value in ORIENTATIONS else DEFAULT_ORIENTATION


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    address = entry.data[CONF_ADDRESS].upper()
    other = hello_fairy_entry(hass, address)
    if other is not None:
        raise ConfigEntryError(
            f"This curtain is also set up in Hello Fairy Bluetooth Lights ({other.title}). "
            "Disable or remove that entry; both cannot drive one curtain."
        )
    link = CurtainLink(hass, address, entry.title)
    engine = CurtainEngine(hass, link, entry.title)
    engines(hass)[address] = engine
    entry.runtime_data = engine
    engine.orientation = _entry_orientation(entry)

    @callback
    def _store_orientation(orientation: str) -> None:
        hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_ORIENTATION: orientation})

    engine.on_orientation = _store_orientation

    async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
        # Set from the options flow; a change made on the page is already applied.
        await engine.set_orientation(_entry_orientation(entry))

    entry.async_on_unload(entry.add_update_listener(_options_updated))
    link.start()

    @callback
    def _device_details() -> None:
        info = link.info
        if info is None or getattr(link, "_registered_info", None) == info:
            return
        link._registered_info = info  # noqa: SLF001
        registry = dr.async_get(hass)
        if hasattr(registry, "async_get_device_by_identifier"):
            device = registry.async_get_device_by_identifier((DOMAIN, address), entry.entry_id)
        else:
            device = registry.async_get_device(identifiers={(DOMAIN, address)})
        if device:
            registry.async_update_device(
                device.id, sw_version=info.firmware or None, hw_version=info.model or None
            )

    entry.async_on_unload(link.add_listener(_device_details))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    engine: CurtainEngine = entry.runtime_data
    await engine.stop()
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await engine.link.stop()
        engines(hass).pop(engine.address, None)
    return ok
