// WS2812 STM32 Controller
// Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
// SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
// Compiler + interpreter of user effects. The language is described in usb_cmd.cpp (HELP AI).
#include <Arduino.h>
#include <string.h>
#include <stdio.h>
#include <stdarg.h>
#include "script.h"
#include "settings.h"
#include "effects.h"

enum : uint8_t {
  X_PUSH, X_LV, X_LC, X_LM, X_LL,
  X_NEG, X_NOT, X_BNOT,
  X_ADD, X_SUB, X_MUL, X_DIV, X_MOD, X_SHL, X_SHR, X_AND, X_OR, X_XOR,
  X_LT, X_GT, X_LE, X_GE, X_EQ, X_NE, X_LAND, X_LOR,
  X_RAND, X_SIN, X_SQRT, X_ABS, X_MIN, X_MAX,
  X_SV, X_SM, X_SL, X_JMP, X_JZ,
  X_FILL, X_FADE, X_PIX, X_PADD, X_PIXH, X_ADDH,
  // variants with a constant (saves instructions): top of stack <op> arg
  X_ADDK, X_MULK, X_DIVK, X_MODK, X_SHLK, X_SHRK, X_ANDK, X_EQK, X_NEK, X_LTK, X_GTK, X_LEK, X_GEK
};

struct Op { uint8_t op; int16_t arg; };
static_assert(sizeof(Op) == 4, "Op must be 4 bytes");

static Op       code[SCRIPT_MAX_OPS];
static uint16_t nOps = 0;
static bool     loaded = false;       // code[] holds a valid program
static bool     compiling = false;

// ======================= COMPILER =======================
static char     errBuf[64];
static bool     failed = false;
static uint16_t lineNo = 0;
static const char* p;                  // current position in the line

static void fail(const char* fmt, ...) {
  if (failed) return;
  failed = true;
  char msg[44];
  va_list ap; va_start(ap, fmt); vsnprintf(msg, sizeof msg, fmt, ap); va_end(ap);
  snprintf(errBuf, sizeof errBuf, "line %u: %s", lineNo, msg);
}

static uint16_t emit(uint8_t op, int32_t arg = 0) {
  if (nOps >= SCRIPT_MAX_OPS) { fail("program too long (max %d ops)", SCRIPT_MAX_OPS); return 0; }
  code[nOps].op = op;
  code[nOps].arg = (int16_t)arg;
  return nOps++;
}

// Binary operation; if the right operand is a constant (last emitted PUSH) they are merged into one instruction.
static void emitBin(uint8_t op) {
  uint8_t k = 0;
  switch (op) {
    case X_ADD: k = X_ADDK; break;  case X_MUL: k = X_MULK; break;  case X_DIV: k = X_DIVK; break;
    case X_MOD: k = X_MODK; break;  case X_SHL: k = X_SHLK; break;  case X_SHR: k = X_SHRK; break;
    case X_AND: k = X_ANDK; break;  case X_EQ:  k = X_EQK;  break;  case X_NE:  k = X_NEK;  break;
    case X_LT:  k = X_LTK;  break;  case X_GT:  k = X_GTK;  break;  case X_LE:  k = X_LEK;  break;
    case X_GE:  k = X_GEK;  break;
    default: break;
  }
  if (nOps && code[nOps - 1].op == X_PUSH) {
    if (k) { code[nOps - 1].op = k; return; }
    if (op == X_SUB) { code[nOps - 1].op = X_ADDK; code[nOps - 1].arg = -code[nOps - 1].arg; return; }
  }
  emit(op);
}

