## WS2812 STM32 Controller

Controller for WS2812 LED strips on an STM32F103 (Blue Pill) with a PC control application.

### What's new in v1.2.0

- **Colour picker** for the hue / saturation of every effect, a per-effect **FADE** (afterglow) slider for Glitter / Twinkle
  (scripts read it as `GLOW`) and an adjustable **lamp fade time** (0–10 s).
- Projects and command export now include the lamp configuration.
- **Note:** the settings format changed - saved settings are reset once when updating from 1.1.x.
- Full list: [CHANGELOG.md](https://github.com/Kutilak/ws2812-stm32-controller/blob/main/CHANGELOG.md)

### Earlier: v1.1.0

- **Lamp mode** on a fifth button (PB11): 1–10 steps, each a colour / white temperature with its own brightness or an
  effect with its own settings, 1 s fades between all states; configurable in the new **Lamp** tab and over USB.
- Compact `HELP` with a link to the repository, safer flash layout, GUI fixes.
- **Note:** the settings format changed - saved settings are reset once when updating from 1.0.0.
- Full list: [CHANGELOG.md](https://github.com/Kutilak/ws2812-stm32-controller/blob/main/CHANGELOG.md)

### Downloads

| File | What it is |
|---|---|
| `WS2812-Controller-GUI-<version>-windows.zip` | **Control application for Windows** - portable, nothing to install |
| `ws2812-stm32-controller-fw-<version>.bin` / `.elf` | **Firmware** for the STM32F103C8 (flash at `0x08000000`) |

### Run the GUI (Windows 10/11)

1. Download and unzip `WS2812-Controller-GUI-…-windows.zip`.
2. Plug the Blue Pill in over USB (Windows uses its built-in USB serial driver) and double-click `WS2812-Controller.exe`.
3. The application connects automatically. Pick the language (English / Czech) at the top right.

The executable is not code-signed, so Windows SmartScreen may show "Windows protected your PC":
click **More info → Run anyway**. Antivirus tools sometimes flag single-file Python programs; the full
source is in this repository.

Prefer to run it from source (any OS with Python 3.9+ and Tk)?

```
pip install pyserial
python tools/ws2812_gui.py
```

### Flash the firmware

- With PlatformIO: `pio run -t upload` (ST-Link), or
- flash the `.bin` to address `0x08000000` with STM32CubeProgrammer / `st-flash write fw.bin 0x08000000`.

Wiring, USB protocol, scripting language, Adalight / OpenRGB and the AI helper are described in the
[README](https://github.com/Kutilak/ws2812-stm32-controller#readme).

### License

MIT with an attribution requirement - see `LICENSE`. Forks and modified versions must credit:

> Based on WS2812 STM32 Controller by Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
