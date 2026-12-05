// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
#include <Arduino.h>
#include <string.h>
#include <strings.h>
#include <stdlib.h>
#include <stdio.h>
#include "usb_cmd.h"
#include "settings.h"
#include "effects.h"
#include "script.h"
#include "ws2812.h"

#define HOST SerialUSB
#define LINE_MAX_CHARS 160

static char line[LINE_MAX_CHARS];
static uint8_t len = 0;
static bool overflow = false;       // the line was longer than the buffer
static bool lineOverflow = false;   // same for the line being processed

// Script upload mode (PROG BEGIN ... PROG END)
static bool uploading = false;
static uint32_t lastRx = 0;

static bool     adaEnabled = true;     // Adalight: frame reception enabled (see below)
static uint32_t adaFrames = 0;         // number of received frames

void usb_init() {
  HOST.begin();
}

static bool parseInt(const char* s, long lo, long hi, long& out) {
  if (!s) return false;
  char* end;
  long v = strtol(s, &end, 10);
  if (end == s || *end) return false;
  if (v < lo || v > hi) return false;
  out = v;
  return true;
}

static void printStatus() {
  HOST.println("VERSION=" FW_VERSION);
  HOST.printf("MODE=%u (%s)\n", g.mode, FX_NAMES[g.mode]);
  HOST.printf("POWER=%u\nBRIGHT=%u\nLEDS=%u\n", g.power, g.brightness, g.numLeds);
  if (g.curLimit == 255) HOST.println("CURRLIMIT=0 (off)");
  else HOST.printf("CURRLIMIT=%u mA\n", g.curLimit * 100);
  HOST.printf("CURRENT=%u mA (estimate)%s\n", ws_estimated_mA(), ws_limiting() ? " LIMITING" : "");
  HOST.printf("SAFE=%u\n", g_safeMode ? 1 : 0);
  uint32_t sl = sleep_timer_remaining_s();
  if (sl) HOST.printf("SLEEP=%um%02us\n", (unsigned)(sl / 60), (unsigned)(sl % 60)); else HOST.println("SLEEP=off");
  HOST.printf("ADALIGHT=%s active=%u frames=%u\n", adaEnabled ? "on" : "off", usb_adalight_active() ? 1 : 0, (unsigned)adaFrames);
  for (int i = 0; i < FX_COUNT; i++) {
    HOST.printf("FX%d %-10s SPEED=%u HUE=%u SAT=%u\n", i, FX_NAMES[i], g.fx[i].speed, g.fx[i].hue, g.fx[i].sat);
  }
  for (int i = 0; i < 8; i++) HOST.printf("PAL%d=%02X%02X%02X\n", i, g.pal[i][0], g.pal[i][1], g.pal[i][2]);
}

// Sends text in small chunks (the CDC buffer is small); waits a moment when the buffer is full.
static void out(const char* p) {
  size_t n = strlen(p);
  uint32_t deadline = millis() + 500;
  while (n) {
    size_t chunk = n > 48 ? 48 : n;
    size_t w = HOST.write((const uint8_t*)p, chunk);
    p += w; n -= w;
    if (!w) { if ((int32_t)(millis() - deadline) > 0) return; delay(1); }
  }
}

// What the parameters mean for each effect.
static const char* const FX_DESC[FX_COUNT] = {
  "one colour; HUE/SAT = colour, SPEED unused",
  "rainbow across the strip; SPEED = scroll rate, HUE = base offset, SAT = saturation",
  "whole strip changes colour; SPEED = rate, HUE = start, SAT = saturation",
  "running dots (every 3rd LED); HUE/SAT = colour, SPEED = rate",
  "solid background (default blue) with short sharp sparkles; HUE/SAT = colour, SPEED = sparkle rate",
  "dim background with gentle twinkling; HUE/SAT = colour (default blue), SPEED = twinkle rate",
  "flames; SPEED = rate, HUE/SAT unused",
  "smooth blend of the 8 user palette colours (PAL); SPEED = rate",
  "user script (PROG ...); the script reads SPEED/HUE/SAT (default: fireworks)"
};

