// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
#include <Arduino.h>
#include "buttons.h"

static const uint32_t PINS[BTN_COUNT] = { BTN_MODE_PIN, BTN_BRIGHT_PIN, BTN_SPEED_PIN, BTN_COLOR_PIN, BTN_LAMP_PIN };

struct BtnState {
  bool stable;          // debounced: true = pressed
  bool raw;
  uint32_t rawSince;
  uint32_t pressedAt;
  bool longFired;
};
static BtnState st[BTN_COUNT];

void buttons_init() {
  for (int i = 0; i < BTN_COUNT; i++) {
    pinMode(PINS[i], INPUT_PULLUP);
    st[i] = {};
  }
}

ButtonEvent buttons_poll(uint32_t now, ButtonId& id) {
  for (int i = 0; i < BTN_COUNT; i++) {
    BtnState& b = st[i];
    bool pressed = digitalRead(PINS[i]) == LOW;
    if (pressed != b.raw) { b.raw = pressed; b.rawSince = now; }

    if (b.raw != b.stable && now - b.rawSince >= DEBOUNCE_MS) {
      b.stable = b.raw;
      if (b.stable) {
        b.pressedAt = now;
        b.longFired = false;
      } else if (!b.longFired) {          // release after a short press
        id = (ButtonId)i;
        return EV_SHORT;
      }
    }
    if (b.stable && !b.longFired && now - b.pressedAt >= LONG_PRESS_MS) {
      b.longFired = true;
      id = (ButtonId)i;
      return EV_LONG;
    }
  }
  return EV_NONE;
}
