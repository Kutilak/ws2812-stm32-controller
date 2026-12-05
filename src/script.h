// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
#pragma once
#include "config.h"

// Small scripting language for user effects (effect no. 8 "Script").
// The source text is compiled to bytecode (RPN), stored in flash and executed every frame.

#define SCRIPT_MAX_OPS    500     // max instructions after compilation (limit: 2 kB flash = 510)
#define SCRIPT_MEM        128     // array M[0..127]
#define SCRIPT_MAX_STEPS  20000   // instruction limit per frame

// --- compilation (line by line) ---
void        script_begin();                     // start a new program
bool        script_line(const char* line);      // false = error (see script_error)
bool        script_end();                       // finish compilation, check blocks
void        script_set_error(const char* msg);  // force an error (e.g. line too long)
const char* script_error();                     // "line N: message"
bool        script_load_source(const char* src);// compile a whole text (demo)

// --- storage ---
bool script_save();      // bytecode -> flash
bool script_load();      // flash -> RAM (false = no valid program in flash)
void script_erase();     // erase the program from flash

// --- execution ---
void        script_reset();                              // restart (variables = 0, INIT = 1)
void        script_frame(Rgb* px, uint16_t n, uint32_t dtMs);
const char* script_runtime_status();                     // "ok" or the last runtime error
uint16_t    script_op_count();

// Built-in demos
extern const char SCRIPT_DEMO_FIREWORKS[];
extern const char SCRIPT_DEMO_WAVES[];