static void printHelp() {
  char b[160];
  out(
    "=== " FW_NAME " v" FW_VERSION " - programming guide ===\n"
    "(guide for an AI that writes new effects: HELP AI)\n"
    "\n"
    "CONNECTION\n"
    "  USB CDC (virtual COM port), the baud rate does not matter (e.g. 115200 8N1).\n"
    "  When a port is opened a stray byte may reach the MCU: send an empty line (\\n) first\n"
    "  and discard any reply (an ERR).\n"
    "\n"
    "PROTOCOL\n"
    "  Text, ASCII. Command = one line terminated by \\n (\\r is ignored), max 159 characters.\n"
    "  Commands are case-insensitive, arguments are separated by spaces.\n"
    "  The MCU answers EVERY non-empty command with optional data lines and, last, one of:\n"
    "    OK              command succeeded\n"
    "    ERR <reason>    error (unknown command, value out of range, ...)\n"
    "  A client therefore reads lines until OK or ERR arrives.\n"
    "  Empty lines are ignored by the MCU (no reply).\n"
    "\n"
    "COMMANDS\n"
    "  HELP                      this guide\n"
    "  HELP AI                   effect-script language guide for an AI (paste into a chat and ask for an effect)\n"
    "  VERSION                   firmware name, version, author, licence\n"
    "  GET                       print all settings (key=value lines)\n"
    "  MODE <0..8>               select the active effect\n"
    "  POWER <0|1>               turn off / on (always 1 after start-up)\n"
    "  BRIGHT <0..255>           global brightness\n"
    "  LEDS <1..128>             number of LEDs on the strip\n"
    "  SPEED <1..255> [effect]   effect speed (higher = faster)\n"
    "  HUE <0..255> [effect]     hue: 0 red, 43 yellow, 85 green, 128 cyan,\n"
    "                            160 blue, 192 violet, 213 magenta\n"
    "  SAT <0..255> [effect]     saturation (0 = white, 255 = full colour)\n"
    "                            SPEED/HUE/SAT without [effect] change the current effect;\n"
    "                            every effect remembers its own values\n"
    "  PAL <0..7> <RRGGBB>       user palette colour, hex without #, e.g. PAL 0 FF8000\n"
    "                            (used by effect 7)\n"
    "  SAVE                      save to flash now\n"
    "  LOAD                      reload the saved settings from flash\n"
    "  RESET                     factory defaults (stored to flash on SAVE / autosave)\n"
    "  CURRLIMIT <0..25400>      current limit in mA (0 = off, default 2000). When the estimated\n"
    "                            current (20 mA per channel) exceeds it, brightness is reduced.\n"
    "                            GET shows CURRENT (estimate) and LIMITING while the limit acts.\n"
    "  SAFE <0|1>                safe mode (strip dark, first LED blinks red); SAFE 0 leaves it\n"
    "  SLEEP [minutes]           sleep timer: the strip turns off after N minutes (default 30); the first\n"
    "                            LED blinks green for 10 s. SLEEP 0 cancels. Same as a long press of BRIGHT.\n"
    "                            Turn back on: MODE button (or POWER 1). GET shows the remaining time.\n"
    "  ADALIGHT <0|1>            accept Adalight frames (OpenRGB, Hyperion); default 1. After a frame\n"
    "                            Adalight overrides effects; 30 s without frames = effect again.\n"
    "                            Frame: 'Ada' hi lo (hi^lo^0x55) then RGB*(((hi<<8)|lo)+1); brightness 255 (limit applies)\n"
    "  REBOOT                    restart the MCU\n"
    "  PIXELS                    current LED colours (RRGGBB, without brightness) - for debugging\n"
    "\n"
    "SCRIPTS (effect 8)\n"
    "  PROG BEGIN                start uploading; the following lines are the script text\n"
    "                            (no reply per line, every line is compiled immediately)\n"
    "  PROG END                  finish: compile, store to flash, run (MODE 8)\n"
    "                            -> OK, or ERR line N: message (the previous script is kept)\n"
    "  PROG ABORT                cancel the upload\n"
    "  PROG RUN                  run the script (MODE 8) from the start\n"
    "  PROG STATUS               instruction count, state, last runtime error\n"
    "  PROG DEMO [FIREWORKS|WAVES]  load and store a built-in demo (default FIREWORKS)\n"
    "  PROG CLEAR                erase the stored script (the fireworks demo returns)\n"
    "\n"
    "EFFECTS\n");
  for (int i = 0; i < FX_COUNT; i++) {
    snprintf(b, sizeof(b), "  %d %-10s %s\n", i, FX_NAMES[i], FX_DESC[i]);
    out(b);
  }
  out(
    "\n"
    "SAFE MODE (when a wrong current limit / script lights the strip up)\n"
    "  Hold the MODE button (PB12) at start-up / reset (or when connecting power). The strip stays\n"
    "  dark, only the FIRST LED blinks red (dim). Buttons are disabled, USB works:\n"
    "  fix the settings (CURRLIMIT, BRIGHT, LEDS, PROG CLEAR, RESET ...), SAVE and REBOOT\n"
    "  (or SAFE 0 to return at once). Changes are saved as usual in safe mode.\n"
    "\n"
    "SAVING\n"
    "  - Changes take effect immediately (RAM only).\n"
    "  - After 10 s without any settings change (USB or buttons) the current state\n"
    "    (active effect + parameters of all effects + brightness + palette + LED count)\n"
    "    is saved to flash automatically and used at the next start-up.\n"
    "  - Saving can be forced with SAVE or a long press of the COLOR button.\n"
    "  - The script is stored separately (PROG END / PROG DEMO).\n"
    "\n"
    "BUTTONS\n"
    "  MODE (PB12)   short: next effect, long: on/off\n"
    "  BRIGHT (PB13) short: brightness (cycles), long: sleep timer on/cancel\n"
    "  SPEED (PB14)  cycles the speed of the current effect\n"
    "  COLOR (PB15)  short: hue +32, long: save\n"
    "\n"
    "EXAMPLE SESSION (-> sent by the PC, <- answered by the MCU)\n"
    "  -> MODE 7\n"
    "  <- OK\n"
    "  -> PAL 0 FF0000\n"
    "  <- OK\n"
    "  -> SPEED 300\n"
    "  <- ERR value\n"
    "\n"
    "PYTHON (pyserial)\n"
    "  s = serial.Serial('COM4', 115200, timeout=1)\n"
    "  s.write(b'\\n'); time.sleep(0.2); s.reset_input_buffer()\n"
    "  s.write(b'MODE 5\\n'); print(s.readline())   # b'OK\\r\\n'\n"
    "  Ready-made client: tools/ws2812_ctl.py, GUI: tools/ws2812_gui.py\n"
    "\n"
    FW_NAME " v" FW_VERSION " - (c) 2026 " FW_AUTHOR ", " FW_URL "\n");
}

