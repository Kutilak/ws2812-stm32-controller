// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// Persistent settings (stored in the last flash page).
#pragma once
#include "config.h"

enum { FX_COUNT = 9, FX_SCRIPT = 8 };

#define LAMP_STEPS_MAX 10
#define LAMP_FX_NONE   0xFF
// One lamp step: a colour (fx = LAMP_FX_NONE) or an effect (fx = effect index; it uses the effect's own
// speed / hue / saturation). pct = brightness in percent (for an effect: relative to the global brightness).
struct LampStep { uint8_t fx; uint8_t pct; uint8_t rgb[3]; uint8_t _r; };

struct Settings {
  uint32_t  magic;
  uint16_t  version;
  uint16_t  numLeds;
  uint8_t   mode;
  uint8_t   brightness;
  uint8_t   power;           // 1 = on
  uint8_t   curLimit;        // current limit in units of 100 mA (255 = disabled)
  EffectCfg fx[FX_COUNT];    // settings of every effect
  uint8_t   pal[8][3];       // user palette (effect "Palette")
  uint8_t   lampCount;       // number of lamp steps (1..LAMP_STEPS_MAX)
  uint8_t   lampFade;        // lamp fade time in 0.1 s (0 = instant, default 10 = 1 s)
  uint8_t   _res[2];
  LampStep  lamp[LAMP_STEPS_MAX];
  uint32_t  checksum;
};

extern Settings g;

void settings_defaults();
bool settings_load();        // false = flash empty/corrupt (defaults are loaded)
bool settings_save();
