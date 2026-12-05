// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// Hardware configuration and global constants.
#pragma once
#include <stdint.h>

// ---------- Version / identity ----------
#define FW_NAME     "WS2812 STM32 Controller"
#define FW_VERSION  "1.2.0"
#define FW_AUTHOR   "Tomas Stransky"
#define FW_URL      "https://github.com/Kutilak/ws2812-stm32-controller"

// ---------- Hardware ----------
// WS2812 data: PB6 = TIM4_CH1 (DMA1 channel 7, 5 V tolerant). A 3.3 V -> 5 V level shifter
// (74HCT125 / 74AHCT1G125) is recommended.
#define BTN_MODE_PIN    PB12   // short: next effect, long: power on/off
#define BTN_BRIGHT_PIN  PB13   // short: brightness (cycles), long: sleep timer on/off
#define BTN_SPEED_PIN   PB14   // short: speed (cycles)
#define BTN_COLOR_PIN   PB15   // short: hue +32, long: SAVE to flash
#define BTN_LAMP_PIN    PB11   // lamp: short: off > 5% > 20% > 70% > off, long: off (from off: 70%)
// Buttons switch to GND (internal pull-up).
#define STATUS_LED_PIN  PC13   // Blue Pill LED (active low)

// ---------- Limits ----------
#define MAX_LEDS        128    // RAM: MAX_LEDS * 48 B DMA buffer
#define DEFAULT_LEDS    120
#define FRAME_MS        16     // ~60 fps

// WS2812 current estimate: ~20 mA per channel (R/G/B) at full level, ~1 mA idle per LED.
#define MA_PER_CHANNEL  20
#define MA_IDLE_PER_LED 1
#define DEFAULT_CURRENT_LIMIT_100MA 20   // 2000 mA; 255 = limit disabled

#define LONG_PRESS_MS   700
#define DEBOUNCE_MS     30

// Last 1 kB flash page holds the settings (the F103C8 guarantees 64 kB).
#define SETTINGS_ADDR   0x0800FC00UL
// User script (bytecode): 2 pages = 2 kB right below the settings. Firmware must stay < 0xF400.
#define SCRIPT_ADDR     0x0800F400UL

struct Rgb { uint8_t r, g, b; };

extern bool g_safeMode;   // safe mode (main.cpp)

// Sleep timer (main.cpp): the strip turns off after SLEEP_DEFAULT_MIN minutes.
#define SLEEP_DEFAULT_MIN 30
void     sleep_timer_set(uint16_t minutes);   // 0 = cancel
uint32_t sleep_timer_remaining_s();           // 0 = inactive

// Lamp (5th button): warm white, 1 s cross-fade between all states.
void    lamp_temp(uint16_t kelvin, uint8_t* rgb);   // white temperature -> RGB (1000..10000 K)
void    lamp_set(uint8_t level);   // 0 = off, 1..lampCount = lamp step
void    lamp_exit();               // leave the lamp (an effect is selected)
uint8_t lamp_level();              // 0 = lamp not active

struct EffectCfg {
  uint8_t speed;   // 1..255
  uint8_t hue;     // 0..255
  uint8_t sat;     // 0..255 (0 = white)
  uint8_t fade;    // 1..255: length of the fade / afterglow (128 = normal, higher = slower)
};
