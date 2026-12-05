// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// Persistent settings (stored in the last flash page).
#pragma once
#include "config.h"

enum { FX_COUNT = 9, FX_SCRIPT = 8 };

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
  uint8_t   lampRGB[3][3];   // colour of each of the three lamp steps
  uint8_t   lampPct[3];      // brightness of the three lamp steps in percent (1..100)
  uint32_t  checksum;
};

extern Settings g;

void settings_defaults();
bool settings_load();        // false = flash empty/corrupt (defaults are loaded)
bool settings_save();