// Guide for an AI: complete description of the scripting language.
static void printHelpAI() {
  out(
    "=== LED EFFECT SCRIPT GUIDE (for an AI assistant) ===\n"
    "\n"
    "You are helping the user write a lighting effect for a WS2812 LED strip driven by an\n"
    "STM32 microcontroller. The MCU runs a tiny scripting language. Write a script for the\n"
    "effect the user asks for and answer with ONE code block containing exactly:\n"
    "\n"
    "PROG BEGIN\n"
    "<script lines>\n"
    "PROG END\n"
    "\n"
    "The user copies the block into a serial terminal connected to the MCU. Plain ASCII only,\n"
    "no markdown inside the block (spaces for indentation are fine).\n"
    "If the MCU answers 'ERR line N: ...' the user will paste the error back: fix the script and\n"
    "send the complete corrected block again. N counts lines after 'PROG BEGIN' (comments and blank\n"
    "lines included, first line = 1). After a short explanation in the user's language, tell the\n"
    "user which parameters (SPEED/HUE/SAT) the effect responds to.\n"
    "\n"
    "--- EXECUTION MODEL ---\n"
    "The whole script body runs ONCE PER FRAME (about 60 times per second), from the first line to\n"
    "the last. There is no main loop and no function: you write one frame step.\n"
    "- Variables a..z and the memory array M persist between frames (all start at 0).\n"
    "- The pixel buffer ALSO persists between frames: what you draw stays until you overwrite or\n"
    "  fade it. Use FADE for trails, FILL 0,0,0 for a clean frame.\n"
    "- INIT is 1 only in the first frame after the effect starts (use it for setup), otherwise 0.\n"
    "- DT = milliseconds since the previous frame (about 16), T = milliseconds since start.\n"
    "  Do physics with DT so speed does not depend on the frame rate.\n"
    "- SPEED (1..255, default 128 = normal), HUE (0..255), SAT (0..255) are knobs the user can\n"
    "  change live. Honour SPEED by scaling time: d = MIN(DT, 50) * SPEED / 128, then use d.\n"
    "- N = number of LEDs (small, often 10, max 128). Never hard-code the LED count; scale with N.\n"
    "\n"
    "--- DATA AND EXPRESSIONS ---\n"
    "Only 32-bit signed integers. No floats: use fixed point (e.g. position in 1/256 LED,\n"
    "speed in 1/256 LED per second). Division truncates; x/0 and x%0 give 0. Keep intermediate\n"
    "products below 2 000 000 000 (overflow wraps silently). Literal constants are limited to\n"
    "0..32767 (decimal or 0x hex); build larger numbers like 1000 * 100. Negative via unary minus.\n"
    "Names are case-sensitive:\n"
    "  a..z            26 variables (lowercase single letter)\n"
    "  M[expr]         memory array, indices 0..127 (out of range: reads 0, writes ignored)\n"
    "  N T DT INIT SPEED HUE SAT    read-only values (UPPERCASE)\n"
    "Operators, highest precedence first (C-like): unary - ! ~ ; * / % ; + - ; << >> ;\n"
    "  < > <= >= ; == != ; & ; ^ ; | ; && ; ||   (comparisons and logic give 0 or 1; no short-circuit)\n"
    "Parentheses are allowed. Functions:\n"
    "  RAND(n)         random 0..n-1 (0 if n<=0)\n"
    "  SIN(x)          sine, period 256 (x any integer), result -256..256\n"
    "  SQRT(x)         integer square root\n"
    "  ABS(x) MIN(a,b) MAX(a,b)\n"
    "\n"
    "--- STATEMENTS (one per line, a comment starts with ';') ---\n"
    "  x = expr                    assign variable          M[expr] = expr   assign memory\n"
    "  IF expr ... ELSE ... END    ELSE is optional; any non-zero value is true\n"
    "  WHILE expr ... END          loop while true (there is no BREAK; max 20000 ops per frame)\n"
    "  FOR x = a TO b ... END      x runs a..b inclusive, step 1 (b is evaluated once); max nesting 4\n"
    "  FILL r, g, b                set all pixels (0..255, values are clamped)\n"
    "  FADE k                      multiply all pixels by k/256 (k=256 keeps, 200 gives a short trail)\n"
    "  PIX i, r, g, b              set pixel i (index outside 0..N-1 is ignored, so no bounds checks needed)\n"
    "  ADD i, r, g, b              add to pixel i with saturation (overlapping sparks add up)\n"
    "  PIXH i, h, s, v             set pixel from HSV, all 0..255 (hue 0 red, 43 yellow, 85 green,\n"
    "                              128 cyan, 170 blue, 213 magenta; h wraps around)\n"
    "  ADDH i, h, s, v             add an HSV colour to pixel i\n"
    "Arguments are separated by commas. Blocks (IF/WHILE/FOR) nest up to 8 deep. A line has at most\n"
    "159 characters. No strings, no functions/subroutines, no BREAK, no 'x += 1' (write x = x + 1).\n"
    "Global brightness is applied by the controller afterwards; you only describe the colours.\n"
    "\n"
    "--- LIMITS ---\n"
    "The compiled program may have at most 500 instructions (roughly 3 to 8 per simple statement;\n"
    "the fireworks example below uses most of it, so keep effects compact - use loops and M[] tables).\n"
    "\n"
    "--- STYLE ---\n"
    "Make it smooth and pleasant: draw moving things with sub-LED precision (keep a position in\n"
    "1/256 LED, i = pos >> 8, f = pos & 255, then ADDH i with brightness (255-f) and ADDH i+1\n"
    "with brightness f). Use FADE for soft trails, gamma-like brightness (v*v/256) for fades,\n"
    "small RAND() variations for a natural feel, and physics (velocity, gravity, drag) for motion.\n"
    "\n"
    "--- EXAMPLE 1: slow blue waves ---\n"
    "PROG BEGIN\n");
  out(SCRIPT_DEMO_WAVES);
  out(
    "PROG END\n"
    "\n"
    "--- EXAMPLE 2: fireworks with physics (rocket, burst, drag, gravity, several burst types) ---\n"
    "PROG BEGIN\n");
  out(SCRIPT_DEMO_FIREWORKS);
  out(
    "PROG END\n"
    "=== END OF GUIDE ===\n");
}

