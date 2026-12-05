// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// WS2812 controller for the STM32F103 (Blue Pill)
//  - effects are built into the MCU (effects.cpp)
//  - parameters are changed over USB (virtual COM port, text commands, see usb_cmd.cpp)
//  - controlled with buttons on PB12..PB15
#include <Arduino.h>
#include <string.h>
#include <stddef.h>
#include "config.h"
#include "settings.h"
#include "effects.h"
#include "ws2812.h"
#include "buttons.h"
#include "usb_cmd.h"
#include "script.h"

// Safe mode: activated by holding the MODE button at start-up (or by the SAFE 1 command).
// The strip stays dark, only the first LED blinks red (dim); USB (settings, scripts) keeps working.
bool g_safeMode = false;

Rgb g_px[MAX_LEDS];
static Rgb* const px = g_px;

static uint32_t feedbackUntil = 0;      // colour feedback (saved etc.)
static Rgb feedbackColor;

// ---- Sleep timer: long press of the BRIGHT button (or the SLEEP USB command) ----
// When the time is up the strip turns off (g.power = 0). Turn on again: MODE (short or long press).
// Indication: the first LED blinks green for 10 s after activation (red for 2 s after cancelling).
static bool     sleepActive = false;
static uint32_t sleepEnd = 0;
static uint32_t indUntil = 0;
static Rgb      indColor = { 0, 0, 0 };

void sleep_timer_set(uint16_t minutes) {
  uint32_t now = millis();
  if (minutes == 0) {
    if (!sleepActive) return;
    sleepActive = false;
    indColor = { 255, 0, 0 };
    indUntil = now + 2000;
    return;
  }
  sleepActive = true;
  sleepEnd = now + (uint32_t)minutes * 60000UL;
  indColor = { 0, 255, 0 };
  indUntil = now + 10000;
}

uint32_t sleep_timer_remaining_s() {
  if (!sleepActive) return 0;
  int32_t d = (int32_t)(sleepEnd - millis());
  return d > 0 ? (uint32_t)d / 1000 : 0;
}

// Autosave: after AUTOSAVE_MS without a settings change the state is saved to flash
// (the active effect and its parameters are then used at start-up).
#define AUTOSAVE_MS   10000
#define CMP_SIZE      offsetof(Settings, checksum)    // the checksum is not part of the comparison
static Settings seen;      // last seen state (change detection)
static Settings stored;    // state that is stored in flash
static uint32_t lastChange = 0;

static void autosave(uint32_t now) {
  if (memcmp(&g, &seen, CMP_SIZE) != 0) {          // the user changed something
    memcpy(&seen, &g, sizeof(g));
    lastChange = now;
  } else if (memcmp(&g, &stored, CMP_SIZE) != 0 && now - lastChange >= AUTOSAVE_MS) {
    settings_save();                                // silent write (no blinking)
    memcpy(&stored, &g, sizeof(g));                 // do not retry endlessly even on error
    memcpy(&seen, &g, sizeof(g));
  }
}

static const uint8_t BRIGHT_STEPS[] = { 8, 32, 64, 128, 255 };
static const uint8_t SPEED_STEPS[]  = { 16, 48, 96, 160, 240 };

static uint8_t nextStep(const uint8_t* steps, uint8_t count, uint8_t cur) {
  for (uint8_t i = 0; i < count; i++) if (steps[i] > cur) return steps[i];
  return steps[0];
}

static void flash(Rgb c, uint32_t ms) {
  feedbackColor = c;
  feedbackUntil = millis() + ms;
}

static void onSaved() { memcpy(&stored, &g, sizeof(g)); flash({0, 255, 0}, 250); }

