# Curtain Studio for Hello Fairy

A standalone Home Assistant integration and page for the **Hello Fairy 20×20 LED curtain** (400 pixels, Bluetooth).
It gives you a light entity, animated effects, a picture gallery, text and clocks, drawing, image/GIF upload,
a library with playlists, and a weekly scheduler. Everything runs locally in Home Assistant, with no cloud and no phone app.

![Effects](docs/effects.gif)

Curtain Studio talks to the curtain itself, through Home Assistant's Bluetooth (a local adapter or an ESPHome Bluetooth proxy).
No other integration is needed.

## What you get

- **A light entity.** On/off, colour, brightness, and every effect and built-in scene in its effect list. It works in dashboards, voice assistants and scenes.
- **Automatic discovery.** Home Assistant finds the curtain over Bluetooth and offers to set it up.
- **A sidebar page, "Curtain Studio".** A live preview of the curtain, with tabs for everything below. It works on a phone too.
- **34 effects.** Aurora, fire, plasma, fireworks, galaxy, ocean sunset, rotating 3D cube, kaleidoscope, aquarium, heartbeat, meteors, Matrix rain, Game of Life and more.
  - Waving flags: EU with rotating stars, Poland, Ukraine, Germany, France, Italy, Sweden, Norway, UK, USA, rainbow.
  - Each effect has its own settings (palette, colour, speed, density…). The preview animates in the browser before anything is sent.
- **69 gallery pictures and small animations.** Christmas, hearts, weather, food, animals, icons, flags.
- **Text.** Static pages, scrolling text, or a short word the curtain scrolls by itself. Two fonts, Polish letters included.
- **Clock and live text.** Any template, for example the outdoor temperature or PV power, refreshed on an interval.
- **Draw.** Pen, line, rectangle, fill and picker tools, undo/redo, and several frames with onion skin. Live mode sends each stroke to the curtain.
- **Image / GIF.** Paste, drop or give a URL. You get fit, zoom, pan, rotate, mirror, saturation, black/white points and hue, with a live preview. Animated GIFs keep their frames.
- **The curtain's own 106 built-in scenes and its music mode,** one click each.
- **Library.** Save anything you made, mark favourites, rename, and edit again later.
- **Playlists.** Run library items in a row, each for its own time, looped or shuffled.
- **Scheduler.** Weekly rules: days of the week, from/until a time or sunrise/sunset ± minutes, what to show, and the brightness.
  - The first matching rule wins. A fallback runs when nothing matches.
  - A timeline shows the week. Showing something by hand pauses the schedule until the next rule change, or until you press *Resume*.
- **Entities and services** for automations: show text, an effect or a library item from any automation, script or voice assistant.

![More effects](docs/effects-more.gif)

![Gallery](docs/gallery.gif)

## Requirements

- Home Assistant 2025.1 or newer. Tested on 2026.12.
- Bluetooth in Home Assistant: a local adapter or an ESPHome Bluetooth proxy near the curtain.
  - Pictures go out in 242-byte messages, so the link needs an MTU of at least 245. ESPHome proxies negotiate 512.
  - Curtain Studio checks this and tells you if the link is too small.
- A **Hello Fairy 20×20** curtain. Tested with firmware 4.7.2. Other sizes and string lights are not supported.
- The Hello Fairy phone app must not be connected at the same time: the curtain takes one connection.

## Install

