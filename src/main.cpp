// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// WS2812 controller for the STM32F103 (Blue Pill)
//  - effects are built into the MCU (effects.cpp)
//  - parameters are changed over USB (virtual COM port, text commands, see usb_cmd.cpp)
//  - controlled with buttons on PB11..PB15 (PB11 = lamp)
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

// ---- Lamp (5th button) and fades ----
// The strip output is a mix of the effect layer and the warm-white lamp layer. Every change of the
// target (effect <-> lamp level <-> off) is a linear cross-fade of g.lampFade * 100 ms.
static bool    lampActive = false;
static uint8_t lampLevel = 0;                              // 1..g.lampCount while active
static bool lampIsFx(uint8_t level) { return level && g.lamp[level - 1].fx != LAMP_FX_NONE; }
static uint8_t  curE = 0, curL[3] = { 0, 0, 0 };           // current output: effect weight, lamp colour
static uint8_t  fromE = 0, fromL[3] = { 0, 0, 0 }, toE = 0, toL[3] = { 0, 0, 0 };   // fade start / target
static uint32_t fadeT0 = 0;
Rgb g_mix[MAX_LEDS];
static Rgb* const mix = g_mix;

// White temperature -> RGB: piecewise linear interpolation of a table (Tanner Helland approximation).
void lamp_temp(uint16_t k, uint8_t* rgb) {
  static const uint16_t K[8] = { 1500, 2000, 2500, 3000, 3500, 4000, 5000, 6500 };
  static const uint8_t C[8][3] = { {255,108,0}, {255,137,14}, {255,159,70}, {255,177,110},
                                   {255,193,141}, {255,206,166}, {255,228,206}, {255,254,250} };
  if (k < K[0]) k = K[0];
  if (k > K[7]) k = K[7];
  uint8_t i = 0;
  while (i < 6 && k > K[i + 1]) i++;
  const int32_t span = K[i + 1] - K[i], pos = (int32_t)k - K[i];
  for (uint8_t c = 0; c < 3; c++) rgb[c] = (uint8_t)(C[i][c] + ((int32_t)C[i + 1][c] - C[i][c]) * pos / span);
}

void lamp_set(uint8_t level) {
  if (level > g.lampCount) level = g.lampCount;
  lampActive = level > 0;
  lampLevel = level;
  g.power = level > 0 ? 1 : 0;
}
void lamp_exit() { lampActive = false; }
uint8_t lamp_level() { return (lampActive && g.power) ? lampLevel : 0; }

static void updateFade(uint32_t now) {
  const bool lampOn = g.power && lampActive;
  const bool fxStep = lampOn && lampIsFx(lampLevel);       // the lamp step shows an effect
  const LampStep* st = lampOn ? &g.lamp[lampLevel - 1] : nullptr;
  uint8_t tE = 0;                                          // effect layer weight
  if (g.power && (!lampActive || fxStep)) tE = fxStep ? (uint8_t)(st->pct * 255 / 100) : 255;
  const uint8_t want = fxStep ? st->fx : g.mode;           // the effect that has to be drawn
  if (tE && want != fx_render_mode()) {                    // another effect: fade out, switch, fade in
    if (curE) tE = 0; else fx_set_render(want);
  }
  uint8_t tL[3] = { 0, 0, 0 };                             // lamp colour target = step colour * step brightness
  if (lampOn && !fxStep)
    for (uint8_t c = 0; c < 3; c++) tL[c] = (uint8_t)(st->rgb[c] * (st->pct * 255 / 100) / 255);
  if (tE != toE || memcmp(tL, toL, 3) != 0) {              // new target: fade from the current state
    fromE = curE; memcpy(fromL, curL, 3); toE = tE; memcpy(toL, tL, 3); fadeT0 = now;
  }
  const uint32_t fadeMs = (uint32_t)g.lampFade * 100;
  uint32_t t = now - fadeT0;
  if (t > fadeMs) t = fadeMs;
  const int32_t div = fadeMs ? (int32_t)fadeMs : 1;
  const int32_t tt = fadeMs ? (int32_t)t : 1;     // 0 = instant
  curE = fromE + ((int32_t)toE - fromE) * tt / div;
  for (uint8_t c = 0; c < 3; c++) curL[c] = fromL[c] + ((int32_t)toL[c] - fromL[c]) * tt / div;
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
      else { g.power = !g.power; lamp_exit(); }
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
    case BTN_LAMP:
      if (ev == EV_SHORT) {                                // off > step 1 > ... > step N > off
        if (g.power && lampActive) lamp_set(lampLevel >= g.lampCount ? 0 : lampLevel + 1);
        else lamp_set(1);                                  // from off, or an effect is running
      } else {
        lamp_set(g.power ? 0 : g.lampCount);               // hold: off; from off: the last step
      }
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
    updateFade(now);

    if (g_safeMode) {
      // Dark, the first LED blinks red (2 Hz), dim: ~3 mA
      memset(px, 0, sizeof(g_px));
      if ((now / 250) & 1) px[0] = { 255, 0, 0 };
      ws_set_current_limit(0);
      ws_show(px, n, 40);
    } else if (now < feedbackUntil) {
      for (uint16_t i = 0; i < n; i++) px[i] = feedbackColor;
      ws_show(px, n, 64);
    } else if (!g.power && curE == 0 && !(curL[0] | curL[1] | curL[2])) {
      memset(px, 0, sizeof(g_px));
      memset(g_mix, 0, sizeof(g_mix));
      ws_show(px, n, 0);
    } else if (g.power && usb_adalight_active()) {
      // Adalight (OpenRGB...): show the last received frame, brightness 255, current limit applies
      ws_set_current_limit(g.curLimit == 255 ? 0 : g.curLimit * 100);
      ws_show(usb_adalight_pixels(), n, 255);
    } else {
      if (curE) fx_render(px, n, dt);
      ws_set_current_limit(g.curLimit == 255 ? 0 : g.curLimit * 100);
      // output = effect * (fade weight * global brightness) + warm white lamp * lamp weight
      const uint32_t eS = (uint32_t)curE * g.brightness / 255;
      const uint32_t lr = curL[0], lg = curL[1], lb = curL[2];
      for (uint16_t i = 0; i < n; i++) {
        uint32_t rr = px[i].r * eS / 255 + lr, gg = px[i].g * eS / 255 + lg, bb = px[i].b * eS / 255 + lb;
        mix[i] = { (uint8_t)(rr > 255 ? 255 : rr), (uint8_t)(gg > 255 ? 255 : gg), (uint8_t)(bb > 255 ? 255 : bb) };
      }
      if ((int32_t)(now - indUntil) < 0) {                 // indication only on the output, not in the effect buffer
        const uint32_t b = g.brightness;
        mix[0] = ((now / 250) & 1) ? Rgb{ (uint8_t)(indColor.r * b / 255), (uint8_t)(indColor.g * b / 255), (uint8_t)(indColor.b * b / 255) } : Rgb{ 0, 0, 0 };
      }
      ws_show(mix, n, 255);
    }
    digitalWrite(STATUS_LED_PIN, (now / 500) & 1);   // heartbeat
  }
}
