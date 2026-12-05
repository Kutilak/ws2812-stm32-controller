# WS2812 STM32 Controller v1.1.0

*[Česky](README.cs.md) · English*

A WS2812 (NeoPixel) LED strip controller for the STM32F103 (Blue Pill): effects are built into the
MCU, they are tuned over USB, controlled with four buttons, extended with **your own effects written
as small scripts (also by an AI chat)** and the strip can be driven by OpenRGB through the Adalight protocol.

Author: **Tomáš Stránský** – https://github.com/Kutilak/ws2812-stm32-controller · License: MIT with attribution requirement
(see [License and attribution](#license-and-attribution)).

## Features

- 8 built-in effects + 1 user-script slot (fireworks with physics by default)
- Every effect has its own speed / hue / saturation; global brightness, LED count (1–128), 8-colour palette
- Settings are saved to flash (automatically 10 s after the last change)
- **Scripting language** compiled in the MCU - effects such as comet, rain, meteors, aurora, fireworks
- **AI helper:** a ready-made guide + prompt builder so any AI chat can write effects for you
- **GUI** (Windows/Python): control, lamp editor, live preview, script editor, files & backup, Adalight test; English / Czech; light / dark theme
- **Adalight** USB mode (OpenRGB, Hyperion, ...)
- **Lamp** button: 1–10 steps, each a colour / white temperature with its own brightness or an effect, adjustable fade time (default 1 s)
- Software **current limiter**, **sleep timer**, **safe mode** (hold a button at start-up)

## Download

Get the latest **portable Windows GUI** (`WS2812-Controller-GUI-…-windows.zip`, nothing to install) and the
**firmware** (`.bin` / `.elf`) from the [Releases page](https://github.com/Kutilak/ws2812-stm32-controller/releases/latest).
Unzip, plug in the board and run `WS2812-Controller.exe` (Windows may show a SmartScreen notice because the
file is not code-signed: *More info → Run anyway*). On other systems run it from source (see [GUI](#gui)).

## Wiring

| Signal | Pin | Note |
|---|---|---|
| WS2812 DIN | PB6 (TIM4_CH1 + DMA) | a 3.3 V → 5 V level shifter (74AHCT125) is recommended, common ground |
| MODE button | PB12 → GND | short: next effect, long: on/off (hold at start-up: safe mode) |
| BRIGHT button | PB13 → GND | short: brightness 8/32/64/128/255, long: sleep timer on/cancel |
| SPEED button | PB14 → GND | cycles the speed of the current effect |
| COLOR button | PB15 → GND | short: hue +32, long: **save to flash** (green flash) |
| LAMP button | PB11 → GND | lamp (1–10 steps): short: off → step 1 → … → last step → off, long: off (from off: last step) |
| USB | PA11/PA12 | some Blue Pill boards have a wrong pull-up R10 (1.5 kΩ → 1.8 kΩ) |

Power the strip from its own 5 V supply (about 60 mA per LED at full white) and connect the grounds.

## Effects

| # | Effect | # | Effect |
|---|---|---|---|
| 0 | Solid | 5 | Twinkle |
| 1 | Rainbow | 6 | Fire |
| 2 | ColorCycle | 7 | Palette (8 user colours) |
| 3 | Chase | 8 | Script (user script, default fireworks) |
| 4 | Glitter | | |

## Build and flash

```powershell
git clone https://github.com/Kutilak/ws2812-stm32-controller.git
cd ws2812-stm32-controller
```

```powershell
pio run
pio run -t upload
```

Uses PlatformIO (STM32duino, USB CDC), ST-Link upload. **Windows:** `ar.exe` in the toolchain fails on a very
long project path - keep the project in a short path (e.g. `C:\w\ws2812`).

The chip reports 64 kB of flash; the firmware must stay below `0xF400` (the last 3 kB hold the script and the
settings). The long AI guides therefore live in the GUI / `docs`, not in the firmware.

## USB protocol

Connect with a terminal (115200, anything - it is USB CDC), `python tools/ws2812_ctl.py COMx`, or the GUI.
A command is one text line, the reply ends with `OK` or `ERR ...`. `HELP` prints the command list, `HELP AI` the effect-script guide for AIs.

```
VERSION                   firmware name, version, author, license
GET                       print all settings
MODE <0..8>               select the effect
POWER <0|1>               off / on
BRIGHT <0..255>           global brightness
LEDS <1..128>             number of LEDs
SPEED|HUE|SAT <v> [fx]    parameter of the current or the given effect
FADE <1..255> [fx]        afterglow length of Glitter / Twinkle (128 = normal; script constant GLOW)
PAL <0..7> <RRGGBB>       palette colour
CURRLIMIT <mA>            current limit (0 = off)
LAMP <0..10>              lamp off / step 1..N
LAMP COUNT <1..10>        number of lamp steps
LAMP FADE <0..100>        fade time between lamp states in 0.1 s (default 10 = 1 s)
LAMP STEP <n> COLOR <RRGGBB> [%] | TEMP <K> [%] | FX <0..8> [%] | PCT <%>   define step n: colour / white temperature / effect + brightness
SLEEP [minutes]           sleep timer (SLEEP 0 cancels)
SAFE <0|1>                safe mode
ADALIGHT <0|1>            accept Adalight frames
SAVE | LOAD | RESET | REBOOT
PIXELS                    current LED colours (debugging)
PROG BEGIN/END/ABORT/RUN/STATUS/CLEAR, PROG DEMO [FIREWORKS|WAVES]   scripts
HELP | HELP AI            guides
```

Example: `MODE 7`, `PAL 0 FF0000`, `PAL 1 0000FF`, `SPEED 200`, `SAVE`.

## Your own effects (scripts) and AI

The MCU contains a small scripting language. The script body runs once per frame and has variables `a..z`,
memory `M[0..127]`, constants (`DT`, `T`, `N`, `SPEED`, `HUE`, `SAT`, `GLOW`) and drawing commands (`PIXH`, `ADDH`, `FADE`, ...).

1. Send `HELP AI` to the MCU (or use [docs/ai_guide_full.txt](docs/ai_guide_full.txt), or the GUI's **AI helper** tab)
   and paste the result into an AI chat.
2. Ask for an effect ("slow blue waves", "fireworks with two-colour bursts", ...).
3. The AI returns a `PROG BEGIN … PROG END` block. Paste it into the GUI / terminal
   (or save it and run `python tools/ws2812_ctl.py COM4 --prog effect.txt`).
4. The MCU compiles it, stores it to flash and runs it. On an error it answers `ERR line N: …` - give that to the AI.

Limits: 500 instructions, 20 000 steps per frame (an endless loop cannot hang the MCU).
The advanced guide for AIs is [tools/ai_advanced_guide.txt](tools/ai_advanced_guide.txt); tested examples
(comet, rain, meteors, aurora, breathe) are in [tools/examples/](tools/examples/).

## GUI

`tools/ws2812_gui.py` (Windows: double-click `tools/start_gui.bat`; needs Python and `pip install pyserial`).

- **Control** - effect, speed / hue / saturation (with a colour picker) / fade per effect, brightness, LED count, current limit, sleep timer,
  safe mode, palette editor, save to the MCU memory, factory defaults, live strip preview.
- **Lamp** - fade time (0–10 s), number of steps (1–10); every step is a colour (picker or white temperature slider) with its own brightness, or an
  effect with its brightness; buttons to show a step; presets for the temperature of all colour steps.
- **Script** - editor with syntax highlighting and line numbers, examples, upload (F5); `ERR line N` is highlighted in the editor.
- **AI helper** - builds the prompt (basic guide from the MCU + advanced guide + tested examples + strip details,
  optionally the current script and the last error) and copies it; paste the AI reply back and the GUI extracts the code.
- **Files & memory** - read settings from the MCU, save / load a project (`.json` with settings and script), export as commands.
  Every uploaded script is kept in `~/.ws2812_gui/scripts` (the MCU stores no source text).
- **Adalight / OpenRGB** - instructions, a rainbow test and a **speed test** (each baud rate 115200 … 1 000 000 for 5 s, paced like a serial line; recommends the highest rate without errors); **Console** - raw communication; **About** - version, author, license.

The language (English / Czech) is switched at the top right and remembered. Self-test against a device:
`python tools/ws2812_gui.py --selftest COM4`. Export the full AI guide: `--export-ai-guide FILE`.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## Adalight (OpenRGB, Hyperion, ...)

The MCU understands the Adalight protocol: frame `Ada` + `hi` + `lo` + `hi^lo^0x55` + `RGB × (((hi<<8)|lo)+1)`.
Once a frame arrives the picture from the PC overrides the effects (brightness 255, the current limit applies);
30 s without frames = back to the effect. `ADALIGHT 0|1` disables / enables reception.
In OpenRGB add an Adalight device (the MCU's COM port, LED count = the MCU's LED count); the GUI must be
disconnected because only one program can use the port. Verified with a custom frame sender, not with a real OpenRGB.

## Lamp

A fifth button (PB11 → GND) turns the strip into a lamp with **1–10 steps** (default 3). Every change of state is a 1 s fade.

| Action | Result |
|---|---|
| short press, strip off | step 1 |
| short press at step *k* | step *k+1* |
| short press at the last step | off |
| hold, any lit state (also an effect) | off |
| hold, strip off | the last step |

A step is either a **colour** (any RGB colour or a white temperature of 1500–6500 K) with its own brightness, or an
**effect** with its own settings (the speed / hue / saturation of that effect; the step brightness is then relative to the
global brightness). Defaults: three warm-white steps at 5 / 20 / 70 %. Changing between two different effects fades
out and in again (1 s each). A short press while an effect is running switches to step 1; selecting an effect (MODE button
or `MODE n`) leaves the lamp.

Configure it in the GUI (*Lamp* tab) or over USB (saved to flash): `LAMP COUNT 5`, `LAMP STEP 1 COLOR FF8C2D 5`,
`LAMP STEP 2 TEMP 3000 20`, `LAMP STEP 4 FX 6 100` (effect 6 = Fire), `LAMP STEP 2 PCT 30`, `LAMP 3` (show step 3), `LAMP 0` (off).
At high brightness the strip draws a lot of current (a white 120-LED strip at 70 % about 25 mA per LED), so the default
`CURRLIMIT 2000` dims it - raise it if your supply allows.

## Current limiter

The firmware estimates the strip current (20 mA per R/G/B channel at full level + 1 mA idle per LED) and dims the
whole frame when `CURRLIMIT` (default 2000 mA, `0` = off) is exceeded, so colours keep their ratio. `GET` shows
`CURRENT` (an estimate, not a measurement) and `LIMITING`. Powered from USB only? Use about `CURRLIMIT 400`.

## Safe mode

If a wrong current limit, brightness or script makes the strip unusable, **hold the MODE button (PB12) while
resetting / connecting power**. The strip stays dark and only the **first LED blinks red** (dim). Buttons are
disabled, USB works: fix `CURRLIMIT`, `BRIGHT`, `LEDS`, `PROG CLEAR`, `RESET` …, save and `REBOOT` (or `SAFE 0`).
Flashing through ST-Link always works.

## Sleep timer

A **long press of BRIGHT** starts a timer: the first LED blinks green for 10 s and after **30 minutes** the strip turns
off (a second long press cancels, the first LED blinks red for 2 s). Turn it back on with the MODE button.
Over USB: `SLEEP [minutes]`; `GET` shows the remaining time. The timer is not stored; the strip is always on after start-up.

## Project structure

- `src/` firmware: `ws2812.cpp` (TIM4 PWM + DMA driver, current limiter), `effects.cpp`, `script.cpp` (compiler + interpreter),
  `usb_cmd.cpp` (protocol, Adalight), `buttons.cpp`, `settings.cpp` (flash), `main.cpp`
- `tools/` `ws2812_gui.py` (GUI), `ws2812_i18n.py` (translations), `ws2812_ctl.py` (command line), `ai_advanced_guide.txt`, `examples/`
- `docs/` AI guides (`help_ai.txt`, `ai_guide_full.txt`)

## License and attribution

Free **MIT license with an attribution requirement** (file [LICENSE](LICENSE)). You may use, modify and distribute the
software free of charge, also commercially. Every fork, modification or derivative work (source and binary) must
**credit the original software "WS2812 STM32 Controller", its author Tomáš Stránský and the link https://github.com/Kutilak/ws2812-stm32-controller**
- in its documentation (README) and in the program information (the GUI's About tab, the firmware's `VERSION` command).
This sentence is enough:

> Based on WS2812 STM32 Controller by Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller

Modified versions must be marked as modified and must not be presented as the original software.