// ===== Adalight: "Ada" + hi + lo + (hi ^ lo ^ 0x55) + RGB * (((hi << 8) | lo) + 1) =====
#define ADA_TIMEOUT_MS 30000
static uint8_t  adaMatch = 0;        // how many characters of "Ada" at the line start already match
static uint8_t  adaState = 0;        // 0 = text, 1 = header, 2 = frame data
static uint8_t  adaHdr[3];
static uint8_t  adaHdrPos = 0;
static uint32_t adaTotal = 0, adaGot = 0;          // bytes in the frame: expected / received
static uint32_t adaByteMs = 0, adaFrameMs = 0;
static Rgb      adaStage[MAX_LEDS];  // frame being received
static Rgb      adaShow[MAX_LEDS];   // last complete frame

bool usb_adalight_active() { return adaEnabled && adaFrames && (millis() - adaFrameMs) < ADA_TIMEOUT_MS; }
const Rgb* usb_adalight_pixels() { return adaShow; }

// Handles one header/data byte of a frame. Returns true when the byte was consumed.
static bool adaFeed(uint8_t ch, uint32_t now) {
  if (adaState == 1) {
    adaHdr[adaHdrPos++] = ch;
    if (adaHdrPos == 3) {
      adaState = 0;
      if (adaHdr[2] == (uint8_t)(adaHdr[0] ^ adaHdr[1] ^ 0x55)) {
        adaTotal = ((((uint32_t)adaHdr[0] << 8) | adaHdr[1]) + 1) * 3;
        adaGot = 0;
        adaState = 2;
        memset(adaStage, 0, sizeof adaStage);
      }
    }
    adaByteMs = now;
    return true;
  }
  if (adaState == 2) {
    if (adaGot < (uint32_t)MAX_LEDS * 3) ((uint8_t*)adaStage)[adaGot] = ch;   // extra LEDs are dropped
    adaByteMs = now;
    if (++adaGot >= adaTotal) {
      adaState = 0;
      memcpy(adaShow, adaStage, sizeof adaShow);
      adaFrames++;
      adaFrameMs = now;
    }
    return true;
  }
  return false;
}

