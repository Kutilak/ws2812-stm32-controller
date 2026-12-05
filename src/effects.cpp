// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
#include <Arduino.h>
#include <string.h>
#include "effects.h"
#include "script.h"

const char* const FX_NAMES[FX_COUNT] = {
  "Solid", "Rainbow", "ColorCycle", "Chase", "Glitter", "Twinkle", "Fire", "Palette", "Script"
};

static uint32_t phase = 0;                // accumulator, rate = speed * dt
static uint8_t  heat[MAX_LEDS];
static uint16_t fireAcc = 0;
static uint8_t  tw[MAX_LEDS];        // sparkle level 0..255
static uint8_t  twUp[MAX_LEDS];       // 1 = brightening, 0 = fading
static uint8_t  renderMode = 0;       // effect drawn by fx_render() (g.mode, or an effect lamp step)

uint8_t fx_render_mode() { return renderMode; }

void fx_set_render(uint8_t mode) {
  if (mode >= FX_COUNT) mode = 0;
  renderMode = mode;
  phase = 0;
  fireAcc = 0;
  memset(heat, 0, sizeof(heat));
  memset(tw, 0, sizeof(tw));
  memset(twUp, 0, sizeof(twUp));
  script_reset();
}

void fx_set_mode(uint8_t mode) {
  if (mode >= FX_COUNT) mode = 0;
  g.mode = mode;
  fx_set_render(mode);
  lamp_exit();
}

Rgb hsv2rgb(uint8_t h, uint8_t s, uint8_t v) {
  uint8_t region = h / 43;
  uint8_t rem = (uint8_t)((h - region * 43) * 6);
  uint8_t p = (v * (255 - s)) >> 8;
  uint8_t q = (v * (255 - ((s * rem) >> 8))) >> 8;
  uint8_t t = (v * (255 - ((s * (255 - rem)) >> 8))) >> 8;
  switch (region) {
    case 0:  return { v, t, p };
    case 1:  return { q, v, p };
    case 2:  return { p, v, t };
    case 3:  return { p, q, v };
    case 4:  return { t, p, v };
    default: return { v, p, q };
  }
}

static inline uint8_t qsub8(uint8_t a, uint8_t b) { return a > b ? a - b : 0; }
static inline uint8_t qadd8(uint8_t a, uint8_t b) { return (a + b > 255) ? 255 : a + b; }

// Per-frame step for a fade whose normal (fade = 128) step is 'base': a longer fade = a smaller step.
static inline uint8_t fadeStep(uint16_t base, uint8_t fade) {
  uint16_t s = (uint16_t)(base * 128u / (fade ? fade : 1));
  return s < 1 ? 1 : (s > 255 ? 255 : (uint8_t)s);
}

static inline void fade(Rgb* px, uint16_t n, uint8_t keep) {   // keep/256 remains
  for (uint16_t i = 0; i < n; i++) {
    px[i].r = (px[i].r * keep) >> 8;
    px[i].g = (px[i].g * keep) >> 8;
    px[i].b = (px[i].b * keep) >> 8;
  }
}

static Rgb lerp(const uint8_t* a, const uint8_t* b, uint8_t f) {
  return { (uint8_t)(a[0] + (((int)b[0] - a[0]) * f >> 8)),
           (uint8_t)(a[1] + (((int)b[1] - a[1]) * f >> 8)),
           (uint8_t)(a[2] + (((int)b[2] - a[2]) * f >> 8)) };
}

static Rgb heatColor(uint8_t t) {          // black -> red -> yellow -> white
  uint8_t t192 = (uint8_t)((t * 191u) >> 8);
  uint8_t ramp = (t192 & 0x3F) << 2;
  if (t192 & 0x80) return { 255, 255, ramp };
  if (t192 & 0x40) return { 255, ramp, 0 };
  return { ramp, 0, 0 };
}

