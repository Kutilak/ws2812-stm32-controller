// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// WS2812 driver: TIM4_CH1 (PB6) PWM + DMA1 channel 7 (TIM4_UP), 800 kHz @ 72 MHz.
// DMA writes CCR1 on every update event -> no interrupts, USB is not disturbed.
#include <Arduino.h>
#include "ws2812.h"

#define TIM_ARR      89     // 72 MHz / 90 = 800 kHz (1.25 us)
#define T0H          29     // ~0.40 us
#define T1H          58     // ~0.80 us
#define RESET_SLOTS  64     // 64 * 1.25 us = 80 us low (reset >= 50 us)

static uint16_t dmaBuf[MAX_LEDS * 24 + RESET_SLOTS];
static volatile bool running = false;
static uint16_t limit_mA = 0;
static uint16_t lastEst_mA = 0;
static bool     limiting = false;

void ws_set_current_limit(uint16_t mA) { limit_mA = mA; }
uint16_t ws_estimated_mA() { return lastEst_mA; }
bool ws_limiting() { return limiting; }

void ws_init() {
  RCC->APB2ENR |= RCC_APB2ENR_IOPBEN | RCC_APB2ENR_AFIOEN;
  RCC->APB1ENR |= RCC_APB1ENR_TIM4EN;
  RCC->AHBENR  |= RCC_AHBENR_DMA1EN;

  // PB6: alternate function push-pull, 50 MHz (TIM4_CH1)
  GPIOB->CRL = (GPIOB->CRL & ~(0xFUL << 24)) | (0xBUL << 24);

  TIM4->PSC   = 0;
  TIM4->ARR   = TIM_ARR;
  TIM4->CCR1  = 0;
  TIM4->CCMR1 = TIM_CCMR1_OC1M_1 | TIM_CCMR1_OC1M_2 | TIM_CCMR1_OC1PE;  // PWM mode 1, preload
  TIM4->CCER  = TIM_CCER_CC1E;
  TIM4->CR1   = TIM_CR1_ARPE;

  DMA1_Channel7->CPAR = (uint32_t)&TIM4->CCR1;
  DMA1_Channel7->CMAR = (uint32_t)dmaBuf;
}

bool ws_busy() {
  return running && (DMA1_Channel7->CNDTR != 0);
}

static void ws_stop() {
  DMA1_Channel7->CCR &= ~DMA_CCR_EN;
  TIM4->DIER &= ~TIM_DIER_UDE;
  TIM4->CR1  &= ~TIM_CR1_CEN;
  TIM4->CCR1  = 0;                    // output low
  running = false;
}

void ws_show(const Rgb* px, uint16_t n, uint8_t brightness) {
  if (n > MAX_LEDS) n = MAX_LEDS;
  while (ws_busy()) { }               // finish the previous frame
  if (running) ws_stop();

  // Current estimate: sum of channels * brightness * 20 mA / 255 (+ idle current). Brightness is reduced above the limit.
  uint32_t sum = 0;
  for (uint16_t i = 0; i < n; i++) sum += px[i].r + px[i].g + px[i].b;
  const uint32_t idle = (uint32_t)n * MA_IDLE_PER_LED;
  uint32_t scaleQ = (uint32_t)brightness + 1;                           // 0..256
  uint32_t active = (sum * scaleQ * MA_PER_CHANNEL) / (256UL * 255UL);  // mA without idle current
  limiting = false;
  if (limit_mA && active + idle > limit_mA) {
    uint32_t allowed = limit_mA > idle ? limit_mA - idle : 0;
    scaleQ = scaleQ * allowed / active;                                 // active > 0 (otherwise the limit would not be exceeded)
    active = allowed;
    limiting = true;
  }
  lastEst_mA = (uint16_t)(active + idle);

  uint16_t* p = dmaBuf;
  const uint16_t scale = (uint16_t)scaleQ;
  for (uint16_t i = 0; i < n; i++) {
    uint8_t g = (px[i].g * scale) >> 8;
    uint8_t r = (px[i].r * scale) >> 8;
    uint8_t b = (px[i].b * scale) >> 8;
    uint32_t grb = ((uint32_t)g << 16) | ((uint32_t)r << 8) | b;   // GRB order, MSB first
    for (int8_t bit = 23; bit >= 0; bit--) *p++ = (grb >> bit) & 1 ? T1H : T0H;
  }
  for (uint8_t i = 0; i < RESET_SLOTS; i++) *p++ = 0;
  uint16_t total = (uint16_t)(p - dmaBuf);

  // DMA: memory -> CCR1, 16 bit, memory increment
  DMA1_Channel7->CCR &= ~DMA_CCR_EN;
  DMA1->IFCR = DMA_IFCR_CGIF7;
  DMA1_Channel7->CMAR  = (uint32_t)dmaBuf;
  DMA1_Channel7->CNDTR = total;
  DMA1_Channel7->CCR   = DMA_CCR_MINC | DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_0 | DMA_CCR_DIR | DMA_CCR_PL_1;

  TIM4->CNT = 0;
  TIM4->EGR = TIM_EGR_UG;
  TIM4->SR  = 0;
  DMA1_Channel7->CCR |= DMA_CCR_EN;
  TIM4->DIER |= TIM_DIER_UDE;         // DMA request on update event
  TIM4->CR1  |= TIM_CR1_CEN;
  running = true;
}