static void printPixels() {
  char b[16];
  const Rgb* src = usb_adalight_active() ? adaShow : g_px;
  HOST.print("PIXELS");
  for (uint16_t i = 0; i < g.numLeds; i++) {
    snprintf(b, sizeof b, " %02X%02X%02X", src[i].r, src[i].g, src[i].b);
    out(b);
  }
  HOST.println();
}

// After a failed upload restores the last valid program (from flash, otherwise the demo).
static void restoreProgram() {
  if (!script_load()) script_load_source(SCRIPT_DEMO_FIREWORKS);
}

static bool isCmd(const char* t, const char* cmd) {
  while (*t == ' ' || *t == '\t') t++;
  size_t n = strlen(cmd);
  if (strncasecmp(t, cmd, n)) return false;
  t += n;
  while (*t == ' ' || *t == '\t' || *t == '\r') t++;
  return *t == 0;
}

static void finishUpload() {
  uploading = false;
  if (script_end()) {
    if (script_save()) {
      fx_set_mode(FX_SCRIPT);
      HOST.printf("PROG %u/%d ops, saved\n", script_op_count(), SCRIPT_MAX_OPS);
      HOST.println("OK");
    } else {
      HOST.println("ERR flash write failed");
    }
  } else {
    HOST.printf("ERR %s\n", script_error());
    restoreProgram();
  }
}

static void handleUploadLine(char* cmd) {
  lastRx = millis();
  if (isCmd(cmd, "PROG END")) { finishUpload(); return; }
  if (isCmd(cmd, "PROG ABORT")) {
    uploading = false;
    script_end();
    restoreProgram();
    HOST.println("OK");
    return;
  }
  if (lineOverflow) script_set_error("line too long (max 159 chars)");
  else script_line(cmd);          // the error is remembered, further lines are dropped; it is reported at PROG END
}

