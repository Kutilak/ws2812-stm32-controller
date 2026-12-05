// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// USB CDC text protocol. Every command is one line terminated by a line feed,
// every reply ends with the line "OK" or "ERR <reason>".
#pragma once
#include <stdint.h>

void usb_init();
void usb_poll(void (*onSaved)());

// Adalight (OpenRGB, Hyperion, Prismatik...): frame "Ada" + hi + lo + (hi^lo^0x55) + RGB * (LED count).
// While frames keep arriving (and for 30 s after the last one) Adalight takes priority over effects.
#include "config.h"
bool       usb_adalight_active();
const Rgb* usb_adalight_pixels();       // last complete frame (MAX_LEDS entries)
