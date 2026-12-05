// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// Button handling: debounce, short / long press.
#pragma once
#include "config.h"

enum ButtonId { BTN_MODE, BTN_BRIGHT, BTN_SPEED, BTN_COLOR, BTN_LAMP, BTN_COUNT };
enum ButtonEvent { EV_NONE, EV_SHORT, EV_LONG };

void buttons_init();
// Returns one event per call and fills in the button id.
ButtonEvent buttons_poll(uint32_t now, ButtonId& id);