static void handleProg(char** tok, int nt) {
  if (nt < 2) { HOST.println("ERR usage: PROG BEGIN|END|ABORT|RUN|STATUS|DEMO|CLEAR"); return; }
  for (char* q = tok[1]; *q; q++) *q = toupper(*q);
  const char* sub = tok[1];
  if (!strcmp(sub, "BEGIN")) {
    script_begin();
    uploading = true;
    lastRx = millis();
  } else if (!strcmp(sub, "END") || !strcmp(sub, "ABORT")) {
    HOST.println("ERR no upload in progress (PROG BEGIN first)");
    return;
  } else if (!strcmp(sub, "RUN")) {
    fx_set_mode(FX_SCRIPT);
  } else if (!strcmp(sub, "STATUS")) {
    HOST.printf("ops=%u/%d\nruntime=%s\nactive=%s\n", script_op_count(), SCRIPT_MAX_OPS,
                script_runtime_status(), g.mode == FX_SCRIPT ? "yes" : "no");
  } else if (!strcmp(sub, "DEMO")) {
    const char* name = nt > 2 ? tok[2] : "FIREWORKS";
    const char* src = nullptr;
    if (!strcasecmp(name, "FIREWORKS")) src = SCRIPT_DEMO_FIREWORKS;
    else if (!strcasecmp(name, "WAVES")) src = SCRIPT_DEMO_WAVES;
    if (!src) { HOST.println("ERR demo: FIREWORKS|WAVES"); return; }
    if (!script_load_source(src)) { HOST.printf("ERR %s\n", script_error()); restoreProgram(); return; }
    if (!script_save()) { HOST.println("ERR flash write failed"); return; }
    fx_set_mode(FX_SCRIPT);
  } else if (!strcmp(sub, "CLEAR")) {
    script_erase();
    script_load_source(SCRIPT_DEMO_FIREWORKS);
  } else {
    HOST.println("ERR unknown PROG subcommand");
    return;
  }
  HOST.println("OK");
}

