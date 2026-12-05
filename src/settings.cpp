// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
#include <Arduino.h>
#include <string.h>
#include "settings.h"

#define SETTINGS_MAGIC   0x57533231UL   // "WS21"
#define SETTINGS_VERSION 7

Settings g;

static uint32_t calcChecksum(const Settings& s) {
  const uint8_t* p = (const uint8_t*)&s;
  uint32_t a = 1, b = 0;                       // Adler-32 without the last word
  for (size_t i = 0; i < sizeof(Settings) - sizeof(uint32_t); i++) {
    a = (a + p[i]) % 65521; b = (b + a) % 65521;
  }
  return (b << 16) | a;
}

void settings_defaults() {
  memset(&g, 0, sizeof(g));
  g.magic = SETTINGS_MAGIC;
  g.version = SETTINGS_VERSION;
  g.numLeds = DEFAULT_LEDS;
  g.mode = 4;          // Glitter
  g.brightness = 80;
  g.power = 1;
  g.curLimit = DEFAULT_CURRENT_LIMIT_100MA;
  for (int i = 0; i < FX_COUNT; i++) g.fx[i] = { 128, 0, 255, 128 };
  const uint8_t spd[FX_COUNT] = { 128, 30, 25, 30, 60, 40, 70, 30, 128 };
  for (int i = 0; i < FX_COUNT; i++) g.fx[i].speed = spd[i];
  g.fx[3].hue = 85;    // Chase: green
  g.fx[4].hue = 160;   // Glitter: blue
  g.fx[5].hue = 160;   // Twinkle: blue background
  static const uint8_t pal[8][3] = {
    {255,0,0},{255,100,0},{255,220,0},{0,255,0},{0,255,200},{0,0,255},{160,0,255},{255,0,120}
  };
  memcpy(g.pal, pal, sizeof(pal));
  g.lampCount = 3;
  g.lampFade = 10;
  for (int s = 0; s < LAMP_STEPS_MAX; s++) g.lamp[s] = { LAMP_FX_NONE, 100, { 255, 140, 45 }, 0 };   // warm white
  g.lamp[0].pct = 5; g.lamp[1].pct = 20; g.lamp[2].pct = 70;
}

bool settings_load() {
  const Settings* f = (const Settings*)SETTINGS_ADDR;
  if (f->magic == SETTINGS_MAGIC && f->version == SETTINGS_VERSION &&
      f->checksum == calcChecksum(*f) && f->numLeds >= 1 && f->numLeds <= MAX_LEDS &&
      f->mode < FX_COUNT && f->lampCount >= 1 && f->lampCount <= LAMP_STEPS_MAX && f->lampFade <= 100) {
    memcpy(&g, f, sizeof(g));
    if (g.curLimit == 0) g.curLimit = DEFAULT_CURRENT_LIMIT_100MA;   // older save without a limit
    return true;
  }
  settings_defaults();
  return false;
}

bool settings_save() {
  g.magic = SETTINGS_MAGIC;
  g.version = SETTINGS_VERSION;
  g.checksum = calcChecksum(g);

  // Whole structure padded to 16 bit
  static uint16_t buf[(sizeof(Settings) + 1) / 2];
  memset(buf, 0xFF, sizeof(buf));
  memcpy(buf, &g, sizeof(g));

  HAL_FLASH_Unlock();
  FLASH_EraseInitTypeDef er = { FLASH_TYPEERASE_PAGES, FLASH_BANK_1, SETTINGS_ADDR, 1 };
  uint32_t pageErr = 0;
  bool ok = (HAL_FLASHEx_Erase(&er, &pageErr) == HAL_OK);
  for (size_t i = 0; ok && i < sizeof(buf) / 2; i++) {
    ok = (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, SETTINGS_ADDR + i * 2, buf[i]) == HAL_OK);
  }
  HAL_FLASH_Lock();
  return ok && memcmp((const void*)SETTINGS_ADDR, &g, sizeof(g)) == 0;
}
