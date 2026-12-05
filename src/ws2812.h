// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// WS2812 output driver (TIM4 PWM + DMA).
#pragma once
#include "config.h"

void ws_init();
bool ws_busy();                                        // DMA transfer in progress
void ws_set_current_limit(uint16_t mA);                // 0 = no limit
uint16_t ws_estimated_mA();                            // estimated current of the last frame (after limiting)
bool ws_limiting();                                    // the last frame was dimmed by the limiter
void ws_show(const Rgb* px, uint16_t n, uint8_t brightness);  // non-blocking (only waits for the previous transfer)