static void ws() { while (*p == ' ' || *p == '\t' || *p == '\r') p++; }
static bool isIdStart(char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_'; }
static bool isId(char c) { return isIdStart(c) || (c >= '0' && c <= '9'); }
static bool isLowerVar(const char* id) { return id[1] == 0 && id[0] >= 'a' && id[0] <= 'z'; }

static bool readIdent(char* out, size_t cap) {
  ws();
  if (!isIdStart(*p)) return false;
  size_t n = 0;
  while (isId(*p)) { if (n < cap - 1) out[n++] = *p; p++; }
  out[n] = 0;
  return true;
}
static bool accept(char c) { ws(); if (*p == c) { p++; return true; } return false; }
static void expect(char c) { if (!accept(c)) fail("expected '%c'", c); }

static void expr(uint8_t minPrec);

static void primary() {
  ws();
  if (failed) return;
  char c = *p;
  if (c >= '0' && c <= '9') {
    long v = 0;
    if (c == '0' && (p[1] == 'x' || p[1] == 'X')) {
      p += 2;
      if (!isxdigit((unsigned char)*p)) { fail("bad hex number"); return; }
      while (isxdigit((unsigned char)*p)) {
        char h = *p++;
        int d = h <= '9' ? h - '0' : (h | 32) - 'a' + 10;
        if (v < 100000) v = v * 16 + d;
      }
    } else {
      while (*p >= '0' && *p <= '9') { if (v < 100000) v = v * 10 + (*p - '0'); p++; }
    }
    if (v > 32767) { fail("constant too large (max 32767)"); return; }
    emit(X_PUSH, v);
    return;
  }
  if (c == '(') { p++; expr(1); expect(')'); return; }
  char id[12];
  if (readIdent(id, sizeof id)) {
    if (isLowerVar(id)) { emit(X_LV, id[0] - 'a'); return; }
    static const char* const CONSTS[] = { "N", "T", "DT", "INIT", "SPEED", "HUE", "SAT", "GLOW" };
    for (uint8_t i = 0; i < 8; i++) if (!strcmp(id, CONSTS[i])) { emit(X_LC, i); return; }
    if (!strcmp(id, "M")) { expect('['); expr(1); expect(']'); emit(X_LM); return; }
    struct Fn { const char* name; uint8_t op, argc; };
    static const Fn FN[] = { {"RAND", X_RAND, 1}, {"SIN", X_SIN, 1}, {"SQRT", X_SQRT, 1},
                             {"ABS", X_ABS, 1}, {"MIN", X_MIN, 2}, {"MAX", X_MAX, 2} };
    for (const Fn& f : FN) {
      if (strcmp(id, f.name)) continue;
      expect('(');
      for (uint8_t a = 0; a < f.argc; a++) { if (a) expect(','); expr(1); }
      expect(')');
      emit(f.op);
      return;
    }
    fail("unknown name '%s'", id);
    return;
  }
  if (*p) fail("unexpected '%c'", *p); else fail("unexpected end of line");
}

static void unary() {
  ws();
  if (*p == '-') { p++; unary(); emit(X_NEG); }
  else if (*p == '!') { p++; unary(); emit(X_NOT); }
  else if (*p == '~') { p++; unary(); emit(X_BNOT); }
  else primary();
}

struct BinOp { const char* s; uint8_t op, prec; };
static const BinOp BINOPS[] = {
  {"||", X_LOR, 1}, {"&&", X_LAND, 2}, {"==", X_EQ, 6}, {"!=", X_NE, 6},
  {"<=", X_LE, 7}, {">=", X_GE, 7}, {"<<", X_SHL, 8}, {">>", X_SHR, 8},
  {"|", X_OR, 3}, {"^", X_XOR, 4}, {"&", X_AND, 5}, {"<", X_LT, 7}, {">", X_GT, 7},
  {"+", X_ADD, 9}, {"-", X_SUB, 9}, {"*", X_MUL, 10}, {"/", X_DIV, 10}, {"%", X_MOD, 10}
};

static void expr(uint8_t minPrec) {
  unary();
  while (!failed) {
    ws();
    const BinOp* b = nullptr;
    for (const BinOp& c : BINOPS) if (!strncmp(p, c.s, strlen(c.s))) { b = &c; break; }
    if (!b || b->prec < minPrec) break;
    p += strlen(b->s);
    expr(b->prec + 1);
    emitBin(b->op);
  }
}

enum { K_IF = 1, K_ELSE, K_WHILE, K_FOR };
struct Blk { uint8_t kind, var, depth; uint16_t a, b; };
static Blk     stk[8];
static uint8_t sp = 0;

static bool push(Blk b) {
  if (sp >= 8) { fail("blocks nested too deep (max 8)"); return false; }
  stk[sp++] = b;
  return true;
}

static void statement() {
  ws();
  if (!*p || *p == ';') return;
  char id[12];
  if (!readIdent(id, sizeof id)) { fail("statement expected, got '%c'", *p); return; }
  ws();

  if (isLowerVar(id)) {
    if (*p != '=' || p[1] == '=') { fail("expected '=' after variable '%s'", id); return; }
    p++; expr(1); emit(X_SV, id[0] - 'a');
  } else if (!strcmp(id, "M")) {
    expect('['); expr(1); expect(']'); ws();
    if (*p != '=' || p[1] == '=') { fail("expected '=' after M[...]"); return; }
    p++; expr(1); emit(X_SM);
  } else if (!strcmp(id, "IF")) {
    expr(1);
    uint16_t jz = emit(X_JZ);
    push({K_IF, 0, 0, 0, jz});
  } else if (!strcmp(id, "ELSE")) {
    if (!sp || stk[sp - 1].kind != K_IF) { fail("ELSE without IF"); return; }
    uint16_t j = emit(X_JMP);
    code[stk[sp - 1].b].arg = nOps;
    stk[sp - 1].kind = K_ELSE;
    stk[sp - 1].b = j;
  } else if (!strcmp(id, "WHILE")) {
    uint16_t start = nOps;
    expr(1);
    uint16_t jz = emit(X_JZ);
    push({K_WHILE, 0, 0, start, jz});
  } else if (!strcmp(id, "FOR")) {
    char v[12];
    if (!readIdent(v, sizeof v) || !isLowerVar(v)) { fail("FOR needs a variable a..z"); return; }
    expect('=');
    uint8_t depth = 0;
    for (uint8_t i = 0; i < sp; i++) if (stk[i].kind == K_FOR) depth++;
    if (depth >= 4) { fail("FOR nested too deep (max 4)"); return; }
    expr(1);
    emit(X_SV, v[0] - 'a');
    char to[12];
    if (!readIdent(to, sizeof to) || strcmp(to, "TO")) { fail("expected TO"); return; }
    expr(1);
    emit(X_SL, depth);
    uint16_t start = nOps;
    emit(X_LV, v[0] - 'a');
    emit(X_LL, depth);
    emit(X_LE);
    uint16_t jz = emit(X_JZ);
    push({K_FOR, (uint8_t)(v[0] - 'a'), depth, start, jz});
  } else if (!strcmp(id, "END")) {
    if (!sp) { fail("END without IF/WHILE/FOR"); return; }
    Blk b = stk[--sp];
    if (b.kind == K_IF || b.kind == K_ELSE) {
      code[b.b].arg = nOps;
    } else if (b.kind == K_WHILE) {
      emit(X_JMP, b.a);
      code[b.b].arg = nOps;
    } else {  // FOR
      emit(X_LV, b.var); emit(X_ADDK, 1); emit(X_SV, b.var);
      emit(X_JMP, b.a);
      code[b.b].arg = nOps;
    }
  } else {
    struct Cmd { const char* name; uint8_t op, argc; };
    static const Cmd CMD[] = { {"FILL", X_FILL, 3}, {"FADE", X_FADE, 1}, {"PIX", X_PIX, 4},
                               {"ADD", X_PADD, 4}, {"PIXH", X_PIXH, 4}, {"ADDH", X_ADDH, 4} };
    bool found = false;
    for (const Cmd& c : CMD) {
      if (strcmp(id, c.name)) continue;
      found = true;
      for (uint8_t a = 0; a < c.argc; a++) { if (a) expect(','); expr(1); }
      emit(c.op);
      break;
    }
    if (!found) { fail("unknown command '%s'", id); return; }
  }
  if (failed) return;
  ws();
  if (*p && *p != ';') fail("unexpected text '%.8s'", p);
}

void script_begin() {
  failed = false; errBuf[0] = 0;
  nOps = 0; sp = 0; lineNo = 0;
  compiling = true; loaded = false;
}

bool script_line(const char* line) {
  if (failed) return false;
  lineNo++;
  p = line;
  statement();
  return !failed;
}

bool script_end() {
  compiling = false;
  if (!failed && sp) fail("missing END (%u block(s) still open)", sp);
  if (failed) { nOps = 0; loaded = false; return false; }
  loaded = true;
  script_reset();
  return true;
}

void script_set_error(const char* msg) { lineNo++; fail("%s", msg); }
const char* script_error() { return errBuf; }
uint16_t script_op_count() { return nOps; }

bool script_load_source(const char* src) {
  script_begin();
  char buf[160];
  while (*src && !failed) {
    size_t n = 0;
    while (*src && *src != '\n') { if (n < sizeof buf - 1) buf[n++] = *src; src++; }
    if (*src == '\n') src++;
    buf[n] = 0;
    script_line(buf);
  }
  return script_end();
}

// ======================= EXECUTION =======================
static int32_t  vars[26], mem[SCRIPT_MEM], lim[4];
static uint32_t tStart = 0;
static bool     initFlag = true;
static char     rtErr[40] = "ok";

static inline uint8_t c8(int32_t v) { return v < 0 ? 0 : (v > 255 ? 255 : (uint8_t)v); }

void script_reset() {
  memset(vars, 0, sizeof vars);
  memset(mem, 0, sizeof mem);
  memset(lim, 0, sizeof lim);
  initFlag = true;
  tStart = millis();
  strcpy(rtErr, "ok");
}

const char* script_runtime_status() { return rtErr; }

static int32_t isqrt(int32_t x) {
  if (x <= 0) return 0;
  uint32_t v = x, r = 0, bit = 1UL << 30;
  while (bit > v) bit >>= 2;
  while (bit) {
    if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; } else r >>= 1;
    bit >>= 2;
  }
  return r;
}