### HACS (custom repository)

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/lucco669/ha-curtain-studio`, type **Integration**.
2. Find **Curtain Studio for Hello Fairy**, then **Download**.
3. Restart Home Assistant.

### Manual

Copy `custom_components/curtain_studio` into your `config/custom_components/` folder, then restart Home Assistant.

## Set up

1. Home Assistant usually discovers the curtain by itself: Settings → Devices & services shows it under *Discovered*.
   - Otherwise: **Add integration** → *Curtain Studio for Hello Fairy*, then pick the curtain from the list.
2. Open **Curtain Studio** in the sidebar (admins only), or use the new *Curtain Studio* light.

### Coming from Hello Fairy Bluetooth Lights?

Two integrations can't drive one curtain: each holds its own Bluetooth connection.
Disable or remove the curtain's entry in *Hello Fairy Bluetooth Lights* first. Curtain Studio refuses to start while that entry is active.

## The page

![Curtain Studio page](docs/page.jpg)

| Tab | What it does |
| --- | --- |
| Effects | Animated effects with their settings and a live preview |
| Gallery | Pictures and small animations, by category, with search |
| Text | Static / scrolling / native text, colours, fonts |
| Image | Upload, paste or link a picture or GIF and adjust it |
| Draw | Pixel editor with frames; *Live* sends while you draw |
| Clock | Clock styles, plus live templates (weather, sensors…) |
| Built-in | The curtain's 106 own scenes and the music mode |
| Library | Saved items, favourites, playlists |
| Schedule | Weekly rules, sunrise/sunset, fallback, timeline |
| Settings | Speed profile, real-speed preview, speed test, automation examples |

The bar at the bottom always shows what is ready to send. Choose a duration ("until stopped", 5 min, 1 h…),
then **Save** it to the library or **Show** it on the curtain.

## Automations

Every service takes an optional `curtain`: a Bluetooth address or the Hello Fairy light entity. Leave it empty if you have one curtain.

```yaml
# Show a library item (or a playlist) for an hour
action: curtain_studio.play
data:
  item: "Evening aurora"
  duration: 3600
```

```yaml
# An effect with settings
action: curtain_studio.show_effect
data:
  effect: flag
  params: { flag: eu, wave: 2 }
  duration: 600
```

```yaml
# Text with a colour
action: curtain_studio.show_text
data:
  text: "Dinner! 🍝"
  mode: scroll
  color: orange
```

```yaml
# Live value, refreshed every minute
action: curtain_studio.show_live
data:
  template: "{{ states('sensor.outdoor_temperature') | round(0) }}°"
  interval: 60
```

Other services:
- `show_picture`, `show_image` (URL or file path), `show_pixels`, `show_clock`
- `scene` (built-in 1–106), `music`
- `stop`, `resume_schedule`, `settings`, `speed_test`

The full field list is in *Developer tools → Actions*.

Entities (one device per curtain):
- *Curtain Studio* light: on/off, colour, brightness, effects and built-in scenes
- *Schedule* switch
- *Now showing* and *Status* sensors
- *Brightness* number
- *Message* text, *Text mode* and *Text colour* selects. Typing into *Message* shows it.
- *Stop* and *Show clock* buttons
- *Speed profile* select

## How fast is it?

The curtain is a Bluetooth device, and every changed pixel costs airtime.

- A full repaint of a busy frame takes about 1–1.3 s.
- A frame where only a few pixels change takes a fraction of that.

That is why the effects are made to change only part of the picture each frame. It is also why some motion (scrolling, waves) is done by the curtain itself.

- *Settings → Speed test* measures your own setup. Results depend on the distance to the adapter or proxy.
- *Real-speed preview* makes the browser preview run at the speed the curtain actually reaches.

Limits of the hardware:
- No per-pixel brightness. Every LED is either a colour at full saturation, white, or off.
- One brightness for the whole curtain.
- The curtain doesn't report its pixels back, so the preview shows what Curtain Studio sent.

## Notes

- The library, playlists and schedule are stored in Home Assistant's `.storage` and are part of your backups.
- *Settings → Devices & services → Curtain Studio → Download diagnostics* shows the Bluetooth link (adapter, MTU, signal), the curtain's firmware and what it reports. Attach it to bug reports.

## Credits

- [nzrutman/hello_fairy_ble](https://github.com/nzrutman/hello_fairy_ble): its published protocol notes made the picture upload possible. Curtain Studio uses its own code.
- Built by @lucco669 with Claude.

Issues and pull requests are welcome.

## Licence

MIT. See [LICENSE](LICENSE).
