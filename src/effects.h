// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// Built-in effects.
#pragma once
#include "config.h"
#include "settings.h"

extern const char* const FX_NAMES[FX_COUNT];
extern Rgb g_mix[MAX_LEDS];                             // final output (effect + lamp, PIXELS command)
extern Rgb g_px[MAX_LEDS];                              // current frame (for debugging, PIXELS command)

void fx_set_mode(uint8_t mode);                         // change effect (resets its state)
void fx_set_render(uint8_t mode);                       // render another effect without changing g.mode (lamp step)
uint8_t fx_render_mode();                               // the effect that fx_render() draws
void fx_render(Rgb* px, uint16_t n, uint32_t dtMs);     // render one frame into px
Rgb  hsv2rgb(uint8_t h, uint8_t s, uint8_t v);