void fx_render(Rgb* px, uint16_t n, uint32_t dt) {
  const EffectCfg& c = g.fx[renderMode];
  phase += (uint32_t)c.speed * dt;

  switch (renderMode) {
    case 0:  // Solid
      for (uint16_t i = 0; i < n; i++) px[i] = hsv2rgb(c.hue, c.sat, 255);
      break;

    case 1: {  // Rainbow
      uint8_t off = (uint8_t)(c.hue + (phase >> 10));
      for (uint16_t i = 0; i < n; i++) px[i] = hsv2rgb(off + (uint8_t)((i * 256UL) / n), c.sat, 255);
      break;
    }
    case 2: {  // ColorCycle - all LEDs share one colour
      Rgb col = hsv2rgb((uint8_t)(c.hue + (phase >> 10)), c.sat, 255);
      for (uint16_t i = 0; i < n; i++) px[i] = col;
      break;
    }
    case 3: {  // Chase (every 3rd LED)
      uint8_t step = (phase >> 13) % 3;
      Rgb col = hsv2rgb(c.hue, c.sat, 255);
      for (uint16_t i = 0; i < n; i++) px[i] = (i % 3 == step) ? col : Rgb{0, 0, 0};
      break;
    }
    case 4: {  // Glitter - solid background (default blue) with short sharp sparkles
      // FADE = length of the sparkle afterglow. The background is a fixed, fairly bright colour. A random LED flashes to (almost) white
      // and quickly fades back to the background. SPEED = sparkle rate and length.
      uint8_t fall = fadeStep(12 + c.speed / 5, c.fade);   // fade per frame (quick fade-out)
      uint8_t chance = 1 + c.speed / 30;                // probability per 10000 per frame and LED
      Rgb base = hsv2rgb(c.hue, c.sat, 150);
      Rgb peak = hsv2rgb(c.hue, c.sat / 4, 255);
      uint8_t a[3] = { base.r, base.g, base.b };
      uint8_t b[3] = { peak.r, peak.g, peak.b };
      for (uint16_t i = 0; i < n; i++) {
        if (tw[i]) tw[i] = qsub8(tw[i], fall);
        else if (random(10000) < chance) tw[i] = 255;
        px[i] = lerp(a, b, (uint8_t)((tw[i] * tw[i]) >> 8));
      }
      break;
    }
    case 5: {  // Twinkle - blue background with gentle slow twinkling
      // Base: dim colour (default blue). Every LED now and then smoothly
      // brightens towards a lighter colour and slowly fades.
      uint8_t fall = fadeStep(c.speed / 20 ? c.speed / 20 : 1, c.fade);
      uint8_t rise = fall * 2;
      uint8_t chance = 1 + c.speed / 40;               // per mille per frame and LED
      Rgb base = hsv2rgb(c.hue, c.sat, 70);
      Rgb peak = hsv2rgb(c.hue, c.sat / 2, 220);
      for (uint16_t i = 0; i < n; i++) {
        if (twUp[i]) {
          if (tw[i] + rise >= 255) { tw[i] = 255; twUp[i] = 0; } else tw[i] += rise;
        } else if (tw[i] > 0) {
          tw[i] = qsub8(tw[i], fall);
        } else if (random(1000) < chance) {
          twUp[i] = 1;
        }
        uint8_t a[3] = { base.r, base.g, base.b };
        uint8_t b[3] = { peak.r, peak.g, peak.b };
        px[i] = lerp(a, b, tw[i]);
      }
      break;
    }
    case 6: {  // Fire (Fire2012)
      fireAcc += c.speed;
      while (fireAcc >= 128) {
        fireAcc -= 128;
        for (uint16_t i = 0; i < n; i++)
          heat[i] = qsub8(heat[i], random(0, ((55 * 10) / n) + 2));
        for (uint16_t k = n - 1; k >= 2; k--)
          heat[k] = (heat[k - 1] + heat[k - 2] + heat[k - 2]) / 3;
        if (random(255) < 120) {
          uint8_t y = random(n < 7 ? n : 7);
          heat[y] = qadd8(heat[y], random(160, 255));
        }
      }
      for (uint16_t i = 0; i < n; i++) px[i] = heatColor(heat[i]);
      break;
    }
    case 8:  // user script
      script_frame(px, n, dt);
      break;

    case 7: {  // Palette - smooth blend of the user colours
      uint16_t off = (uint16_t)(phase >> 4);
      for (uint16_t i = 0; i < n; i++) {
        uint16_t pos = (uint16_t)(((uint32_t)i << 16) / n) + off;
        uint8_t seg = pos >> 13;
        uint8_t frac = (pos >> 5) & 0xFF;
        px[i] = lerp(g.pal[seg], g.pal[(seg + 1) & 7], frac);
      }
      break;
    }
  }
}