static void handle(char* cmd, void (*onSaved)()) {
  if (uploading) { handleUploadLine(cmd); return; }
  if (lineOverflow) { HOST.println("ERR line too long (max 159 chars)"); return; }

  char* tok[4] = {};
  int nt = 0;
  for (char* t = strtok(cmd, " \t\r"); t && nt < 4; t = strtok(nullptr, " \t\r")) tok[nt++] = t;
  if (nt == 0) return;
  for (char* p = tok[0]; *p; p++) *p = toupper(*p);
  const char* c = tok[0];
  long v, e;

  if (!strcmp(c, "HELP") || !strcmp(c, "?")) {
    if (nt > 1 && !strcasecmp(tok[1], "AI")) printHelpAI(); else printHelp();
  }
  else if (!strcmp(c, "GET")) { printStatus(); }
  else if (!strcmp(c, "PIXELS")) { printPixels(); }
  else if (!strcmp(c, "VERSION")) {
    HOST.println(FW_NAME " v" FW_VERSION);
    HOST.println("Author: " FW_AUTHOR);
    HOST.println(FW_URL);
    HOST.println("License: MIT with attribution requirement (see LICENSE)");
  }
  else if (!strcmp(c, "PROG")) { handleProg(tok, nt); return; }
  else if (!strcmp(c, "MODE")) {
    if (!parseInt(tok[1], 0, FX_COUNT - 1, v)) { HOST.println("ERR mode 0..8"); return; }
    fx_set_mode(v);
  }
  else if (!strcmp(c, "POWER")) {
    if (!parseInt(tok[1], 0, 1, v)) { HOST.println("ERR power 0|1"); return; }
    g.power = v;
  }
  else if (!strcmp(c, "BRIGHT")) {
    if (!parseInt(tok[1], 0, 255, v)) { HOST.println("ERR bright 0..255"); return; }
    g.brightness = v;
  }
  else if (!strcmp(c, "LEDS")) {
    if (!parseInt(tok[1], 1, MAX_LEDS, v)) { HOST.println("ERR leds 1..128"); return; }
    g.numLeds = v;
  }
  else if (!strcmp(c, "SAFE")) {
    if (!parseInt(tok[1], 0, 1, v)) { HOST.println("ERR safe 0|1"); return; }
    g_safeMode = v;
    if (!v) fx_set_mode(g.mode);          // back to normal mode: effect restarts
  }
  else if (!strcmp(c, "ADALIGHT")) {
    if (!parseInt(tok[1], 0, 1, v)) { HOST.println("ERR adalight 0|1"); return; }
    adaEnabled = v;
    if (!v) adaFrames = 0;
  }
  else if (!strcmp(c, "SLEEP")) {
    long minutes = SLEEP_DEFAULT_MIN;
    if (tok[1] && !parseInt(tok[1], 0, 1440, minutes)) { HOST.println("ERR sleep 0..1440 (minutes)"); return; }
    sleep_timer_set((uint16_t)minutes);
  }
  else if (!strcmp(c, "REBOOT")) {
    HOST.println("OK");
    delay(100);
    NVIC_SystemReset();
  }
  else if (!strcmp(c, "CURRLIMIT")) {
    if (!parseInt(tok[1], 0, 25400, v)) { HOST.println("ERR currlimit 0..25400 (mA)"); return; }
    long units = (v + 50) / 100;
    g.curLimit = v == 0 ? 255 : (uint8_t)(units < 1 ? 1 : units);
  }
  else if (!strcmp(c, "SPEED") || !strcmp(c, "HUE") || !strcmp(c, "SAT")) {
    bool isSpeed = c[1] == 'P';
    if (!parseInt(tok[1], isSpeed ? 1 : 0, 255, v)) { HOST.println("ERR value"); return; }
    e = g.mode;
    if (nt > 2 && !parseInt(tok[2], 0, FX_COUNT - 1, e)) { HOST.println("ERR effect 0..8"); return; }
    EffectCfg& f = g.fx[e];
    if (isSpeed) f.speed = v; else if (c[0] == 'H') f.hue = v; else f.sat = v;
  }
  else if (!strcmp(c, "PAL")) {
    if (!parseInt(tok[1], 0, 7, v) || !tok[2] || strlen(tok[2]) != 6) { HOST.println("ERR usage: PAL <0..7> <RRGGBB>"); return; }
    char* end;
    uint32_t rgb = strtoul(tok[2], &end, 16);
    if (*end) { HOST.println("ERR hex"); return; }
    g.pal[v][0] = rgb >> 16; g.pal[v][1] = rgb >> 8; g.pal[v][2] = rgb;
  }
  else if (!strcmp(c, "SAVE")) {
    if (!settings_save()) { HOST.println("ERR flash"); return; }
    if (onSaved) onSaved();
  }
  else if (!strcmp(c, "LOAD")) { settings_load(); fx_set_mode(g.mode); }
  else if (!strcmp(c, "RESET")) { settings_defaults(); fx_set_mode(g.mode); }
  else { HOST.println("ERR unknown command (HELP)"); return; }

  HOST.println("OK");
}

void usb_poll(void (*onSaved)()) {
  // Forgotten/interrupted upload (e.g. unplugged cable): dropped after 10 s.
  if (uploading && millis() - lastRx > 10000) {
    uploading = false;
    script_end();
    restoreProgram();
  }
  uint32_t now = millis();
  if (adaState && now - adaByteMs > 250) adaState = 0;      // stalled frame: search for "Ada" again
  while (HOST.available()) {
    char ch = HOST.read();
    if (adaState) { adaFeed((uint8_t)ch, now); continue; }
    if (adaEnabled && !uploading) {                          // detect "Ada" at the start of a line
      if (len == 0 && ch == 'A') adaMatch = 1;
      else if (adaMatch == 1 && len == 1 && ch == 'd') adaMatch = 2;
      else if (adaMatch == 2 && len == 2 && ch == 'a') {
        adaMatch = 0; len = 0; overflow = false;
        adaState = 1; adaHdrPos = 0; adaByteMs = now;
        continue;
      } else adaMatch = 0;
    }
    if (ch == '\n') {
      line[len] = 0;
      len = 0;
      lineOverflow = overflow;
      overflow = false;
      handle(line, onSaved);
    } else if (ch != '\r') {
      if (len < sizeof(line) - 1) line[len++] = ch; else overflow = true;
    }
  }
}
