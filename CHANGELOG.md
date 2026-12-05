# Changelog

## 1.2.0

### Added
- **Colour picker** for HUE / SAT of the selected effect (Control tab), next to the sliders.
- **FADE** parameter per effect (`FADE <1..255> [fx]`, slider in the GUI, 128 = normal, larger = longer): the length of the
  sparkle afterglow of Glitter and Twinkle; scripts read it as the constant `GLOW` (`FADE` is already a script statement).
- **Lamp fade time** (`LAMP FADE <0..100>` in 0.1 s, default 10 = 1 s, 0 = instant) with a slider in the Lamp tab.
- GUI: **dark mode** (checkbox at the top right; follows the Windows setting on first start, then remembered; `--theme light|dark`).
- GUI projects and the command export now include the lamp (steps, count, fade time) and FADE.

- GUI: **Adalight speed test** (Adalight tab): every baud rate from 115200 to 1 000 000 is tested for 5 s with frames paced like a
  serial line of that speed; a rate passes when every frame arrives undamaged and the last frame is shown correctly. The highest
  passing rate is recommended. `GET` reports `bad=` (damaged Adalight frames) next to `frames=`.

### Fixed
- **Adalight** no longer gets stuck after a damaged / interrupted stream: the "Ada" header is found anywhere in the
  stream (checksum-guarded), absurd frame sizes are rejected, binary garbage no longer triggers error replies (a host that
  does not read the port, like OpenRGB, could block the MCU), and USB writes time out after 100 ms.

### Changed
- Settings format version 7: **saved settings are reset once** when updating from 1.1.x.

## 1.1.0

### Added
- **Lamp** on a fifth hardware button (PB11): 1–10 steps (default 3: warm white 5 / 20 / 70 %). A step is a colour
  (RGB or white temperature 1500–6500 K) with its own brightness, or an effect with its own settings. Every change of
  state is a 1 s fade; changing between two different effects fades out and in. Short press: off → step 1 → … → last
  step → off; hold: off (from off: the last step).
- USB: `LAMP <0..10>`, `LAMP COUNT <n>`, `LAMP STEP <n> COLOR|TEMP|FX|PCT ...`; `GET` prints `LAMP`, `LAMPCOUNT`, `LAMPSTEPn`.
- GUI: a **Lamp** tab (step rows with colour picker, temperature slider, effect list and brightness).
- Firmware safeguard: a script is never saved if the firmware image would reach the script pages.
- `PIXELS` (and the GUI live preview) shows the real output including brightness and the lamp.

### Changed
- `HELP` is a compact command list with a link to the repository (frees about 3 kB of flash); `HELP AI` is unchanged.
- Settings format version 6: **saved settings are reset once** when updating from 1.0.0 (save your setup as a project
  in the GUI first if you want to restore it).

### Fixed
- GUI: Tk calls Scale commands late, which could rewrite a lamp colour when the window opened; slider handlers now act
  only on real user changes (covered by the self-test).

## 1.0.0

- First release: 8 built-in effects + a script slot (default fireworks), USB text protocol, scripting language compiled in
  the MCU, AI helper and guides, GUI (English / Czech), Adalight (OpenRGB), current limiter, sleep timer, safe mode,
  autosave to flash.
