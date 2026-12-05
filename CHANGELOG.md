# Changelog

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