static int32_t fsin(int32_t x) {            // period 256, output -256..256 (parabola)
  int32_t t = x & 255;
  if (t < 128) return (t * (128 - t)) >> 4;
  t -= 128;
  return -((t * (128 - t)) >> 4);
}

void script_frame(Rgb* px, uint16_t n, uint32_t dt) {
  if (compiling || !loaded) return;
  if (initFlag) memset(px, 0, n * sizeof(Rgb));
  const EffectCfg& cf = g.fx[FX_SCRIPT];
  const int32_t consts[8] = { n, (int32_t)(millis() - tStart), (int32_t)dt, initFlag ? 1 : 0, cf.speed, cf.hue, cf.sat, cf.fade };
  initFlag = false;

  int32_t st[24];
  int sp = 0;
  uint16_t pc = 0;
  uint32_t steps = 0;
  const char* e = nullptr;

#define NEED(k)  if (sp < (k)) { e = "stack underflow"; goto done; }
#define ROOM()   if (sp >= 24) { e = "expression too deep"; goto done; }
#define BIN2(expression) { NEED(2); int32_t b = st[--sp]; int32_t a = st[sp - 1]; (void)a; (void)b; st[sp - 1] = (expression); break; }

  while (pc < nOps) {
    if (++steps > SCRIPT_MAX_STEPS) { e = "step limit exceeded (endless loop?)"; break; }
    const Op o = code[pc++];
    switch (o.op) {
      case X_PUSH: ROOM(); st[sp++] = o.arg; break;
      case X_LV:   ROOM(); st[sp++] = vars[o.arg]; break;
      case X_LC:   ROOM(); st[sp++] = consts[o.arg]; break;
      case X_LL:   ROOM(); st[sp++] = lim[o.arg]; break;
      case X_LM:   { NEED(1); int32_t i = st[sp - 1]; st[sp - 1] = (i >= 0 && i < SCRIPT_MEM) ? mem[i] : 0; break; }
      case X_NEG:  NEED(1); st[sp - 1] = -st[sp - 1]; break;
      case X_NOT:  NEED(1); st[sp - 1] = !st[sp - 1]; break;
      case X_BNOT: NEED(1); st[sp - 1] = ~st[sp - 1]; break;
      case X_ADDK: NEED(1); st[sp - 1] += o.arg; break;
      case X_MULK: NEED(1); st[sp - 1] *= o.arg; break;
      case X_DIVK: NEED(1); st[sp - 1] = o.arg ? st[sp - 1] / o.arg : 0; break;
      case X_MODK: NEED(1); st[sp - 1] = o.arg ? st[sp - 1] % o.arg : 0; break;
      case X_SHLK: NEED(1); st[sp - 1] <<= (o.arg & 31); break;
      case X_SHRK: NEED(1); st[sp - 1] >>= (o.arg & 31); break;
      case X_ANDK: NEED(1); st[sp - 1] &= o.arg; break;
      case X_EQK:  NEED(1); st[sp - 1] = st[sp - 1] == o.arg; break;
      case X_NEK:  NEED(1); st[sp - 1] = st[sp - 1] != o.arg; break;
      case X_LTK:  NEED(1); st[sp - 1] = st[sp - 1] <  o.arg; break;
      case X_GTK:  NEED(1); st[sp - 1] = st[sp - 1] >  o.arg; break;
      case X_LEK:  NEED(1); st[sp - 1] = st[sp - 1] <= o.arg; break;
      case X_GEK:  NEED(1); st[sp - 1] = st[sp - 1] >= o.arg; break;
      case X_ADD:  BIN2(a + b)
      case X_SUB:  BIN2(a - b)
      case X_MUL:  BIN2(a * b)
      case X_DIV:  BIN2(b ? a / b : 0)
      case X_MOD:  BIN2(b ? a % b : 0)
      case X_SHL:  BIN2(a << (b & 31))
      case X_SHR:  BIN2(a >> (b & 31))
      case X_AND:  BIN2(a & b)
      case X_OR:   BIN2(a | b)
      case X_XOR:  BIN2(a ^ b)
      case X_LT:   BIN2(a < b)
      case X_GT:   BIN2(a > b)
      case X_LE:   BIN2(a <= b)
      case X_GE:   BIN2(a >= b)
      case X_EQ:   BIN2(a == b)
      case X_NE:   BIN2(a != b)
      case X_LAND: BIN2(a && b)
      case X_LOR:  BIN2(a || b)
      case X_MIN:  BIN2(a < b ? a : b)
      case X_MAX:  BIN2(a > b ? a : b)
      case X_RAND: NEED(1); st[sp - 1] = st[sp - 1] > 0 ? (int32_t)random(st[sp - 1]) : 0; break;
      case X_SIN:  NEED(1); st[sp - 1] = fsin(st[sp - 1]); break;
      case X_SQRT: NEED(1); st[sp - 1] = isqrt(st[sp - 1]); break;
      case X_ABS:  NEED(1); st[sp - 1] = st[sp - 1] < 0 ? -st[sp - 1] : st[sp - 1]; break;
      case X_SV:   NEED(1); vars[o.arg] = st[--sp]; break;
      case X_SL:   NEED(1); lim[o.arg] = st[--sp]; break;
      case X_SM:   { NEED(2); int32_t v = st[--sp]; int32_t i = st[--sp]; if (i >= 0 && i < SCRIPT_MEM) mem[i] = v; break; }
      case X_JMP:  pc = o.arg; break;
      case X_JZ:   NEED(1); if (!st[--sp]) pc = o.arg; break;
      case X_FILL: { NEED(3); int32_t b = st[--sp], gg = st[--sp], r = st[--sp];
                     for (uint16_t i = 0; i < n; i++) px[i] = { c8(r), c8(gg), c8(b) };
                     break; }
      case X_FADE: { NEED(1); int32_t k = st[--sp]; if (k < 0) k = 0; if (k > 256) k = 256;
                     for (uint16_t i = 0; i < n; i++) {
                       px[i].r = (px[i].r * k) >> 8; px[i].g = (px[i].g * k) >> 8; px[i].b = (px[i].b * k) >> 8;
                     }
                     break; }
      case X_PIX: case X_PADD: {
        NEED(4); int32_t b = st[--sp], gg = st[--sp], r = st[--sp], i = st[--sp];
        if (i >= 0 && i < n) {
          if (o.op == X_PIX) px[i] = { c8(r), c8(gg), c8(b) };
          else px[i] = { c8(px[i].r + r), c8(px[i].g + gg), c8(px[i].b + b) };
        }
        break;
      }
      case X_PIXH: case X_ADDH: {
        NEED(4); int32_t v = st[--sp], s = st[--sp], h = st[--sp], i = st[--sp];
        if (i >= 0 && i < n) {
          Rgb col = hsv2rgb((uint8_t)h, c8(s), c8(v));
          if (o.op == X_PIXH) px[i] = col;
          else px[i] = { c8(px[i].r + col.r), c8(px[i].g + col.g), c8(px[i].b + col.b) };
        }
        break;
      }
      default: e = "bad opcode"; goto done;
    }
  }
done:
  if (e && !strcmp(rtErr, "ok")) snprintf(rtErr, sizeof rtErr, "%s", e);
}