static void handleButtons(uint32_t now) {
  ButtonId id;
  ButtonEvent ev = buttons_poll(now, id);
  if (ev == EV_NONE) return;

  switch (id) {
    case BTN_MODE:
      if (ev == EV_SHORT) {
        g.power = 1;
        fx_set_mode((g.mode + 1) % FX_COUNT);
      }
      else g.power = !g.power;
      break;
    case BTN_BRIGHT:
      if (ev == EV_SHORT) g.brightness = nextStep(BRIGHT_STEPS, sizeof(BRIGHT_STEPS), g.brightness);
      else sleep_timer_set(sleepActive ? 0 : SLEEP_DEFAULT_MIN);   // long: sleep timer on/cancel
      break;
    case BTN_SPEED:
      g.fx[g.mode].speed = nextStep(SPEED_STEPS, sizeof(SPEED_STEPS), g.fx[g.mode].speed);
      break;
    case BTN_COLOR:
      if (ev == EV_SHORT) g.fx[g.mode].hue += 32;
      else { if (settings_save()) onSaved(); else flash({255, 0, 0}, 400); }
      break;
    default: break;
  }
}

void setup() {
  pinMode(STATUS_LED_PIN, OUTPUT);
  digitalWrite(STATUS_LED_PIN, HIGH);
  settings_load();
  if (!script_load()) script_load_source(SCRIPT_DEMO_FIREWORKS);   // no stored script: built-in demo
  g.power = 1;                 // always on after start
  fx_set_mode(g.mode);
  memcpy(&seen, &g, sizeof(g));
  memcpy(&stored, &g, sizeof(g));
  buttons_init();
  // MODE button held at start (at least 60 ms) = safe mode
  g_safeMode = true;
  for (uint8_t i = 0; i < 6; i++) {
    if (digitalRead(BTN_MODE_PIN) != LOW) { g_safeMode = false; break; }
    delay(10);
  }
  usb_init();
  ws_init();
  if (g_safeMode) {                       // turn the strip off immediately (LEDs keep their last state after a reset)
    memset(px, 0, sizeof(g_px));
    ws_show(px, g.numLeds, 0);
  }
  randomSeed(analogRead(PA1));
}

void loop() {
  static uint32_t lastFrame = 0;
  uint32_t now = millis();

  if (!g_safeMode) handleButtons(now);
  usb_poll(onSaved);
  autosave(now);

  if (sleepActive && (int32_t)(now - sleepEnd) >= 0) {   // sleep timer: time is up
    sleepActive = false;
    g.power = 0;
  }

  if (now - lastFrame >= FRAME_MS && !ws_busy()) {
    uint32_t dt = now - lastFrame;
    lastFrame = now;
    uint16_t n = g.numLeds;

    if (g_safeMode) {
      // Dark, the first LED blinks red (2 Hz), dim: ~3 mA
      memset(px, 0, sizeof(g_px));
      if ((now / 250) & 1) px[0] = { 255, 0, 0 };
      ws_set_current_limit(0);
      ws_show(px, n, 40);
    } else if (now < feedbackUntil) {
      for (uint16_t i = 0; i < n; i++) px[i] = feedbackColor;
      ws_show(px, n, 64);
    } else if (!g.power) {
      memset(px, 0, sizeof(g_px));
      ws_show(px, n, 0);
    } else if (usb_adalight_active()) {
      // Adalight (OpenRGB...): show the last received frame, brightness 255, current limit applies
      ws_set_current_limit(g.curLimit == 255 ? 0 : g.curLimit * 100);
      ws_show(usb_adalight_pixels(), n, 255);
    } else {
      fx_render(px, n, dt);
      ws_set_current_limit(g.curLimit == 255 ? 0 : g.curLimit * 100);
      Rgb keep = px[0];                                    // indication only on the output, not in the effect buffer
      if ((int32_t)(now - indUntil) < 0) px[0] = ((now / 250) & 1) ? indColor : Rgb{ 0, 0, 0 };
      ws_show(px, n, g.brightness);
      px[0] = keep;
    }
    digitalWrite(STATUS_LED_PIN, (now / 500) & 1);   // heartbeat
  }
}