// ======================= FLASH STORAGE =======================
// [magic u16][count u16][sum u16][reserved u16] [Op * count]    (2 pages = 2 kB)
#define SCRIPT_MAGIC 0x5343

static uint16_t sumBytes(const uint8_t* b, size_t n) {
  uint16_t s = 0x5A5A;
  for (size_t i = 0; i < n; i++) s = (uint16_t)((s << 1 | s >> 15) ^ b[i]);
  return s;
}

// The firmware image must end below the script pages, otherwise saving would erase firmware code.
extern "C" { extern uint32_t _sidata, _sdata, _edata; }
static bool codeFits() {
  return ((uint32_t)&_sidata + ((uint32_t)&_edata - (uint32_t)&_sdata)) <= SCRIPT_ADDR;
}

bool script_save() {
  if (!loaded || !codeFits()) return false;
  const uint8_t* raw = (const uint8_t*)code;
  size_t opBytes = (size_t)nOps * sizeof(Op);
  uint16_t hdr[4] = { SCRIPT_MAGIC, nOps, sumBytes(raw, opBytes), 0xFFFF };
  size_t total = 8 + opBytes;

  HAL_FLASH_Unlock();
  FLASH_EraseInitTypeDef er = { FLASH_TYPEERASE_PAGES, FLASH_BANK_1, SCRIPT_ADDR, 2 };
  uint32_t pageErr = 0;
  bool ok = (HAL_FLASHEx_Erase(&er, &pageErr) == HAL_OK);
  for (size_t off = 0; ok && off < total; off += 2) {
    uint16_t hw;
    if (off < 8) hw = hdr[off / 2];
    else {
      size_t i = off - 8;
      uint8_t lo = raw[i];
      uint8_t hi = (i + 1 < opBytes) ? raw[i + 1] : 0xFF;
      hw = (uint16_t)(lo | (hi << 8));
    }
    ok = (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, SCRIPT_ADDR + off, hw) == HAL_OK);
  }
  HAL_FLASH_Lock();
  return ok;
}

bool script_load() {
  const uint16_t* h = (const uint16_t*)SCRIPT_ADDR;
  if (h[0] != SCRIPT_MAGIC || h[1] == 0 || h[1] > SCRIPT_MAX_OPS) return false;
  size_t opBytes = (size_t)h[1] * sizeof(Op);
  const uint8_t* src = (const uint8_t*)(SCRIPT_ADDR + 8);
  if (sumBytes(src, opBytes) != h[2]) return false;
  memcpy(code, src, opBytes);
  nOps = h[1];
  loaded = true;
  compiling = false;
  script_reset();
  return true;
}

void script_erase() {
  if (!codeFits()) return;
  HAL_FLASH_Unlock();
  FLASH_EraseInitTypeDef er = { FLASH_TYPEERASE_PAGES, FLASH_BANK_1, SCRIPT_ADDR, 2 };
  uint32_t pageErr = 0;
  HAL_FLASHEx_Erase(&er, &pageErr);
  HAL_FLASH_Lock();
}
