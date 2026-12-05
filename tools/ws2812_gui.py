#!/usr/bin/env python3
# WS2812 STM32 Controller - control application (GUI)
# Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
# SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
"""WS2812 STM32 Controller - control application (GUI).

Run:      pip install pyserial        (tkinter ships with Python)
          python ws2812_gui.py

Features: effect and parameter control, live preview, script editor + upload to the MCU,
AI chat helper (builds a prompt with the language guide), backup/restore of settings to a
file, Adalight (OpenRGB) test, console, English / Czech user interface.

Options:
  --lang cs|en                 start in the given language (otherwise the saved / system language)
  --theme light|dark           start in the given colour theme (otherwise the saved / system theme)
  --selftest [COMx]            automatic test against a connected device
  --export-ai-guide FILE       save the complete AI guide (no MCU needed)
  --version                    print the version
"""
import colorsys
import datetime
import json
import os
import queue
import re
import sys
import threading
import time
import webbrowser
from pathlib import Path

try:
    import serial
    import serial.tools.list_ports as list_ports
except ImportError:
    print("pyserial is missing:  pip install pyserial")
    sys.exit(1)

from ws2812_i18n import LANGUAGES

import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

HERE = Path(__file__).resolve().parent
# Packaged as a single .exe (PyInstaller) the data files are unpacked next to sys._MEIPASS.
FROZEN = hasattr(sys, "_MEIPASS")
DATA = Path(sys._MEIPASS) if FROZEN else HERE
ROOT = DATA if FROZEN else HERE.parent          # where LICENSE and docs/ live
EXAMPLES_DIR = DATA / "examples"
ADV_GUIDE = DATA / "ai_advanced_guide.txt"
BASIC_FALLBACK = ROOT / "docs" / "help_ai.txt"
HIST_DIR = Path.home() / ".ws2812_gui" / "scripts"
CONFIG_FILE = Path.home() / ".ws2812_gui" / "config.json"
LICENSE_FILE = ROOT / "LICENSE"
MAX_LEDS = 128

APP_NAME = "WS2812 STM32 Controller"
APP_VERSION = "1.2.0"
APP_AUTHOR = "Tomáš Stránský"
APP_URL = "https://github.com/Kutilak/ws2812-stm32-controller"
ATTRIBUTION = "Based on %s by %s - %s" % (APP_NAME, APP_AUTHOR, APP_URL)


# ---------------------------------------------------------------- jazyk / language
def _system_language():
    try:
        import ctypes
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return "cs" if lid == 0x05 else "en"
    except Exception:
        return "en"


def load_config():
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    try:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except OSError:
        pass


LANG = load_config().get("lang") or _system_language()
if LANG not in LANGUAGES:
    LANG = "en"


def set_language(code):
    global LANG
    LANG = code if code in LANGUAGES else "en"


def _system_theme():
    """Windows: the 'apps use light theme' setting; otherwise light."""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
    except Exception:
        return "light"


THEME = load_config().get("theme") or _system_theme()
if THEME not in ("light", "dark"):
    THEME = "light"

PALETTES = {
    "light": {"err": "#b00020", "gutter_bg": "#eeeeee", "gutter_fg": "#777777", "comment": "#2e8b57", "kw": "#0033cc",
              "func": "#8a2be2", "const": "#c25b00", "number": "#b00020", "errline": "#ffd0d0", "link": "#0645ad"},
    "dark": {"bg": "#1f2124", "panel": "#2a2d31", "field": "#25282c", "fg": "#dde1e6", "muted": "#8b929b", "border": "#464a50",
             "btn": "#383c42", "btn_active": "#4a4f57", "sel": "#2f5fb3", "err": "#ff7b7b", "gutter_bg": "#25282c",
             "gutter_fg": "#7c838c", "comment": "#7fc98f", "kw": "#74a9ff", "func": "#c99bff", "const": "#ffb070",
             "number": "#ff9a9a", "errline": "#5a2f33", "link": "#6cb6ff"},
}


def set_theme(name):
    global THEME
    THEME = name if name in PALETTES else "light"


def _(text):
    """Translate a (Czech) GUI text into the current language; unknown texts stay unchanged."""
    return LANGUAGES.get(LANG, ("", {}))[1].get(text, text)


EFFECT_HELP = {
    "Solid": "Jedna barva na celém pásku. HUE/SAT = barva.",
    "Rainbow": "Duha přes celý pásek, která se posouvá. SPEED = rychlost, SAT = sytost.",
    "ColorCycle": "Celý pásek plynule mění barvu přes celé barevné kolo. SPEED = rychlost.",
    "Chase": "Běžící body (každá 3. LED). HUE/SAT = barva, SPEED = rychlost.",
    "Glitter": "Jednobarevný podklad (výchozí modrá) s krátkými ostrými třpytkami. SPEED = četnost, FADE = délka doznívání.",
    "Twinkle": "Tlumený podklad s jemným pomalým jiskřením. HUE/SAT = barva, SPEED = rychlost, FADE = délka doznívání.",
    "Fire": "Plamen od začátku pásku. SPEED = rychlost.",
    "Palette": "Plynulý přechod 8 barev z palety (dole). SPEED = rychlost.",
    "Script": "Uživatelský skript (záložka Skript). Výchozí je ohňostroj. SPEED/HUE/SAT/GLOW čte skript.",
}

KEYWORDS = {"IF", "ELSE", "END", "WHILE", "FOR", "TO", "FILL", "FADE", "PIX", "ADD", "PIXH", "ADDH"}
FUNCS = {"RAND", "SIN", "SQRT", "ABS", "MIN", "MAX"}
CONSTS = {"N", "T", "DT", "INIT", "SPEED", "HUE", "SAT", "GLOW", "M"}
ADA_BAUDS = (115200, 230400, 460800, 921600, 1000000)   # speed test: every step is tested for >= 5 s
FADE_FX = ("Glitter", "Twinkle", "Script")      # effects that use the FADE parameter

AI_INTRO = (
    "You will write lighting-effect scripts for a WS2812 LED strip controller (STM32). Read the "
    "controller's own language guide and the advanced guide below carefully, then answer the USER "
    "REQUEST at the end.\n"
    "Answer with ONE code block 'PROG BEGIN' ... 'PROG END' that contains only valid script lines "
    "(plain ASCII), followed by a short explanation in the language the user writes in: what the "
    "effect does and which knobs (SPEED/HUE/SAT) it uses. Do not invent commands "
    "that are not in the guide. If the controller later reports an error, fix it and send the "
    "complete corrected block."
)


# --------------------------------------------------------------------------------------
# Komunikace s MCU
# --------------------------------------------------------------------------------------
class LinkError(Exception):
    pass


class Link:
    def __init__(self, log):
        self.ser = None
        self.log = log

    @property
    def connected(self):
        return self.ser is not None and self.ser.is_open

    def open(self, port):
        self.close()
        self.ser = serial.Serial(port, 115200, timeout=1, write_timeout=2)
        time.sleep(0.3)
        self.ser.write(b"\n")            # pri otevreni portu muze proklouznout nahodny bajt
        time.sleep(0.2)
        self.ser.reset_input_buffer()

    def close(self):
        if self.ser is not None:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

    def cmd(self, text, total_timeout=4.0, quiet=False):
        """Posle jeden prikaz a ceka na OK / ERR. Vraci (ok, radky vcetne posledniho)."""
        if not self.connected:
            raise LinkError(_("Není připojeno"))
        if not quiet:
            self.log(">", text)
        try:
            self.ser.write((text.strip() + "\n").encode())
            lines = []
            end = time.time() + total_timeout
            while time.time() < end:
                raw = self.ser.readline()
                if not raw:
                    continue
                line = raw.decode(errors="replace").rstrip("\r\n")
                lines.append(line)
                if not quiet:
                    self.log("<", line)
                if line == "OK" or line.startswith("ERR"):
                    return line == "OK", lines
            raise LinkError(_("Žádná odpověď na: ") + text)
        except (serial.SerialException, OSError) as e:
            self.close()
            raise LinkError(str(e))

    def upload(self, lines):
        """PROG BEGIN, radky skriptu (bez cekani na odpoved), PROG END."""
        ok, out = self.cmd("PROG BEGIN")
        if not ok:
            return False, out
        try:
            for ln in lines:
                self.ser.write((ln.rstrip() + "\n").encode())
                time.sleep(0.004)        # USB buffer MCU je maly
        except (serial.SerialException, OSError) as e:
            self.close()
            raise LinkError(str(e))
        self.log(">", _("(%d řádků skriptu)") % len(lines))
        return self.cmd("PROG END", total_timeout=8)

    def write_raw(self, data):
        if not self.connected:
            raise LinkError(_("Není připojeno"))
        try:
            self.ser.write(data)
        except (serial.SerialException, OSError) as e:
            self.close()
            raise LinkError(str(e))


def parse_get(lines):
    """Prevede vystup GET na slovnik."""
    m = {"fx": {}, "pal": [""] * 8}
    for l in lines:
        r = re.match(r"VERSION=(\S+)", l)
        if r:
            m["version"] = r.group(1)
        r = re.match(r"MODE=(\d+)", l)
        if r:
            m["mode"] = int(r.group(1))
        r = re.match(r"POWER=(\d+)", l)
        if r:
            m["power"] = int(r.group(1))
        r = re.match(r"BRIGHT=(\d+)", l)
        if r:
            m["bright"] = int(r.group(1))
        r = re.match(r"LEDS=(\d+)", l)
        if r:
            m["leds"] = int(r.group(1))
        r = re.match(r"CURRLIMIT=(\d+)", l)
        if r:
            m["curlimit"] = int(r.group(1))
        elif l.startswith("CURRLIMIT=0"):
            m["curlimit"] = 0
        r = re.match(r"CURRENT=(\d+) mA", l)
        if r:
            m["current"] = int(r.group(1))
            m["limiting"] = "LIMITING" in l
        r = re.match(r"LAMPCOUNT=(\d+)", l)
        if r:
            m["lamp_count"] = int(r.group(1))
        r = re.match(r"LAMPSTEP(\d+)=COLOR,([0-9A-Fa-f]{6}),(\d+)", l)
        if r:
            m.setdefault("lamp_steps", {})[int(r.group(1))] = {"type": "COLOR", "rgb": r.group(2).upper(), "pct": int(r.group(3)), "fx": None}
        r = re.match(r"LAMPSTEP(\d+)=FX,(\d+),(\d+)", l)
        if r:
            m.setdefault("lamp_steps", {})[int(r.group(1))] = {"type": "FX", "rgb": None, "pct": int(r.group(3)), "fx": int(r.group(2))}
        r = re.match(r"LAMP=(\d+)", l)
        if r:
            m["lamp"] = int(r.group(1))
        r = re.match(r"SAFE=(\d+)", l)
        if r:
            m["safe"] = int(r.group(1))
        r = re.match(r"SLEEP=(.*)", l)
        if r:
            m["sleep"] = r.group(1).strip()
        r = re.match(r"ADALIGHT=(\w+) active=(\d+) frames=(\d+)", l)
        if r:
            m["ada_on"] = r.group(1) == "on"
            m["ada_active"] = r.group(2) == "1"
            m["ada_frames"] = int(r.group(3))
            r = re.search(r"bad=(\d+)", l)
            m["ada_bad"] = int(r.group(1)) if r else 0
        r = re.match(r"FX(\d+)\s+(\S+)\s+SPEED=(\d+)\s+HUE=(\d+)\s+SAT=(\d+)(?:\s+FADE=(\d+))?", l)
        if r:
            m["fx"][int(r.group(1))] = {"name": r.group(2), "speed": int(r.group(3)),
                                         "hue": int(r.group(4)), "sat": int(r.group(5)),
                                         "fade": int(r.group(6)) if r.group(6) else 128}
        r = re.match(r"LAMPFADE=(\d+)", l)
        if r:
            m["lamp_fade"] = int(r.group(1))
        r = re.match(r"PAL(\d)=([0-9A-Fa-f]{6})", l)
        if r:
            m["pal"][int(r.group(1))] = r.group(2).upper()
    return m


LAMP_TABLE = [(1500, (255, 108, 0)), (2000, (255, 137, 14)), (2500, (255, 159, 70)), (3000, (255, 177, 110)),
              (3500, (255, 193, 141)), (4000, (255, 206, 166)), (5000, (255, 228, 206)), (6500, (255, 254, 250))]


def kelvin_rgb(k):
    """White temperature -> RGB, the same piecewise-linear table as in the firmware."""
    k = max(1500, min(6500, k))
    i = 0
    while i < 6 and k > LAMP_TABLE[i + 1][0]:
        i += 1
    (k0, c0), (k1, c1) = LAMP_TABLE[i], LAMP_TABLE[i + 1]
    return tuple(int(c0[c] + int((c1[c] - c0[c]) * (k - k0) / (k1 - k0))) for c in range(3))


def estimate_kelvin(hexc):
    """Temperature (K) whose colour is (almost) the given RRGGBB, otherwise None (a custom colour)."""
    rgb = tuple(int(hexc[i:i + 2], 16) for i in (0, 2, 4))
    best = min(range(1500, 6501, 50), key=lambda k: sum((a - b) ** 2 for a, b in zip(kelvin_rgb(k), rgb)))
    return best if sum((a - b) ** 2 for a, b in zip(kelvin_rgb(best), rgb)) <= 100 else None


def hue_hex(h, s=255, v=255):
    r, g, b = colorsys.hsv_to_rgb(h / 256.0, s / 255.0, v / 255.0)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def lamp_commands(lamp):
    """Lamp settings (count, fade time, steps) -> list of USB commands."""
    if not lamp or not lamp.get("count"):
        return []
    cmds = ["LAMP COUNT %d" % lamp["count"]]
    if lamp.get("fade") is not None:
        cmds.append("LAMP FADE %d" % lamp["fade"])
    for k, st in sorted((lamp.get("steps") or {}).items(), key=lambda kv: int(kv[0])):
        if int(k) > lamp["count"]:
            continue
        if st.get("type") == "FX":
            cmds.append("LAMP STEP %d FX %d %d" % (int(k), st["fx"], st["pct"]))
        else:
            cmds.append("LAMP STEP %d COLOR %s %d" % (int(k), st["rgb"], st["pct"]))
    return cmds


def prepare_script(text):
    """Odstrani obal PROG BEGIN/END a markdown znacky. Vraci (radky, posun cisel radku)."""
    lines = [l.rstrip("\r") for l in text.split("\n")]
    offset = 0
    # markdown ``` a uvodni prazdne radky
    cleaned = []
    for l in lines:
        if l.strip().startswith("```"):
            if not cleaned:
                offset += 1
            continue
        cleaned.append(l)
    lines = cleaned
    while lines and not lines[0].strip():
        lines.pop(0)
        offset += 1
    if lines and lines[0].strip().upper() == "PROG BEGIN":
        lines.pop(0)
        offset += 1
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and lines[-1].strip().upper() == "PROG END":
        lines.pop()
    return lines, offset


def extract_script(reply):
    """Z odpovedi AI vybere kod: blok v ``` (prednostne s PROG BEGIN), jinak cely text."""
    blocks = re.findall(r"```[^\n]*\n(.*?)```", reply, flags=re.S)
    if blocks:
        for b in blocks:
            if "PROG BEGIN" in b.upper():
                return b
        return blocks[0]
    m = re.search(r"PROG BEGIN.*?PROG END", reply, flags=re.S | re.I)
    return m.group(0) if m else reply


# --------------------------------------------------------------------------------------
# Aplikace
# --------------------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self, headless=False):
        super().__init__()
        self.headless = headless
        self.title("%s v%s" % (APP_NAME, APP_VERSION))
        self.geometry("1020x800")
        self.minsize(900, 700)
        self.link = Link(self.log)
        self.model = {}
        self._updating = False
        self._debounce_ids = {}
        self._user_t = 0.0
        self._basic_guide = None
        self._ada_running = False
        self._ada_t0 = 0.0
        self._prev_ids = []
        self._prev_n = 0
        self._poll_tick = 0
        self.last_error = ""
        self.ports = []

        self.build_ui()
        self.bind("<F5>", lambda e: self.upload_script())
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        if not headless:
            self.after(300, self.auto_connect)
            self.after(150, self._poll)

    def build_ui(self):
        """(Re)builds the whole window - used at start-up and when the language changes."""
        saved_script = self.script_text() if hasattr(self, "editor") else None
        saved_console = self.console.get("1.0", "end-1c") if hasattr(self, "console") else ""
        saved_tab = self.nb.index(self.nb.select()) if hasattr(self, "nb") and self.nb.tabs() else 0
        self.style_theme()
        for w in self.winfo_children():
            w.destroy()
        self._prev_ids = []
        self._prev_n = 0
        self.status_var_bottom = tk.StringVar(value="")
        self._build_top()
        ttk.Label(self, textvariable=self.status_var_bottom, anchor="w").pack(side="bottom", fill="x", padx=10, pady=(0, 6))
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self._build_console_tab()      # first, so that log() works
        self._build_control_tab()
        self._build_lamp_tab()
        self._build_script_tab()
        self._build_ai_tab()
        self._build_files_tab()
        self._build_ada_tab()
        self._build_about_tab()
        for t, name in ((self.tab_control, _("Ovládání")), (self.tab_lamp, _("Lampička")), (self.tab_script, _("Skript")), (self.tab_ai, _("AI pomocník")),
                        (self.tab_files, _("Soubory a paměť")), (self.tab_ada, "Adalight / OpenRGB"),
                        (self.tab_console, _("Konzole")), (self.tab_about, _("O programu"))):
            self.nb.add(t, text=name)
        if saved_script is not None:
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", saved_script)
            self.editor.edit_modified(True)
            self._on_edit()
        if saved_console:
            self.console.configure(state="normal")
            self.console.insert("1.0", saved_console + "\n")
            self.console.configure(state="disabled")
        self.refresh_ports()
        self.set_connected_ui(self.link.connected)
        if self.model:
            self.apply_model_to_ui()
        self.recolor(self)
        try:
            self.nb.select(saved_tab)
        except tk.TclError:
            pass

    # ---------------------------------------------------------------- vzhled (light / dark)
    def style_theme(self):
        """Sets the ttk styles for the current theme (called before the widgets are (re)built)."""
        st = ttk.Style(self)
        if not hasattr(self, "_base_theme"):
            self._base_theme = st.theme_use()
            self._base_bg = self.cget("bg")
        if THEME != "dark":
            st.theme_use(self._base_theme)
            self.configure(bg=self._base_bg)
            for pat, col in (("background", "white"), ("foreground", "black")):
                self.option_add("*TCombobox*Listbox." + pat, col)
            return
        p = PALETTES["dark"]
        st.theme_use("clam")
        self.configure(bg=p["bg"])
        st.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field"], bordercolor=p["border"],
                     lightcolor=p["border"], darkcolor=p["border"], troughcolor=p["field"], insertcolor=p["fg"],
                     selectbackground=p["sel"], selectforeground="#ffffff", focuscolor=p["sel"])
        st.configure("TLabelframe", background=p["bg"], bordercolor=p["border"])
        st.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"])
        st.configure("TButton", background=p["btn"], foreground=p["fg"], bordercolor=p["border"], focuscolor=p["btn"], padding=(8, 3))
        st.map("TButton", background=[("pressed", p["btn_active"]), ("active", p["btn_active"]), ("disabled", p["panel"])],
               foreground=[("disabled", p["muted"])])
        st.configure("TCheckbutton", background=p["bg"], foreground=p["fg"], indicatorbackground=p["field"],
                     indicatorforeground=p["fg"])
        st.map("TCheckbutton", background=[("active", p["bg"])], indicatorbackground=[("selected", p["sel"]), ("pressed", p["btn"])],
               foreground=[("disabled", p["muted"])])
        st.configure("TNotebook", background=p["bg"], bordercolor=p["border"], borderwidth=1)
        st.configure("TNotebook.Tab", background=p["panel"], foreground=p["muted"], padding=(10, 4), bordercolor=p["border"])
        st.map("TNotebook.Tab", background=[("selected", p["btn"]), ("active", p["btn_active"])],
               foreground=[("selected", p["fg"]), ("active", p["fg"])])
        for name in ("TCombobox", "TSpinbox", "TEntry"):
            st.configure(name, fieldbackground=p["field"], background=p["btn"], foreground=p["fg"], arrowcolor=p["fg"],
                         bordercolor=p["border"], insertcolor=p["fg"], selectbackground=p["sel"], selectforeground="#ffffff")
        st.map("TCombobox", fieldbackground=[("readonly", p["field"]), ("disabled", p["panel"])],
               foreground=[("readonly", p["fg"]), ("disabled", p["muted"])],
               selectbackground=[("readonly", p["field"])], selectforeground=[("readonly", p["fg"])])
        st.configure("TScrollbar", background=p["btn"], troughcolor=p["bg"], arrowcolor=p["fg"], bordercolor=p["bg"])
        st.map("TScrollbar", background=[("active", p["btn_active"])])
        st.configure("TScale", background=p["bg"], troughcolor=p["field"])
        st.configure("TSeparator", background=p["border"])
        for pat, col in (("background", p["field"]), ("foreground", p["fg"]),
                         ("selectBackground", p["sel"]), ("selectForeground", "#ffffff")):
            self.option_add("*TCombobox*Listbox." + pat, col)

    def recolor(self, root):
        """Colours the plain tk widgets (text, lists, sliders) of `root` for the dark theme."""
        if THEME != "dark":
            return
        p = PALETTES["dark"]
        stack = [root]
        while stack:
            w = stack.pop()
            stack.extend(w.winfo_children())
            cls = w.winfo_class()
            try:
                if cls == "Text":
                    if w is getattr(self, "gutter", None):
                        w.configure(background=p["gutter_bg"], foreground=p["gutter_fg"])
                    elif w is not getattr(self, "console", None):
                        w.configure(background=p["field"], foreground=p["fg"], insertbackground=p["fg"],
                                    selectbackground=p["sel"], selectforeground="#ffffff")
                elif cls == "Listbox":
                    w.configure(background=p["field"], foreground=p["fg"], selectbackground=p["sel"],
                                selectforeground="#ffffff", highlightthickness=0)
                elif cls == "Scale":
                    w.configure(background=p["bg"], foreground=p["fg"], troughcolor=p["field"], activebackground=p["btn_active"],
                                highlightthickness=0)
                elif cls == "Label" and str(w.cget("cursor")) == "hand2":
                    w.configure(background=p["bg"], foreground=p["link"])
                elif cls == "Toplevel":
                    w.configure(bg=p["bg"])
            except tk.TclError:
                pass

    def change_theme(self, name):
        if name == THEME:
            return
        set_theme(name)
        cfg = load_config()
        cfg["theme"] = name
        save_config(cfg)
        self.build_ui()

    def change_language(self, code):
        if code == LANG:
            return
        set_language(code)
        cfg = load_config()
        cfg["lang"] = code
        save_config(cfg)
        self.build_ui()

    # ---------------------------------------------------------------- pomocne
    def log(self, direction, text):
        if not hasattr(self, "console"):
            return
        self.console.configure(state="normal")
        self.console.insert("end", "%s %s\n" % (direction, text))
        n = int(self.console.index("end-1c").split(".")[0])
        if n > 3000:
            self.console.delete("1.0", "500.0")
        self.console.see("end")
        self.console.configure(state="disabled")

    def info(self, text):
        self.status_var_bottom.set(text)

    def error(self, text):
        self.status_var_bottom.set("⚠ " + text)
        if not self.headless:
            messagebox.showerror(_("Chyba"), text)

    def send(self, cmd, **kw):
        """Posle prikaz; pri chybe spojeni odpoji UI. Vraci (ok, radky)."""
        try:
            return self.link.cmd(cmd, **kw)
        except LinkError as e:
            self.on_link_error(str(e))
            return False, [str(e)]

    def on_link_error(self, msg):
        self.status_var.set(_("Chyba spojení: ") + msg)
        if not self.link.connected:
            self.set_connected_ui(False)

    def debounce(self, key, fn, ms=140):
        if key in self._debounce_ids:
            self.after_cancel(self._debounce_ids[key])
        self._user_t = time.time()
        self._debounce_ids[key] = self.after(ms, fn)

    def basic_guide(self):
        """Zakladni navod pro AI: z MCU (HELP AI), jinak ulozeny soubor."""
        if self._basic_guide:
            return self._basic_guide
        if self.link.connected:
            ok, lines = self.send("HELP AI", total_timeout=10, quiet=True)
            if ok:
                self._basic_guide = "\n".join(lines[:-1]).strip() + "\n"
                return self._basic_guide
        if BASIC_FALLBACK.exists():
            self._basic_guide = BASIC_FALLBACK.read_text(encoding="utf-8")
            return self._basic_guide
        return _("(Základní návod není k dispozici: připojte MCU a použijte příkaz HELP AI.)")

    def builtin_examples(self):
        text = self.basic_guide()
        blocks = [b for b in re.findall(r"PROG BEGIN\n(.*?)\nPROG END", text, flags=re.S)
                  if "<script lines>" not in b]
        names = [_("Vlny (vestavěné)"), _("Ohňostroj (vestavěný)")]
        return {names[i]: blocks[i] + "\n" for i in range(min(len(blocks), len(names)))}

    # ---------------------------------------------------------------- horni listy
    def _build_top(self):
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 2))
        ttk.Label(top, text="Port:").pack(side="left")
        self.port_var = tk.StringVar()
        self.port_cb = ttk.Combobox(top, textvariable=self.port_var, width=38, state="readonly")
        self.port_cb.pack(side="left", padx=4)
        ttk.Button(top, text=_("Obnovit"), command=self.refresh_ports).pack(side="left")
        self.conn_btn = ttk.Button(top, text=_("Připojit"), command=self.toggle_connect)
        self.conn_btn.pack(side="left", padx=6)
        self.status_var = tk.StringVar(value=_("Nepřipojeno"))
        ttk.Label(top, textvariable=self.status_var).pack(side="left", padx=8)
        self.preview_var = tk.BooleanVar(value=getattr(self, "_preview_on", True))
        ttk.Checkbutton(top, text=_("Živý náhled"), variable=self.preview_var,
                        command=lambda: setattr(self, "_preview_on", self.preview_var.get())).pack(side="right")
        self.dark_var = tk.BooleanVar(value=THEME == "dark")
        ttk.Checkbutton(top, text=_("Tmavý režim"), variable=self.dark_var,
                        command=lambda: self.change_theme("dark" if self.dark_var.get() else "light")).pack(side="right", padx=(0, 12))
        names = [LANGUAGES[c][0] for c in LANGUAGES]
        self.lang_var = tk.StringVar(value=LANGUAGES[LANG][0])
        lang_cb = ttk.Combobox(top, textvariable=self.lang_var, values=names, width=9, state="readonly")
        lang_cb.pack(side="right", padx=(0, 12))
        lang_cb.bind("<<ComboboxSelected>>", lambda e: self.change_language(
            next(c for c in LANGUAGES if LANGUAGES[c][0] == self.lang_var.get())))
        ttk.Label(top, text=_("Jazyk:")).pack(side="right", padx=(0, 4))
        self.preview = tk.Canvas(self, height=26, bg="#101010", highlightthickness=1,
                                 highlightbackground=PALETTES["dark"]["border"] if THEME == "dark" else "#101010")
        self.preview.pack(fill="x", padx=8, pady=(2, 6))
        self.preview.bind("<Configure>", lambda e: self._rebuild_preview(self._prev_n))

    def refresh_ports(self):
        self.ports = list(list_ports.comports())
        labels = ["%s — %s" % (p.device, p.description) for p in self.ports]
        self.port_cb["values"] = labels
        pick = 0
        for i, p in enumerate(self.ports):
            if p.vid == 0x0483 and p.pid == 0x5740:
                pick = i
                break
        if labels:
            self.port_cb.current(pick)

    def selected_port(self):
        i = self.port_cb.current()
        return self.ports[i].device if 0 <= i < len(self.ports) else None

    def auto_connect(self):
        if not self.link.connected and self.ports:
            for p in self.ports:
                if p.vid == 0x0483 and p.pid == 0x5740:
                    self.connect()
                    break

    def toggle_connect(self):
        if self.link.connected:
            self.disconnect()
        else:
            self.connect()

    def connect(self, port=None):
        port = port or self.selected_port()
        if not port:
            self.error(_("Nevybrán žádný port."))
            return False
        try:
            self.link.open(port)
        except Exception as e:
            self.error(_("Nelze otevřít %s:\n%s\n\nPokud port používá jiný program (např. OpenRGB), zavřete ho.") % (port, e))
            return False
        ok, lines = self.send("GET")
        if not ok:
            self.error(_("Zařízení na %s neodpovídá jako WS2812 kontroler.") % port)
            self.link.close()
            return False
        self.model = parse_get(lines)
        self._basic_guide = None
        self.set_connected_ui(True)
        self.apply_model_to_ui()
        self.status_var.set(_("Připojeno: %s") % port)
        return True

    def disconnect(self):
        self._ada_running = False
        self.link.close()
        self.set_connected_ui(False)

    def set_connected_ui(self, on):
        self.conn_btn.configure(text=_("Odpojit") if on else _("Připojit"))
        if on and self.link.ser is not None:
            self.status_var.set(_("Připojeno: %s") % self.link.ser.port)
        if not on:
            self.status_var.set(_("Nepřipojeno"))
            self.info("")

    def refresh(self):
        ok, lines = self.send("GET", quiet=True)
        if ok:
            self.model = parse_get(lines)
            self.apply_model_to_ui()

    def on_close(self):
        self._ada_running = False
        self.link.close()
        self.destroy()

    # ---------------------------------------------------------------- zivy nahled
    def _rebuild_preview(self, n):
        self.preview.delete("all")
        self._prev_ids = []
        self._prev_n = n
        if n <= 0:
            return
        w = max(self.preview.winfo_width(), 100)
        cw = w / n
        for i in range(n):
            self._prev_ids.append(self.preview.create_rectangle(
                i * cw, 0, (i + 1) * cw - (1 if cw > 4 else 0), 26, fill="#000000", width=0))

    def draw_preview(self, hexes):
        if len(hexes) != self._prev_n:
            self._rebuild_preview(len(hexes))
        for rid, h in zip(self._prev_ids, hexes):
            self.preview.itemconfigure(rid, fill="#" + h)

    def _poll(self):
        try:
            if self.link.connected and not self._ada_running:
                self._poll_tick += 1
                if self.preview_var.get():
                    ok, lines = self.send("PIXELS", quiet=True, total_timeout=1.5)
                    if ok and lines and lines[0].startswith("PIXELS"):
                        self.draw_preview(lines[0].split()[1:])
                if self._poll_tick % 15 == 0:
                    ok, lines = self.send("GET", quiet=True, total_timeout=2)
                    if ok:
                        new = parse_get(lines)
                        changed = any(new.get(k) != self.model.get(k) for k in
                                      ("mode", "power", "bright", "leds", "curlimit", "fx", "pal", "safe"))
                        self.model = new
                        self._update_readouts()
                        if changed and time.time() - self._user_t > 2.0:
                            self.apply_model_to_ui()
        finally:
            self.after(130, self._poll)

    def _update_readouts(self):
        m = self.model
        txt = _("Odběr ≈ %s mA%s") % (m.get("current", "?"), "  (LIMIT zasahuje)" if m.get("limiting") else "")
        sl = m.get("sleep", "off")
        if sl != "off":
            txt += _("   |   Spánek za %s") % sl
        if m.get("safe"):
            txt += _("   |   NOUZOVÝ REŽIM")
        if m.get("ada_active"):
            txt += _("   |   Adalight aktivní")
        self.readout_var.set(txt)
        self.ada_status_var.set(_("Příjem Adalight: %s, aktivní: %s, přijato rámců: %s") % (
            "zapnut" if m.get("ada_on") else "vypnut", "ano" if m.get("ada_active") else "ne", m.get("ada_frames", 0)))

    # ---------------------------------------------------------------- zalozka OVLADANI
    def _build_control_tab(self):
        t = self.tab_control = ttk.Frame(self.nb)
        left = ttk.LabelFrame(t, text=_("Efekt"))
        left.pack(side="left", fill="y", padx=6, pady=6)
        self.fx_list = tk.Listbox(left, height=11, width=22, exportselection=False, font=("Segoe UI", 11))
        self.fx_list.pack(padx=6, pady=6)
        self.fx_list.bind("<<ListboxSelect>>", self.on_fx_select)
        self.fx_desc = tk.StringVar()
        ttk.Label(left, textvariable=self.fx_desc, wraplength=190, justify="left").pack(padx=6, pady=(0, 8))

        mid = ttk.Frame(t)
        mid.pack(side="left", fill="both", expand=True, pady=6)

        par = ttk.LabelFrame(mid, text=_("Parametry vybraného efektu"))
        par.pack(fill="x", padx=6)
        self.speed_s = self._scale(par, _("SPEED (rychlost)"), 1, 255, lambda v: self.debounce("speed", self.apply_param))
        self.hue_s = self._scale(par, _("HUE (odstín)"), 0, 255, lambda v: self.debounce("hue", self.apply_param))
        self.sat_s = self._scale(par, _("SAT (sytost)"), 0, 255, lambda v: self.debounce("sat", self.apply_param))
        self.fade_s = self._scale(par, _("FADE (doznívání)"), 1, 255, lambda v: self.debounce("fade", self.apply_param))
        row_c = ttk.Frame(par)
        row_c.pack(fill="x", padx=8, pady=(0, 6))
        self.swatch = tk.Label(row_c, text=_("  barva  "), bg="#ff0000", width=12, relief="sunken")
        self.swatch.pack(side="left")
        self.swatch.bind("<Button-1>", lambda e: self.pick_fx_color())
        ttk.Button(row_c, text=_("Vybrat barvu…"), command=self.pick_fx_color).pack(side="left", padx=8)

        com = ttk.LabelFrame(mid, text=_("Společné"))
        com.pack(fill="x", padx=6, pady=6)
        self.bright_s = self._scale(com, _("Jas"), 0, 255, lambda v: self.debounce("bright", self.apply_bright))
        row = ttk.Frame(com)
        row.pack(fill="x", padx=8, pady=3)
        ttk.Label(row, text=_("Počet LED (1–%d):") % MAX_LEDS).pack(side="left")
        self.leds_var = tk.StringVar(value="30")
        sp = ttk.Spinbox(row, from_=1, to=MAX_LEDS, width=6, textvariable=self.leds_var, command=self.apply_leds)
        sp.pack(side="left", padx=6)
        sp.bind("<Return>", lambda e: self.apply_leds())
        sp.bind("<FocusOut>", lambda e: self.apply_leds())
        ttk.Label(row, text=_("Proudový limit [mA] (0 = vypnuto):")).pack(side="left", padx=(16, 0))
        self.curr_var = tk.StringVar(value="2000")
        ce = ttk.Entry(row, width=7, textvariable=self.curr_var)
        ce.pack(side="left", padx=6)
        ce.bind("<Return>", lambda e: self.apply_curr())
        ttk.Button(row, text=_("Nastavit"), command=self.apply_curr).pack(side="left")
        row2 = ttk.Frame(com)
        row2.pack(fill="x", padx=8, pady=3)
        self.power_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row2, text=_("Zapnuto"), variable=self.power_var, command=self.apply_power).pack(side="left")
        self.safe_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text=_("Nouzový režim"), variable=self.safe_var, command=self.apply_safe).pack(side="left", padx=14)
        ttk.Label(row2, text=_("Spánek za [min]:")).pack(side="left", padx=(14, 0))
        self.sleep_var = tk.StringVar(value="30")
        ttk.Spinbox(row2, from_=1, to=1440, width=5, textvariable=self.sleep_var).pack(side="left", padx=4)
        ttk.Button(row2, text=_("Spustit"), command=lambda: self.send("SLEEP " + self._int(self.sleep_var, 30))).pack(side="left")
        ttk.Button(row2, text=_("Zrušit"), command=lambda: self.send("SLEEP 0")).pack(side="left", padx=4)
        self.readout_var = tk.StringVar(value="")
        ttk.Label(com, textvariable=self.readout_var).pack(anchor="w", padx=8, pady=(2, 6))

        pal = ttk.LabelFrame(mid, text=_("Paleta (efekt Palette) – klikni na barvu"))
        pal.pack(fill="x", padx=6)
        self.pal_btns = []
        for i in range(8):
            b = tk.Button(pal, text=str(i), width=7, height=2, command=lambda i=i: self.choose_palette(i))
            b.pack(side="left", padx=3, pady=6)
            self.pal_btns.append(b)

        act = ttk.Frame(mid)
        act.pack(fill="x", padx=6, pady=8)
        ttk.Button(act, text=_("Uložit do paměti MCU"), command=self.do_save).pack(side="left")
        ttk.Button(act, text=_("Načíst z MCU"), command=self.do_load).pack(side="left", padx=6)
        ttk.Button(act, text=_("Tovární nastavení"), command=self.do_reset).pack(side="left")
        ttk.Button(act, text=_("Restart MCU"), command=self.do_reboot).pack(side="right")

    def _mini_scale(self, parent, label, lo, hi, length, cmd):
        """Small slider with a label on the left and the value on the right (several fit in one row)."""
        ttk.Label(parent, text=label).pack(side="left")
        val = tk.StringVar(value=str(lo))

        def changed(v):
            val.set(str(int(float(v))))
            cmd(v)
        sc = tk.Scale(parent, from_=lo, to=hi, orient="horizontal", length=length, showvalue=False, width=12,
                      sliderlength=20, command=changed)
        sc.pack(side="left", padx=4)
        ttk.Label(parent, textvariable=val, width=5).pack(side="left", padx=(0, 10))
        return sc

    def _scale(self, parent, label, lo, hi, cmd, label_w=18, compact=False):
        f = ttk.Frame(parent)
        f.pack(fill="x", padx=8, pady=2)
        ttk.Label(f, text=label, width=label_w).pack(side="left")
        if compact:                       # value shown to the right: a much lower row
            val = tk.StringVar(value=str(lo))

            def changed(v):
                val.set(str(int(float(v))))
                cmd(v)
            s = tk.Scale(f, from_=lo, to=hi, orient="horizontal", length=360, showvalue=False, width=12,
                         sliderlength=22, command=changed)
            s.pack(side="left", fill="x", expand=True)
            ttk.Label(f, textvariable=val, width=5).pack(side="left")
            return s
        s = tk.Scale(f, from_=lo, to=hi, orient="horizontal", length=360, showvalue=True, command=cmd)
        s.pack(side="left", fill="x", expand=True)
        return s

    @staticmethod
    def _int(var, default):
        try:
            return str(int(float(var.get())))
        except (ValueError, tk.TclError):
            return str(default)

    def selected_fx(self):
        sel = self.fx_list.curselection()
        return sel[0] if sel else self.model.get("mode", 0)

    def apply_model_to_ui(self):
        m = self.model
        if not m:
            return
        self._updating = True
        try:
            names = [m["fx"][i]["name"] if i in m["fx"] else str(i) for i in range(max(m["fx"]) + 1)] if m["fx"] else []
            cur = ["%d  %s" % (i, n) for i, n in enumerate(names)]
            if list(self.fx_list.get(0, "end")) != cur:
                self.fx_list.delete(0, "end")
                for c in cur:
                    self.fx_list.insert("end", c)
            mode = m.get("mode", 0)
            self.fx_list.selection_clear(0, "end")
            self.fx_list.selection_set(mode)
            self.fx_list.see(mode)
            self._show_fx(mode)
            self.bright_s.set(m.get("bright", 0))
            self.leds_var.set(str(m.get("leds", 1)))
            self.curr_var.set(str(m.get("curlimit", 0)))
            self.power_var.set(bool(m.get("power", 1)))
            self.safe_var.set(bool(m.get("safe", 0)))
            for i, b in enumerate(self.pal_btns):
                h = m["pal"][i] if m.get("pal") else ""
                if h:
                    b.configure(bg="#" + h, activebackground="#" + h,
                                fg="#ffffff" if sum(int(h[j:j + 2], 16) for j in (0, 2, 4)) < 380 else "#000000")
            self.ada_var.set(bool(m.get("ada_on", True)))
            self.fw_var.set(_("Verze firmwaru: %s") % m.get("version", "?"))
            self.show_lamp_model()
            self._update_readouts()
            if m.get("leds") and m["leds"] != self._prev_n:
                self._rebuild_preview(m["leds"])
        finally:
            self.update_idletasks()      # Tk calls Scale commands later: flush them while _updating is still set
            self._updating = False

    def _show_fx(self, idx):
        fx = self.model.get("fx", {}).get(idx)
        if not fx:
            return
        self.speed_s.set(fx["speed"])
        self.hue_s.set(fx["hue"])
        self.sat_s.set(fx["sat"])
        self.fade_s.set(fx.get("fade", 128))
        self.fade_s.configure(state="normal" if fx["name"] in FADE_FX else "disabled")
        self.swatch.configure(bg=hue_hex(fx["hue"], fx["sat"]))
        self.fx_desc.set(_(EFFECT_HELP.get(fx["name"], "")))

    def on_fx_select(self, _e=None):
        if self._updating:
            return
        idx = self.selected_fx()
        self._user_t = time.time()
        ok, _ = self.send("MODE %d" % idx)
        if ok:
            self.model["mode"] = idx
            self._show_fx(idx)

    def apply_param(self):
        if self._updating or not self.link.connected:
            return
        e = self.selected_fx()
        for key, scale in (("speed", self.speed_s), ("hue", self.hue_s), ("sat", self.sat_s), ("fade", self.fade_s)):
            v = int(scale.get())
            fx = self.model.get("fx", {}).get(e)
            if fx is not None and fx.get(key) != v:
                if self.send("%s %d %d" % (key.upper(), v, e), quiet=True)[0]:
                    fx[key] = v
        fx = self.model.get("fx", {}).get(e)
        if fx:
            self.swatch.configure(bg=hue_hex(fx["hue"], fx["sat"]))

    def pick_fx_color(self):
        """Colour picker for HUE + SAT of the selected effect."""
        e = self.selected_fx()
        fx = self.model.get("fx", {}).get(e)
        if not fx or not self.link.connected:
            return
        c = colorchooser.askcolor(color=hue_hex(fx["hue"], fx["sat"]), title=_("Barva efektu (HUE/SAT)"))
        if not c or not c[1]:
            return
        rgb = c[1].lstrip("#")
        h, s, _v = colorsys.rgb_to_hsv(*(int(rgb[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))
        self.set_fx_color(int(round(h * 256)) % 256, int(round(s * 255)))

    def set_fx_color(self, hue, sat):
        """Set HUE and SAT of the selected effect (the sliders follow)."""
        self._updating = True
        self.hue_s.set(hue)
        self.sat_s.set(sat)
        self.update_idletasks()
        self._updating = False
        self.apply_param()

    def apply_bright(self):
        if not self._updating and self.link.connected:
            v = int(self.bright_s.get())
            if v != self.model.get("bright") and self.send("BRIGHT %d" % v, quiet=True)[0]:
                self.model["bright"] = v

    def apply_leds(self):
        if self._updating or not self.link.connected:
            return
        n = max(1, min(MAX_LEDS, int(self._int(self.leds_var, 30))))
        self.leds_var.set(str(n))
        if n != self.model.get("leds"):
            if self.send("LEDS %d" % n)[0]:
                self.model["leds"] = n
                self._rebuild_preview(n)

    def apply_curr(self):
        if self._updating or not self.link.connected:
            return
        v = max(0, min(25400, int(self._int(self.curr_var, 2000))))
        if self.send("CURRLIMIT %d" % v)[0]:
            self.model["curlimit"] = v
            self.info(_("Proudový limit nastaven na %s.") % ("vypnuto" if v == 0 else "%d mA" % v))

    def apply_power(self):
        if not self._updating:
            self.send("POWER %d" % (1 if self.power_var.get() else 0))

    def apply_safe(self):
        if not self._updating:
            self.send("SAFE %d" % (1 if self.safe_var.get() else 0))

    # ---------------------------------------------------------------- tab LAMP
    def _fx_names(self):
        fx = self.model.get("fx") or {}
        names = ["%d %s" % (i, fx[i]["name"]) for i in sorted(fx)]
        return names or ["%d %s" % (i, n) for i, n in enumerate(
            ("Solid", "Rainbow", "ColorCycle", "Chase", "Glitter", "Twinkle", "Fire", "Palette", "Script"))]

    def _build_lamp_tab(self):
        t = self.tab_lamp = ttk.Frame(self.nb)
        top = ttk.Frame(t)
        top.pack(fill="x", padx=10, pady=(10, 4))
        self.lamp_state_box = ttk.Frame(top)
        self.lamp_state_box.pack(side="left")
        ttk.Label(top, text=_("Počet kroků:")).pack(side="left", padx=(24, 4))
        self.lamp_count_var = tk.StringVar(value="3")
        sp = ttk.Spinbox(top, from_=1, to=10, width=4, textvariable=self.lamp_count_var, command=self.apply_lamp_count)
        sp.pack(side="left")
        sp.bind("<Return>", lambda e: self.apply_lamp_count())
        sp.bind("<FocusOut>", lambda e: self.apply_lamp_count())
        ttk.Label(top, text=_("Teplota všech barevných kroků:")).pack(side="left", padx=(24, 4))
        for k in (2200, 2700, 4000, 6000):
            ttk.Button(top, text="%d K" % k, width=7, command=lambda k=k: self.set_lamp_temp(None, k)).pack(side="left", padx=2)
        row_f = ttk.Frame(t)
        row_f.pack(fill="x", padx=10, pady=(0, 4))
        self.lamp_fade_s = self._scale(row_f, _("Doba fade [× 0,1 s]"), 0, 100, lambda v: self.debounce("lfade", self.apply_lamp_fade),
                                       label_w=20)
        self.lamp_fade_s.set(10)
        self._lamp_fade_ref = 10
        ttk.Label(t, justify="left", wraplength=960, text=_(
            "Krátký stisk tlačítka PB11: zhasnuto → krok 1 → … → poslední krok → zhasnuto. Podržení: zhasnout; ze zhasnutého stavu "
            "poslední krok. Krok je buď barva (teplota bílé) s jasem, nebo efekt s jeho nastavením (u efektu je jas poměr k celkovému "
            "jasu). Změna mezi dvěma různými efekty: zhasnutí a rozsvícení (každé s nastavenou dobou fade).")).pack(anchor="w", padx=10, pady=(0, 8))
        self.lamp_rows_box = ttk.Frame(t)
        self.lamp_rows_box.pack(fill="x", padx=10)
        self.lamp_rows = []
        self._updating = True
        self._build_lamp_rows(self.model.get("lamp_count") or 3)
        self.update_idletasks()
        self._updating = False

    def _build_lamp_rows(self, n):
        for w in self.lamp_rows_box.winfo_children():
            w.destroy()
        for w in self.lamp_state_box.winfo_children():
            w.destroy()
        self.lamp_rows = []
        ttk.Label(self.lamp_state_box, text=_("Stav:")).pack(side="left")
        ttk.Button(self.lamp_state_box, text=_("Vyp"), width=5, command=lambda: self.send("LAMP 0")).pack(side="left", padx=2)
        names = self._fx_names()
        for i in range(n):
            ttk.Button(self.lamp_state_box, text=str(i + 1), width=3,
                       command=lambda i=i: self.send("LAMP %d" % (i + 1))).pack(side="left", padx=1)
            row = ttk.Frame(self.lamp_rows_box)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=_("Krok %d") % (i + 1), width=7).pack(side="left")
            type_var = tk.StringVar(value=_("Barva"))
            cb = ttk.Combobox(row, textvariable=type_var, values=[_("Barva"), _("Efekt")], width=7, state="readonly")
            cb.pack(side="left", padx=(0, 8))
            cb.bind("<<ComboboxSelected>>", lambda e, i=i: self._lamp_type_changed(i))
            holder = ttk.Frame(row, width=470, height=26)       # shows either the colour or the effect controls
            holder.pack(side="left")
            holder.pack_propagate(False)
            cframe = ttk.Frame(holder)
            fframe = ttk.Frame(holder)
            sw = tk.Label(cframe, text="      ", bg="#ff8c2d")
            sw.pack(side="left", padx=4)
            ttk.Button(cframe, text=_("Barva…"), width=8, command=lambda i=i: self.choose_lamp_color(i)).pack(side="left", padx=(0, 8))
            ts = self._mini_scale(cframe, _("Teplota [K]"), 1500, 6500, 190,
                                  lambda v, i=i: None if self._updating else self.debounce("ltemp%d" % i, lambda i=i: self.apply_lamp_temp(i)))
            fx_var = tk.StringVar(value=names[0])
            fcb = ttk.Combobox(fframe, textvariable=fx_var, values=names, width=18, state="readonly")
            fcb.pack(side="left", padx=4)
            fcb.bind("<<ComboboxSelected>>", lambda e, i=i: self.push_lamp_step(i))
            cframe.pack(side="left")
            ps = self._mini_scale(row, _("Jas [%]"), 1, 100, 150,
                                  lambda v, i=i: None if self._updating else self.debounce("lpct%d" % i, lambda i=i: self.apply_lamp_pct(i)))
            ttk.Button(row, text="▶", width=3, command=lambda i=i: self.send("LAMP %d" % (i + 1))).pack(side="left")
            ts.set(2700)
            # temp_ref / pct_ref: the last value set by the program or sent to the MCU. Tk calls Scale commands late, so a
            # slider handler acts only when the slider differs from it (i.e. the user really moved it).
            self.lamp_rows.append({"type": type_var, "fx": fx_var, "sw": sw, "temp": ts, "pct": ps, "cframe": cframe,
                                   "fframe": fframe, "temp_ref": 2700, "pct_ref": None})

    def _lamp_show_type(self, i):
        r = self.lamp_rows[i]
        is_fx = r["type"].get() == _("Efekt")
        (r["cframe"] if is_fx else r["fframe"]).pack_forget()
        (r["fframe"] if is_fx else r["cframe"]).pack(side="left")

    def _lamp_type_changed(self, i):
        self._lamp_show_type(i)
        self.push_lamp_step(i)

    def _lamp_step_rgb(self, i):
        return ((self.model.get("lamp_steps") or {}).get(i + 1) or {}).get("rgb") or "FF8C2D"

    def _lamp_refresh_model(self):
        """Re-read the lamp settings but only repaint the colour swatches (do not fight a dragged slider)."""
        ok, lines = self.send("GET", quiet=True)
        if ok:
            self.model = parse_get(lines)
            for i, r in enumerate(self.lamp_rows):
                st = (self.model.get("lamp_steps") or {}).get(i + 1)
                if st and st["rgb"]:
                    r["sw"].configure(bg="#" + st["rgb"])

    def push_lamp_step(self, i):
        """Sends the step i definition (type, colour / effect, brightness) to the MCU."""
        if self._updating or not self.link.connected or i >= len(self.lamp_rows):
            return
        r = self.lamp_rows[i]
        pct = int(r["pct"].get())
        if r["type"].get() == _("Efekt"):
            cmd = "LAMP STEP %d FX %d %d" % (i + 1, int(r["fx"].get().split()[0]), pct)
        else:
            cmd = "LAMP STEP %d COLOR %s %d" % (i + 1, self._lamp_step_rgb(i), pct)
        if self.send(cmd, quiet=True)[0]:
            self._lamp_refresh_model()

    def choose_lamp_color(self, i):
        c = colorchooser.askcolor(color="#" + self._lamp_step_rgb(i), title=_("Krok %d") % (i + 1))
        if c and c[1]:
            self.send("LAMP STEP %d COLOR %s %d" % (i + 1, c[1].lstrip("#").upper(), int(self.lamp_rows[i]["pct"].get())))
            self.refresh()

    def set_lamp_temp(self, i, k):
        """Temperature k [K] for step i (0..n-1) or, with i = None, for all colour steps."""
        self._updating = True
        targets = [j for j, r in enumerate(self.lamp_rows) if (i is None and r["type"].get() != _("Efekt")) or j == i]
        for j in targets:
            self.lamp_rows[j]["temp"].set(k)
            self.lamp_rows[j]["temp_ref"] = k
        self.update_idletasks()
        self._updating = False
        for j in targets:
            self._send_lamp_temp(j, k)
        if i is None:
            self.refresh()
        else:
            self._lamp_refresh_model()

    def _send_lamp_temp(self, i, k):
        r = self.lamp_rows[i]
        r["temp_ref"] = k
        return self.send("LAMP STEP %d TEMP %d %d" % (i + 1, k, int(r["pct"].get())), quiet=True)[0]

    def apply_lamp_temp(self, i):
        """The temperature slider of step i was moved by the user."""
        if self._updating or not self.link.connected or i >= len(self.lamp_rows):
            return
        v = int(self.lamp_rows[i]["temp"].get())
        if v != self.lamp_rows[i]["temp_ref"] and self._send_lamp_temp(i, v):
            self._lamp_refresh_model()

    def apply_lamp_pct(self, i):
        """The brightness slider of step i was moved by the user."""
        if self._updating or not self.link.connected or i >= len(self.lamp_rows):
            return
        r = self.lamp_rows[i]
        v = int(r["pct"].get())
        if v != r["pct_ref"]:
            r["pct_ref"] = v
            self.push_lamp_step(i)

    def apply_lamp_fade(self):
        """The fade time slider was moved by the user (units of 0.1 s)."""
        if self._updating or not self.link.connected:
            return
        v = int(self.lamp_fade_s.get())
        if v != self._lamp_fade_ref and self.send("LAMP FADE %d" % v, quiet=True)[0]:
            self._lamp_fade_ref = v
            self.model["lamp_fade"] = v

    def apply_lamp_count(self):
        if self._updating or not self.link.connected:
            return
        n = max(1, min(10, int(self._int(self.lamp_count_var, 3))))
        self.lamp_count_var.set(str(n))
        if n != self.model.get("lamp_count"):
            if self.send("LAMP COUNT %d" % n)[0]:
                self.refresh()

    def show_lamp_model(self):
        """Model -> lamp tab (called from apply_model_to_ui, i.e. with _updating set)."""
        m = self.model
        n = m.get("lamp_count")
        if not n or not hasattr(self, "lamp_rows"):
            return
        if len(self.lamp_rows) != n:
            self._build_lamp_rows(n)
        self.lamp_count_var.set(str(n))
        if m.get("lamp_fade") is not None:
            self.lamp_fade_s.set(m["lamp_fade"])
            self._lamp_fade_ref = m["lamp_fade"]
        names = self._fx_names()
        steps = m.get("lamp_steps") or {}
        for i, r in enumerate(self.lamp_rows):
            st = steps.get(i + 1)
            if not st:
                continue
            r["pct"].set(st["pct"])
            r["pct_ref"] = st["pct"]
            if st["type"] == "FX":
                r["type"].set(_("Efekt"))
                if st["fx"] is not None and st["fx"] < len(names):
                    r["fx"].set(names[st["fx"]])
            else:
                r["type"].set(_("Barva"))
                r["sw"].configure(bg="#" + st["rgb"])
                k = estimate_kelvin(st["rgb"])
                if k:
                    r["temp"].set(k)
                r["temp_ref"] = k or int(r["temp"].get())
            self._lamp_show_type(i)

    def choose_palette(self, i):
        cur = self.model.get("pal", [""] * 8)[i] or "000000"
        c = colorchooser.askcolor(color="#" + cur, title=_("Barva %d v paletě") % i)
        if c and c[1]:
            self.set_palette(i, c[1].lstrip("#"))

    def set_palette(self, i, hexrgb):
        hexrgb = hexrgb.upper()
        if self.send("PAL %d %s" % (i, hexrgb))[0]:
            self.model["pal"][i] = hexrgb
            self.apply_model_to_ui()

    def do_save(self):
        ok, _ = self.send("SAVE")
        self.info(_("Nastavení uloženo do paměti MCU.") if ok else _("Uložení se nezdařilo."))

    def do_load(self):
        if self.send("LOAD")[0]:
            self.refresh()
            self.info(_("Nastavení načteno z paměti MCU."))

    def do_reset(self):
        if self.headless or messagebox.askyesno(_("Tovární nastavení"), _("Obnovit tovární nastavení? (Uloží se až po SAVE / za 10 s.)")):
            if self.send("RESET")[0]:
                self.refresh()

    def do_reboot(self):
        if self.link.connected:
            self.send("REBOOT")
            self.disconnect()
            self.status_var.set(_("MCU se restartuje – za chvíli klikněte na Připojit."))

    # ---------------------------------------------------------------- zalozka SKRIPT
    def _build_script_tab(self):
        t = self.tab_script = ttk.Frame(self.nb)
        bar = ttk.Frame(t)
        bar.pack(fill="x", padx=6, pady=6)
        ttk.Button(bar, text=_("Nový"), command=self.script_new).pack(side="left")
        ttk.Button(bar, text=_("Otevřít…"), command=self.script_open).pack(side="left", padx=4)
        ttk.Button(bar, text=_("Uložit…"), command=self.script_save).pack(side="left")
        self.examples_btn = ttk.Menubutton(bar, text=_("Příklady"))
        self.examples_btn.pack(side="left", padx=8)
        self.examples_menu = tk.Menu(self.examples_btn, tearoff=0, postcommand=self._fill_examples_menu)
        self.examples_btn["menu"] = self.examples_menu
        ttk.Button(bar, text=_("Nahrát do MCU a spustit (F5)"), command=self.upload_script).pack(side="left", padx=14)
        ttk.Button(bar, text=_("Stav (PROG STATUS)"), command=self.script_status).pack(side="left")
        ttk.Button(bar, text=_("Smazat skript v MCU"), command=self.script_clear).pack(side="right")

        body = ttk.Frame(t)
        body.pack(fill="both", expand=True, padx=6)
        P = PALETTES[THEME]
        self.gutter = tk.Text(body, width=4, padx=4, takefocus=0, border=0, background=P["gutter_bg"],
                              foreground=P["gutter_fg"], font=("Consolas", 11), state="disabled")
        self.gutter.pack(side="left", fill="y")
        self.editor = tk.Text(body, wrap="none", undo=True, font=("Consolas", 11), tabs=("1c",))
        sb = ttk.Scrollbar(body, orient="vertical", command=self._editor_yview)
        self.editor.configure(yscrollcommand=lambda a, b: (sb.set(a, b), self.gutter.yview_moveto(a)))
        self.editor.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.editor.tag_configure("comment", foreground=P["comment"])
        self.editor.tag_configure("keyword", foreground=P["kw"], font=("Consolas", 11, "bold"))
        self.editor.tag_configure("func", foreground=P["func"])
        self.editor.tag_configure("const", foreground=P["const"])
        self.editor.tag_configure("number", foreground=P["number"])
        self.editor.tag_configure("errline", background=P["errline"])
        self.editor.bind("<<Modified>>", self._on_edit)
        self.editor.bind("<KeyRelease>", lambda e: self._update_cursor())
        self.editor.bind("<ButtonRelease>", lambda e: self._update_cursor())
        self.script_status_var = tk.StringVar(value="")
        self.script_err_var = tk.StringVar(value="")
        ttk.Label(t, textvariable=self.script_err_var, foreground=P["err"]).pack(fill="x", padx=8, pady=(4, 0))
        ttk.Label(t, textvariable=self.script_status_var).pack(fill="x", padx=8, pady=(0, 6))
        self.editor.insert("1.0", _("; Nový skript – viz záložka AI pomocník nebo menu Příklady\n"
                                  "FOR i = 0 TO N - 1\n  PIXH i, HUE, SAT, 120\nEND\n"))
        self._on_edit()

    def _editor_yview(self, *args):
        self.editor.yview(*args)
        self.gutter.yview(*args)

    def _fill_examples_menu(self):
        self.examples_menu.delete(0, "end")
        items = []
        if EXAMPLES_DIR.exists():
            for p in sorted(EXAMPLES_DIR.glob("*.txt")):
                items.append((p.stem.capitalize() + _(" (příklad)"), p.read_text(encoding="utf-8")))
        try:
            for name, src in self.builtin_examples().items():
                items.append((name, src))
        except Exception:
            pass
        for name, src in items:
            self.examples_menu.add_command(label=name, command=lambda s=src: self.script_set(s))
        if not items:
            self.examples_menu.add_command(label=_("(žádné příklady)"), state="disabled")

    def script_text(self):
        return self.editor.get("1.0", "end-1c")

    def script_set(self, text):
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text.rstrip("\n") + "\n")
        self.script_err_var.set("")
        self.editor.tag_remove("errline", "1.0", "end")
        self._on_edit()

    def script_new(self):
        self.script_set(_("; Nový skript\n"))

    def script_open(self):
        p = filedialog.askopenfilename(title=_("Otevřít skript"), filetypes=[(_("Skript"), "*.txt *.wsl"), (_("Vše"), "*.*")])
        if p:
            self.script_set(Path(p).read_text(encoding="utf-8", errors="replace"))
            self.info(_("Načteno: ") + p)

    def script_save(self):
        p = filedialog.asksaveasfilename(title=_("Uložit skript"), defaultextension=".txt",
                                         filetypes=[(_("Skript"), "*.txt"), (_("Vše"), "*.*")])
        if p:
            Path(p).write_text(self.script_text(), encoding="utf-8")
            self.info(_("Uloženo: ") + p)

    def _on_edit(self, _e=None):
        if not self.editor.edit_modified():
            return
        self.editor.edit_modified(False)
        self.debounce("hl", self._highlight, 200)
        self._update_gutter()
        self._update_cursor()

    def _update_gutter(self):
        n = int(self.editor.index("end-1c").split(".")[0])
        self.gutter.configure(state="normal")
        self.gutter.delete("1.0", "end")
        self.gutter.insert("1.0", "\n".join(str(i) for i in range(1, n + 1)))
        self.gutter.configure(state="disabled")
        self.gutter.yview_moveto(self.editor.yview()[0])

    def _update_cursor(self):
        ln, col = self.editor.index("insert").split(".")
        lines, _off = prepare_script(self.script_text())
        self.script_status_var.set(_("Řádek %s, sloupec %d   |   %d řádků skriptu") % (ln, int(col) + 1, len(lines)))

    def _highlight(self):
        ed = self.editor
        for tag in ("comment", "keyword", "func", "const", "number"):
            ed.tag_remove(tag, "1.0", "end")
        for ln, line in enumerate(ed.get("1.0", "end-1c").split("\n"), 1):
            semi = line.find(";")
            code = line if semi < 0 else line[:semi]
            if semi >= 0:
                ed.tag_add("comment", "%d.%d" % (ln, semi), "%d.%d" % (ln, len(line)))
            for m in re.finditer(r"\b0[xX][0-9A-Fa-f]+\b|\b\d+\b|\b[A-Z_][A-Z_0-9]*\b", code):
                w = m.group(0)
                tag = ("number" if w[0].isdigit() else "keyword" if w in KEYWORDS else
                       "func" if w in FUNCS else "const" if w in CONSTS else None)
                if tag:
                    ed.tag_add(tag, "%d.%d" % (ln, m.start()), "%d.%d" % (ln, m.end()))

    def upload_script(self, text=None):
        """Nahraje skript do MCU. Vraci True pri uspechu."""
        if not self.link.connected:
            self.error(_("Nejdřív se připojte k MCU."))
            return False
        text = self.script_text() if text is None else text
        lines, offset = prepare_script(text)
        if not any(l.strip() and not l.strip().startswith(";") for l in lines):
            self.error(_("Skript je prázdný."))
            return False
        self.editor.tag_remove("errline", "1.0", "end")
        try:
            ok, out = self.link.upload(lines)
        except LinkError as e:
            self.on_link_error(str(e))
            return False
        if ok:
            self.last_error = ""
            self.script_err_var.set("")
            info = next((l for l in out if l.startswith("PROG ")), "OK")
            self.info(_("Skript nahrán a spuštěn: ") + info)
            self._save_history(text)
            self.refresh()
            return True
        err = next((l for l in out if l.startswith("ERR")), "ERR")
        self.last_error = err
        self.script_err_var.set("MCU: " + err)
        m = re.search(r"line (\d+)", err)
        if m:
            ln = int(m.group(1)) + offset
            self.editor.tag_add("errline", "%d.0" % ln, "%d.0 lineend+1c" % ln)
            self.editor.see("%d.0" % ln)
        self.info(_("Skript nebyl přijat (původní skript v MCU zůstal)."))
        return False

    def _save_history(self, text):
        try:
            HIST_DIR.mkdir(parents=True, exist_ok=True)
            (HIST_DIR / (datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".txt")).write_text(text, encoding="utf-8")
        except OSError:
            pass

    def script_status(self):
        ok, lines = self.send("PROG STATUS")
        self.script_status_var.set("  ".join(l for l in lines if l != "OK"))

    def script_clear(self):
        if self.headless or messagebox.askyesno(_("Smazat skript"), _("Smazat uložený skript v MCU (vrátí se ohňostroj)?")):
            if self.send("PROG CLEAR")[0]:
                self.info(_("Skript smazán, v MCU je opět výchozí ohňostroj."))

    # ---------------------------------------------------------------- zalozka AI
    def _build_ai_tab(self):
        t = self.tab_ai = ttk.Frame(self.nb)
        top = ttk.LabelFrame(t, text=_("1) Sestavení promptu pro AI chat (ChatGPT, Claude, Gemini…)"))
        top.pack(fill="both", expand=True, padx=6, pady=6)
        opts = ttk.Frame(top)
        opts.pack(fill="x", padx=6, pady=4)
        self.ai_opts = {}
        for n, (key, label, default) in enumerate((("basic", _("Základní návod z MCU (HELP AI)"), True),
                                                   ("adv", _("Pokročilý návod a doporučené postupy"), True),
                                                   ("examples", _("Ověřené ukázkové skripty"), True),
                                                   ("device", _("Údaje o pásku (počet LED…)"), True),
                                                   ("script", _("Skript z editoru (pro úpravu)"), False),
                                                   ("error", _("Poslední chybu z MCU"), False))):
            v = tk.BooleanVar(value=default)
            self.ai_opts[key] = v
            ttk.Checkbutton(opts, text=label, variable=v).grid(row=n // 3, column=n % 3, sticky="w", padx=8, pady=1)
        ttk.Label(top, text=_("Co má efekt dělat (česky nebo anglicky):")).pack(anchor="w", padx=8)
        self.ai_task = tk.Text(top, height=4, wrap="word", font=("Segoe UI", 11))
        self.ai_task.pack(fill="x", padx=8, pady=4)
        self.ai_task.insert("1.0", _("Vytvoř efekt: "))
        b = ttk.Frame(top)
        b.pack(fill="x", padx=8, pady=2)
        ttk.Button(b, text=_("Sestavit prompt a zkopírovat do schránky"), command=self.ai_build_copy).pack(side="left")
        ttk.Button(b, text=_("Uložit prompt do souboru…"), command=self.ai_save_prompt).pack(side="left", padx=6)
        self.ai_info = tk.StringVar(value="")
        ttk.Label(b, textvariable=self.ai_info).pack(side="left", padx=10)
        self.ai_out = tk.Text(top, height=10, wrap="word", font=("Consolas", 9), state="disabled")
        self.ai_out.pack(fill="both", expand=True, padx=8, pady=6)

        rep = ttk.LabelFrame(t, text=_("2) Odpověď AI – vložte sem celý text (blok ``` se rozpozná automaticky)"))
        rep.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.ai_reply = tk.Text(rep, height=9, wrap="none", font=("Consolas", 10))
        self.ai_reply.pack(fill="both", expand=True, padx=8, pady=4)
        rb = ttk.Frame(rep)
        rb.pack(fill="x", padx=8, pady=(0, 6))
        ttk.Button(rb, text=_("Vložit schránku"), command=self.ai_paste).pack(side="left")
        ttk.Button(rb, text=_("Do editoru skriptu"), command=lambda: self.ai_to_editor(False)).pack(side="left", padx=6)
        ttk.Button(rb, text=_("Nahrát přímo do MCU"), command=lambda: self.ai_to_editor(True)).pack(side="left")

    def build_prompt(self, task=None):
        o = {k: v.get() for k, v in self.ai_opts.items()}
        task = (task if task is not None else self.ai_task.get("1.0", "end-1c")).strip()
        parts = [AI_INTRO]
        if o["basic"]:
            parts.append("======== CONTROLLER LANGUAGE GUIDE (basic) ========\n" + self.basic_guide().strip())
        if o["adv"] and ADV_GUIDE.exists():
            parts.append(ADV_GUIDE.read_text(encoding="utf-8").strip())
        if o["examples"] and EXAMPLES_DIR.exists():
            ex = []
            for p in sorted(EXAMPLES_DIR.glob("*.txt")):
                ex.append("--- EXAMPLE: %s ---\nPROG BEGIN\n%s\nPROG END" % (p.stem, p.read_text(encoding="utf-8").rstrip()))
            if ex:
                parts.append("\n\n".join(ex))
        if o["device"]:
            m = self.model
            ctx = ["======== THIS USER'S CONTROLLER ========",
                   "LED count N = %s (the strip is 1-D; index 0 is the start)." % m.get("leds", "unknown")]
            if m.get("fx"):
                ctx.append("Existing built-in effects: " + ", ".join(v["name"] for _, v in sorted(m["fx"].items())) +
                           ". The user wants NEW behaviour, not a copy of these.")
            parts.append("\n".join(ctx))
        if o["script"] and self.script_text().strip():
            parts.append("======== CURRENT SCRIPT IN THE EDITOR (modify it if the request says so) ========\n"
                         "PROG BEGIN\n" + "\n".join(prepare_script(self.script_text())[0]) + "\nPROG END")
        if o["error"] and self.last_error:
            parts.append("======== LAST ERROR REPORTED BY THE CONTROLLER ========\n" + self.last_error)
        parts.append("======== USER REQUEST ========\n" + task)
        return "\n\n".join(parts) + "\n"

    def ai_build_copy(self):
        prompt = self.build_prompt()
        self.ai_out.configure(state="normal")
        self.ai_out.delete("1.0", "end")
        self.ai_out.insert("1.0", prompt)
        self.ai_out.configure(state="disabled")
        self.clipboard_clear()
        self.clipboard_append(prompt)
        self.ai_info.set(_("Zkopírováno: %d znaků (≈ %d tokenů). Vložte do AI chatu.") % (len(prompt), len(prompt) // 4))
        return prompt

    def ai_save_prompt(self):
        p = filedialog.asksaveasfilename(title=_("Uložit prompt"), defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if p:
            Path(p).write_text(self.build_prompt(), encoding="utf-8")
            self.info(_("Prompt uložen: ") + p)

    def ai_paste(self):
        try:
            self.ai_reply.delete("1.0", "end")
            self.ai_reply.insert("1.0", self.clipboard_get())
        except tk.TclError:
            self.info(_("Schránka je prázdná."))

    def ai_to_editor(self, upload):
        raw = self.ai_reply.get("1.0", "end-1c")
        if not raw.strip():
            self.error(_("Vložte nejdřív odpověď AI."))
            return False
        code = extract_script(raw)
        lines, _ = prepare_script(code)
        self.script_set("\n".join(lines))
        self.nb.select(self.tab_script)
        if upload:
            return self.upload_script()
        self.info(_("Skript vložen do editoru. Nahrajte ho tlačítkem / F5."))
        return True

    # ---------------------------------------------------------------- zalozka SOUBORY
    def _build_files_tab(self):
        t = self.tab_files = ttk.Frame(self.nb)
        f = ttk.LabelFrame(t, text=_("Paměť MCU"))
        f.pack(fill="x", padx=6, pady=6)
        ttk.Button(f, text=_("Načíst nastavení z MCU"), command=self.mem_read).pack(side="left", padx=6, pady=6)
        ttk.Button(f, text=_("Uložit do paměti MCU (SAVE)"), command=self.do_save).pack(side="left")
        ttk.Button(f, text=_("Tovární nastavení"), command=self.do_reset).pack(side="left", padx=6)
        g = ttk.LabelFrame(t, text=_("Soubory"))
        g.pack(fill="x", padx=6, pady=6)
        ttk.Button(g, text=_("Uložit projekt do souboru…"), command=self.project_save).pack(side="left", padx=6, pady=6)
        ttk.Button(g, text=_("Načíst projekt ze souboru a poslat do MCU…"), command=self.project_load).pack(side="left")
        ttk.Button(g, text=_("Exportovat jako příkazy (.txt)…"), command=self.commands_export).pack(side="left", padx=6)
        ttk.Button(g, text=_("Složka s historií skriptů"), command=self.open_history).pack(side="right", padx=6)
        note = (_("Projekt (.json) obsahuje nastavení všech efektů, paletu, jas, počet LED, proudový limit a "
                "SKRIPT z editoru.\nMCU si pamatuje jen přeložený skript (bez zdrojového textu), proto GUI ukládá "
                "každý nahraný skript do složky historie a zdroj patří do projektu."))
        ttk.Label(t, text=note, wraplength=900, justify="left").pack(anchor="w", padx=10, pady=4)
        self.mem_text = tk.Text(t, height=18, font=("Consolas", 10), state="disabled")
        self.mem_text.pack(fill="both", expand=True, padx=6, pady=6)

    def mem_summary(self, m):
        out = [_("Jas: %s   LED: %s   Proudový limit: %s mA   Aktivní efekt: %s") % (
            m.get("bright"), m.get("leds"), m.get("curlimit"), m.get("fx", {}).get(m.get("mode"), {}).get("name"))]
        for i, fx in sorted(m.get("fx", {}).items()):
            out.append("  %d %-11s SPEED=%-3d HUE=%-3d SAT=%-3d FADE=%-3d" % (i, fx["name"], fx["speed"], fx["hue"], fx["sat"],
                                                                                 fx.get("fade", 128)))
        out.append("Lamp: %s steps, fade %s x 0.1 s" % (m.get("lamp_count"), m.get("lamp_fade")))
        out.append("Paleta: " + " ".join(m.get("pal", [])))
        return "\n".join(out)

    def mem_show(self, text):
        self.mem_text.configure(state="normal")
        self.mem_text.delete("1.0", "end")
        self.mem_text.insert("1.0", text)
        self.mem_text.configure(state="disabled")

    def mem_read(self):
        self.refresh()
        self.mem_show(self.mem_summary(self.model))
        self.info(_("Nastavení přečteno z MCU."))

    def project_dict(self):
        m = self.model
        return {
            "format": "ws2812-project", "version": 1,
            "saved": datetime.datetime.now().isoformat(timespec="seconds"),
            "settings": {
                "mode": m.get("mode"), "bright": m.get("bright"), "leds": m.get("leds"),
                "curlimit": m.get("curlimit"),
                "fx": {str(i): {k: v for k, v in fx.items()} for i, fx in m.get("fx", {}).items()},
                "pal": m.get("pal"),
                "lamp": {"count": m.get("lamp_count"), "fade": m.get("lamp_fade"),
                         "steps": {str(k): dict(v) for k, v in (m.get("lamp_steps") or {}).items()}},
            },
            "script": self.script_text(),
        }

    def project_save(self, path=None):
        path = path or filedialog.asksaveasfilename(title=_("Uložit projekt"), defaultextension=".json",
                                                    filetypes=[("Projekt WS2812", "*.json")])
        if path:
            Path(path).write_text(json.dumps(self.project_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
            self.info(_("Projekt uložen: ") + path)
        return path

    def apply_settings(self, s):
        """Posle nastaveni z projektu do MCU. Vraci pocet neuspesnych prikazu."""
        cmds = []
        if s.get("leds"):
            cmds.append("LEDS %d" % s["leds"])
        if s.get("bright") is not None:
            cmds.append("BRIGHT %d" % s["bright"])
        if s.get("curlimit") is not None:
            cmds.append("CURRLIMIT %d" % s["curlimit"])
        for i, fx in sorted(s.get("fx", {}).items(), key=lambda kv: int(kv[0])):
            cmds += ["SPEED %d %s" % (fx["speed"], i), "HUE %d %s" % (fx["hue"], i), "SAT %d %s" % (fx["sat"], i),
                     "FADE %d %s" % (fx.get("fade", 128), i)]
        for i, h in enumerate(s.get("pal") or []):
            if h:
                cmds.append("PAL %d %s" % (i, h))
        cmds += lamp_commands(s.get("lamp"))
        if s.get("mode") is not None:
            cmds.append("MODE %d" % s["mode"])
        bad = 0
        for c in cmds:
            if not self.send(c, quiet=True)[0]:
                bad += 1
                self.log("!", _("příkaz selhal: ") + c)
        return bad

    def project_load(self, path=None, upload=None):
        path = path or filedialog.askopenfilename(title=_("Načíst projekt"), filetypes=[("Projekt WS2812", "*.json")])
        if not path:
            return False
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8"))
            if d.get("format") != "ws2812-project":
                raise ValueError(_("Soubor není projekt WS2812."))
        except (OSError, ValueError) as e:
            self.error(_("Projekt nelze načíst: %s") % e)
            return False
        bad = self.apply_settings(d.get("settings", {}))
        script = d.get("script", "")
        if script.strip():
            self.script_set(script)
            if upload is None:
                upload = self.headless or messagebox.askyesno(_("Skript"), _("Projekt obsahuje skript. Nahrát ho také do MCU?"))
            if upload:
                self.upload_script()
        self.send("SAVE")
        self.refresh()
        self.info(_("Projekt načten a poslán do MCU (%d chyb).") % bad)
        return bad == 0

    def commands_export(self):
        p = filedialog.asksaveasfilename(title=_("Export příkazů"), defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if not p:
            return
        m = self.model
        lines = [_("; Příkazy pro terminál MCU (vložit po jednom řádku)"), "LEDS %s" % m.get("leds"),
                 "BRIGHT %s" % m.get("bright"), "CURRLIMIT %s" % m.get("curlimit")]
        for i, fx in sorted(m.get("fx", {}).items()):
            lines += ["SPEED %d %d" % (fx["speed"], i), "HUE %d %d" % (fx["hue"], i), "SAT %d %d" % (fx["sat"], i),
                      "FADE %d %d" % (fx.get("fade", 128), i)]
        lines += ["PAL %d %s" % (i, h) for i, h in enumerate(m.get("pal", [])) if h]
        lines += lamp_commands({"count": m.get("lamp_count"), "fade": m.get("lamp_fade"), "steps": m.get("lamp_steps")})
        lines += ["MODE %s" % m.get("mode"), "SAVE"]
        Path(p).write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.info(_("Příkazy uloženy: ") + p)

    def open_history(self):
        HIST_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(HIST_DIR))      # Windows
        except AttributeError:
            self.info("Historie: " + str(HIST_DIR))

    # ---------------------------------------------------------------- zalozka ADALIGHT
    # ---------------------------------------------------------------- tab ABOUT
    def _build_about_tab(self):
        t = self.tab_about = ttk.Frame(self.nb)
        box = ttk.Frame(t)
        box.pack(anchor="nw", padx=24, pady=18, fill="x")
        big, norm = ("Segoe UI", 21, "bold"), ("Segoe UI", 11)
        ttk.Label(box, text=APP_NAME, font=big).pack(anchor="w")
        ttk.Label(box, text=_("Verze GUI: %s") % APP_VERSION, font=norm).pack(anchor="w", pady=(8, 0))
        self.fw_var = tk.StringVar(value=_("Verze firmwaru: nepřipojeno"))
        ttk.Label(box, textvariable=self.fw_var, font=norm).pack(anchor="w")
        ttk.Label(box, text=_("Autor: %s") % APP_AUTHOR, font=norm).pack(anchor="w", pady=(10, 0))
        row = ttk.Frame(box)
        row.pack(anchor="w")
        ttk.Label(row, text=_("Stránka projektu:"), font=norm).pack(side="left")
        link = tk.Label(row, text=APP_URL, fg="#0645ad", cursor="hand2", font=("Segoe UI", 11, "underline"))
        link.pack(side="left", padx=6)
        link.bind("<Button-1>", lambda e: webbrowser.open(APP_URL))
        ttk.Label(box, text=_("Licence"), font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(18, 2))
        ttk.Label(box, justify="left", wraplength=880, font=norm,
                  text=_("Volná licence (MIT) s podmínkou uvedení původu.\n"
                         "Software můžete zdarma používat, kopírovat, upravovat a šířit, i komerčně. V každém forku, "
                         "úpravě nebo odvozeném díle (zdrojový kód i binární podoba) musí být uveden původní software "
                         "„%s“, jeho autor %s a odkaz na projekt %s – v dokumentaci (README) i v informacích o programu "
                         "(záložka „O programu“, příkaz VERSION).\n"
                         "Software je poskytován „tak jak je“, bez jakékoli záruky.")
                  % (APP_NAME, APP_AUTHOR, APP_URL)).pack(anchor="w")
        btns = ttk.Frame(box)
        btns.pack(anchor="w", pady=12)
        ttk.Button(btns, text=_("Celé znění licence"), command=self.show_license).pack(side="left")
        ttk.Button(btns, text=_("Zkopírovat text s uvedením původu"), command=self.copy_attribution).pack(side="left", padx=8)
        ttk.Button(btns, text=_("Otevřít stránku projektu"), command=lambda: webbrowser.open(APP_URL)).pack(side="left")
        ttk.Label(box, justify="left", wraplength=880, font=("Segoe UI", 10),
                  text=_("Použité komponenty: Python + tkinter, pyserial (GUI); PlatformIO, STM32duino / Arduino core pro STM32 (firmware).")
                  ).pack(anchor="w", pady=(10, 0))

    def copy_attribution(self):
        self.clipboard_clear()
        self.clipboard_append(ATTRIBUTION)
        self.info(_("Zkopírováno: ") + ATTRIBUTION)

    def show_license(self):
        try:
            text = LICENSE_FILE.read_text(encoding="utf-8")
        except OSError:
            text = "%s v%s\nCopyright (c) 2026 %s\n%s\n\nMIT License with attribution requirement (the LICENSE file was not found next to the program)." % (
                APP_NAME, APP_VERSION, APP_AUTHOR, APP_URL)
        win = tk.Toplevel(self)
        win.title(_("Licence"))
        win.geometry("760x560")
        txt = tk.Text(win, wrap="word", font=("Consolas", 10))
        txt.insert("1.0", text)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True)
        self.recolor(win)

    def _build_ada_tab(self):
        t = self.tab_ada = ttk.Frame(self.nb)
        txt = (
            _("USB režim Adalight\n\n"
            "MCU rozumí protokolu Adalight (rámec: 'Ada', počet LED-1 jako dva bajty, kontrolní bajt, RGB data). "
            "Jakmile dorazí rámec, má obraz z PC přednost před efekty; 30 s bez rámců = zpět k efektu. "
            "Jas se bere z PC programu (MCU nepřidává svůj jas), proudový limit platí vždy.\n\n"
            "Zapojení do OpenRGB (nebo Hyperion, Prismatik…):\n"
            "  1. V tomto GUI klikněte na „Odpojit“ (port může používat jen jeden program).\n"
            "  2. V OpenRGB otevřete nastavení sériových zařízení (Adalight / Serial devices) a přidejte zařízení:\n"
            "     port = COM port MCU, rychlost = 115200 (u USB CDC nezáleží), počet LED = počet LED v MCU.\n"
            "  3. Spusťte hledání zařízení – pásek se objeví jako nové zařízení a lze mu nastavit barvu/efekt.\n"
            "  4. Po zavření OpenRGB se po 30 s vrátí na vlastní efekt (nebo v GUI: Adalight vypnout/zapnout).\n\n"
            "Test z tohoto GUI pošle 6 s duhovou animaci přes Adalight (ověří, že příjem funguje).")
        )
        ttk.Label(t, text=txt, wraplength=900, justify="left").pack(anchor="w", padx=12, pady=10)
        row = ttk.Frame(t)
        row.pack(fill="x", padx=12, pady=4)
        self.ada_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text=_("Příjem Adalight zapnut"), variable=self.ada_var, command=self.apply_ada).pack(side="left")
        ttk.Button(row, text=_("Test: duha přes Adalight"), command=self.ada_test_start).pack(side="left", padx=14)
        ttk.Button(row, text=_("Zastavit test"), command=self.ada_test_stop).pack(side="left")
        ttk.Button(row, text="Odpojit od portu (uvolnit pro OpenRGB)", command=self.disconnect).pack(side="right")
        self.ada_status_var = tk.StringVar(value="")
        ttk.Label(t, textvariable=self.ada_status_var).pack(anchor="w", padx=12, pady=(8, 2))
        row2 = ttk.Frame(t)
        row2.pack(fill="x", padx=12, pady=4)
        ttk.Button(row2, text=_("Test rychlosti (doporučí baudrate)"), command=self.ada_speed_start).pack(side="left")
        self.ada_speed_var = tk.StringVar(value="")
        ttk.Label(row2, textvariable=self.ada_speed_var).pack(side="left", padx=12)
        self.ada_speed_out = tk.Text(t, height=11, font=("Consolas", 10), state="disabled")
        self.ada_speed_out.pack(fill="x", padx=12, pady=(0, 8))
        self._ada_speed = False
        self._ada_cancel = False

    def apply_ada(self):
        if not self._updating:
            self.send("ADALIGHT %d" % (1 if self.ada_var.get() else 0))

    @staticmethod
    def ada_frame(colors):
        n = len(colors)
        c = n - 1
        hi, lo = c >> 8, c & 255
        body = bytearray()
        for r, g, b in colors:
            body += bytes((r, g, b))
        return b"Ada" + bytes((hi, lo, hi ^ lo ^ 0x55)) + bytes(body)

    def ada_test_start(self):
        if not self.link.connected:
            self.error(_("Nejdřív se připojte k MCU."))
            return
        self.send("ADALIGHT 1")
        self._ada_running = True
        self._ada_t0 = time.time()
        self._ada_tick()

    def _ada_tick(self):
        if not self._ada_running or not self.link.connected:
            return
        t = time.time() - self._ada_t0
        if t > 6:
            self.ada_test_stop()
            return
        n = self.model.get("leds", 30)
        cols = []
        for i in range(n):
            r, g, b = colorsys.hsv_to_rgb(((i / n) + t * 0.25) % 1.0, 1.0, 1.0)
            cols.append((int(r * 255), int(g * 255), int(b * 255)))
        try:
            self.link.write_raw(self.ada_frame(cols))
        except LinkError as e:
            self.on_link_error(str(e))
            self._ada_running = False
            return
        self.draw_preview(["%02x%02x%02x" % c for c in cols])
        self.after(33, self._ada_tick)

    # ---- speed test: recommends the highest baud rate that runs without errors
    def _ada_counters(self):
        """(received frames, damaged frames) from the MCU."""
        ok, lines = self.link.cmd("GET", quiet=True)
        m = parse_get(lines)
        return m.get("ada_frames", 0), m.get("ada_bad", 0)

    @staticmethod
    def _ada_pattern(n, k):
        return [((k * 7 + i * 3) & 255, (k + i * 5) & 255, (i * 11 + k * 13) & 255) for i in range(n)]

    def ada_speed_run(self, secs=5.0, bauds=ADA_BAUDS, progress=None, on_result=None, cancel=lambda: False):
        """Blocking test (runs in a thread in the GUI). The USB CDC port ignores the baud rate, so every rate is
        emulated: frames are sent at the pace a real serial line of that speed would carry them (10 bits per byte) for
        `secs` seconds. A rate passes when the MCU received every frame, counted no damaged frame and shows the last frame
        correctly. The next rate is tested only if the previous one passed. Returns (results, recommended baud or None)."""
        link = self.link
        if not link.connected:
            raise LinkError(_("Není připojeno"))
        ser = link.ser
        n = self.model.get("leds") or 30
        old_baud = ser.baudrate
        results, recommended = [], None
        link.cmd("ADALIGHT 0", quiet=True)
        link.cmd("ADALIGHT 1", quiet=True)
        try:
            for b in bauds:
                if cancel():
                    break
                ser.baudrate = b
                time.sleep(0.3)
                ser.reset_input_buffer()
                base_f, base_b = self._ada_counters()
                sent, werr, last = 0, False, None
                period = (n * 3 + 6) * 10.0 / b          # seconds a serial line of this speed needs for one frame
                t0 = time.perf_counter()
                nxt = t0
                while time.perf_counter() - t0 < secs and not cancel():
                    last = self._ada_pattern(n, sent)
                    try:
                        ser.write(self.ada_frame(last))
                    except (serial.SerialException, OSError):
                        werr = True
                        break
                    sent += 1
                    if progress and sent % 25 == 0:
                        progress(b, time.perf_counter() - t0, secs)
                    nxt += period
                    while True:                           # precise pacing (sleep, then spin for the last 2 ms)
                        rest = nxt - time.perf_counter()
                        if rest <= 0:
                            break
                        if rest > 0.003:
                            time.sleep(rest - 0.002)
                dur = max(time.perf_counter() - t0, 1e-6)
                time.sleep(0.4)
                try:
                    ser.reset_output_buffer()
                except Exception:
                    pass
                ser.reset_input_buffer()
                got_f, got_b = self._ada_counters()
                ok, lines = link.cmd("PIXELS", quiet=True)
                shown = lines[0].split()[1:] if ok and lines else []
                want = ["%02X%02X%02X" % c for c in last] if last else []
                r = {"baud": b, "sent": sent, "got": got_f - base_f, "bad": got_b - base_b, "write_error": werr,
                     "pixels_ok": shown == want, "fps": sent / dur, "kBps": sent * (n * 3 + 6) / dur / 1024.0, "secs": dur}
                r["ok"] = (sent > 0 and r["got"] == sent and r["bad"] == 0 and not werr and r["pixels_ok"]
                           and not cancel() and dur >= min(secs, 5.0) * 0.9)
                results.append(r)
                if on_result:
                    on_result(r)
                if not r["ok"]:
                    break
                recommended = b
        finally:
            try:
                ser.baudrate = old_baud
                time.sleep(0.2)
                ser.reset_input_buffer()
                link.cmd("ADALIGHT 0", quiet=True)      # immediately back to the effects
                link.cmd("ADALIGHT 1", quiet=True)
            except Exception:
                pass
        return results, recommended

    def _ada_result_line(self, r):
        if r["ok"]:
            st = _("OK")
        elif r["write_error"]:
            st = _("CHYBA zápisu")
        else:
            st = _("CHYBA (ztraceno %d, poškozeno %d)") % (max(0, r["sent"] - r["got"]), r["bad"])
        return "%8d Bd  %5.0f %s  %6.0f kB/s  %s" % (r["baud"], r["fps"], _("snímků/s"), r["kBps"], st)

    def _ada_summary(self, results, rec):
        n = self.model.get("leds") or 30
        best = max((r["fps"] for r in results if r["ok"]), default=0)
        if rec is None:
            head = _("Žádná testovaná rychlost neprošla bez chyb – zkuste jiný kabel / USB port.")
        else:
            head = _("DOPORUČENÍ: maximální rychlost %d Bd (nejvyšší bez chyby).") % rec
        out = [head]
        if best:
            out.append(_("Zvládnuto až %.0f snímků/s při %d LED – víc než ~60 fps nepotřebujete (jak ukáže OpenRGB).")
                       % (best, n))
        out.append(_("Poznámka: USB CDC (Blue Pill) rychlost portu ignoruje. Test posílá snímky tempem, jaké by unesla "
                     "sériová linka dané rychlosti; v programu (OpenRGB…) lze zadat libovolnou rychlost."))
        return "\n".join(out)

    def _ada_out_add(self, text):
        self.ada_speed_out.configure(state="normal")
        self.ada_speed_out.insert("end", text + "\n")
        self.ada_speed_out.see("end")
        self.ada_speed_out.configure(state="disabled")

    def ada_speed_start(self):
        if not self.link.connected:
            self.error(_("Nejdřív se připojte k MCU."))
            return
        if self._ada_running or self._ada_speed:
            return
        self.ada_speed_out.configure(state="normal")
        self.ada_speed_out.delete("1.0", "end")
        self.ada_speed_out.configure(state="disabled")
        self._ada_out_add(_("Test rychlosti: každá rychlost minimálně 5 s, od %d do %d Bd.") % (ADA_BAUDS[0], ADA_BAUDS[-1]))
        self._ada_running = True        # pauses the periodic refresh
        self._ada_speed = True
        self._ada_cancel = False
        q = self._ada_q = queue.Queue()

        def work():
            try:
                res, rec = self.ada_speed_run(
                    5.0, ADA_BAUDS, progress=lambda b, t, s: q.put(("p", (b, t, s))),
                    on_result=lambda r: q.put(("r", r)), cancel=lambda: self._ada_cancel)
                q.put(("done", (res, rec)))
            except Exception as e:                      # noqa: BLE001 - reported in the GUI
                q.put(("err", str(e)))

        threading.Thread(target=work, daemon=True).start()
        self.after(100, self._ada_speed_poll)

    def _ada_speed_poll(self):
        finished = False
        try:
            while True:
                kind, val = self._ada_q.get_nowait()
                if kind == "p":
                    self.ada_speed_var.set(_("Testuji %d Bd … %.0f / %.0f s") % (val[0], val[1], val[2]))
                elif kind == "r":
                    self._ada_out_add(self._ada_result_line(val))
                elif kind == "done":
                    self._ada_out_add("")
                    self._ada_out_add(self._ada_summary(*val) if not self._ada_cancel else _("Test přerušen."))
                    self.ada_speed_var.set("")
                    finished = True
                elif kind == "err":
                    self._ada_out_add(_("Test selhal: ") + val)
                    self.ada_speed_var.set("")
                    finished = True
        except queue.Empty:
            pass
        if finished:
            self._ada_speed = False
            self._ada_running = False
            if not self.link.connected:
                self.on_link_error(_("Spojení ztraceno."))
        else:
            self.after(100, self._ada_speed_poll)

    def ada_test_stop(self):
        if self._ada_speed:
            self._ada_cancel = True
            return
        if self._ada_running:
            self._ada_running = False
            if self.link.connected:
                time.sleep(0.1)
                self.link.ser.reset_input_buffer()
                self.send("ADALIGHT 0")      # okamzity navrat k efektum
                self.send("ADALIGHT 1")
                self.info(_("Test Adalight dokončen."))

    # ---------------------------------------------------------------- zalozka KONZOLE
    def _build_console_tab(self):
        t = self.tab_console = ttk.Frame(self.nb)
        self.console = tk.Text(t, font=("Consolas", 10), state="disabled", wrap="none", background="#101418",
                               foreground="#d8e0e8")
        sb = ttk.Scrollbar(t, command=self.console.yview)
        self.console.configure(yscrollcommand=sb.set)
        row = ttk.Frame(t)
        row.pack(side="bottom", fill="x", padx=6, pady=6)
        self.cmd_var = tk.StringVar()
        e = ttk.Entry(row, textvariable=self.cmd_var)
        e.pack(side="left", fill="x", expand=True)
        e.bind("<Return>", lambda ev: self.console_send())
        ttk.Button(row, text=_("Poslat"), command=self.console_send).pack(side="left", padx=4)
        ttk.Button(row, text="HELP", command=lambda: self.console_send("HELP")).pack(side="left")
        ttk.Button(row, text="HELP AI", command=lambda: self.console_send("HELP AI")).pack(side="left", padx=4)
        ttk.Button(row, text="GET", command=lambda: self.console_send("GET")).pack(side="left")
        sb.pack(side="right", fill="y")
        self.console.pack(side="left", fill="both", expand=True)

    def console_send(self, text=None):
        text = (text or self.cmd_var.get()).strip()
        if not text:
            return
        self.cmd_var.set("")
        self.send(text, total_timeout=10)


# --------------------------------------------------------------------------------------
# Samotest a export navodu
# --------------------------------------------------------------------------------------
def run_selftest(port):
    import tempfile
    app = App(headless=True)
    ok_all = True

    def check(name, cond, extra=""):
        nonlocal ok_all
        ok_all &= bool(cond)
        print(("PASS  " if cond else "FAIL  ") + name + ((" - " + str(extra)) if extra else ""))

    app.refresh_ports()
    check("port nalezen", port or app.selected_port(), port or app.selected_port())
    check("pripojeni", app.connect(port or app.selected_port()))
    app.update()
    m0 = json.loads(json.dumps(app.model))
    check("GET parsovani", m0.get("leds") and len(m0["fx"]) >= 8 and all(m0["pal"]), "%s LED, %d efektu" % (m0.get("leds"), len(m0["fx"])))

    # ovladani
    app.bright_s.set(77)
    app.apply_bright()
    app.refresh()
    check("jas", app.model["bright"] == 77, app.model["bright"])
    app.fx_list.selection_clear(0, "end")
    app.fx_list.selection_set(1)
    app.on_fx_select()
    app.refresh()
    check("zmena efektu", app.model["mode"] == 1, app.model["mode"])
    app.speed_s.set(55)
    app.apply_param()
    app.refresh()
    check("rychlost efektu", app.model["fx"][1]["speed"] == 55, app.model["fx"][1]["speed"])
    app.set_palette(0, "FF8000")
    check("paleta", app.model["pal"][0] == "FF8000")

    # barva efektu (HUE/SAT z vyberu barvy) + parametr FADE
    app.fx_list.selection_clear(0, "end")
    app.fx_list.selection_set(4)
    app.on_fx_select()
    app.set_fx_color(170, 200)
    app.refresh()
    check("barva efektu HUE/SAT", app.model["fx"][4]["hue"] == 170 and app.model["fx"][4]["sat"] == 200, app.model["fx"][4])
    app.fade_s.set(200)
    app.apply_param()
    app.refresh()
    check("FADE efektu", app.model["fx"][4]["fade"] == 200, app.model["fx"][4])
    check("FADE: tahlo aktivni jen u efektu s doznivanim",
          str(app.fade_s.cget("state")) != "disabled" and (app.fx_list.selection_set(1) or app.on_fx_select() or True)
          and str(app.fade_s.cget("state")) == "disabled")
    ok, lines = app.send("FADE 0 4", quiet=True)
    check("FADE 0 je odmitnuto", not ok)
    app.send("HUE 160 4")
    app.send("SAT 255 4")
    app.send("FADE 128 4")
    app.send("LAMP FADE 25")
    app.refresh()
    check("doba fade lampy", app.model.get("lamp_fade") == 25 and int(app.lamp_fade_s.get()) == 25, app.model.get("lamp_fade"))
    ok, lines = app.send("LAMP FADE 101", quiet=True)
    check("LAMP FADE 101 je odmitnuto", not ok)
    app.lamp_fade_s.set(0)
    app.apply_lamp_fade()
    app.refresh()
    check("doba fade lampy z GUI (0 = hned)", app.model.get("lamp_fade") == 0, app.model.get("lamp_fade"))
    app.send("LAMP 2")
    time.sleep(0.3)
    app.send("LAMP 0")
    cmds = lamp_commands({"count": 3, "fade": 12, "steps": {"1": {"type": "COLOR", "rgb": "FF8C2D", "pct": 5}, "2": {"type": "FX", "fx": 4, "pct": 50}}})
    check("lamp_commands", cmds == ["LAMP COUNT 3", "LAMP FADE 12", "LAMP STEP 1 COLOR FF8C2D 5", "LAMP STEP 2 FX 4 50"], cmds)
    app.send("LAMP FADE 10")
    app.fx_list.selection_clear(0, "end")
    app.fx_list.selection_set(1)
    app.on_fx_select()

    # nahled
    ok, lines = app.send("PIXELS", quiet=True)
    check("nahled PIXELS", ok and lines[0].startswith("PIXELS") and len(lines[0].split()) - 1 == app.model["leds"])

    # skript: ukazky + chyba + AI odpoved
    for p in sorted(EXAMPLES_DIR.glob("*.txt")):
        app.script_set(p.read_text(encoding="utf-8"))
        check("nahrani prikladu " + p.stem, app.upload_script(), app.status_var_bottom.get())
    app.script_set("; test chyby\nx = 1\ny = foo + 2\nFILL 0,0,0\n")
    check("chyba skriptu odmitnuta", not app.upload_script())
    check("chyba hlasi radek", "line 3" in app.last_error, app.last_error)
    check("radek zvyraznen", app.editor.tag_ranges("errline") != ())
    reply = "Tady je efekt:\n```\nPROG BEGIN\n; ai\nFOR i = 0 TO N - 1\n  PIXH i, 85, 255, 60\nEND\nPROG END\n```\nVysvetleni..."
    app.ai_reply.insert("1.0", reply)
    check("odpoved AI -> MCU", app.ai_to_editor(True))
    check("editor po vlozeni AI", app.script_text().startswith("; ai"), app.script_text()[:20])

    # AI prompt
    app.ai_task.delete("1.0", "end")
    app.ai_task.insert("1.0", "Udelej pomale modre vlny")
    prompt = app.build_prompt()
    check("AI prompt obsahuje navody", "LED EFFECT SCRIPT GUIDE" in prompt and "ADVANCED GUIDE" in prompt
          and "EXAMPLE: comet" in prompt and "USER REQUEST" in prompt and "pomale modre vlny" in prompt, "%d znaku" % len(prompt))

    # soubory
    tmp = Path(tempfile.gettempdir()) / "ws2812_selftest.json"
    app.refresh()
    app.project_save(str(tmp))
    app.send("BRIGHT 33", quiet=True)
    check("projekt nacten", app.project_load(str(tmp), upload=False))
    check("projekt obnovil jas", app.model["bright"] == 77, app.model["bright"])
    d = json.loads(tmp.read_text(encoding="utf-8"))
    check("projekt obsahuje skript", d["format"] == "ws2812-project" and "PROG" not in d["script"][:5] and d["script"].strip())

    # Adalight
    app.send("ADALIGHT 1")
    app._ada_running = True
    n = app.model["leds"]
    app.link.write_raw(app.ada_frame([(255, 0, 0)] * n))
    time.sleep(0.2)
    ok, lines = app.send("PIXELS", quiet=True)
    check("Adalight snimek prijat", ok and lines[0].split()[1] == "FF0000", lines[0][:30])
    app._ada_running = False
    results, rec = app.ada_speed_run(1.0, (115200, 1000000))
    check("test rychlosti Adalight (1 s na rychlost)", rec == 1000000 and all(r["ok"] for r in results),
          [(r["baud"], r["sent"], r["got"], r["bad"], r["pixels_ok"]) for r in results])
    check("test rychlosti ma propustnost", all(r["fps"] > 20 for r in results), [round(r["fps"]) for r in results])
    app.send("ADALIGHT 0")
    app.send("ADALIGHT 1")

    # lampicka
    app.send("LAMP 2")
    app.refresh()
    check("lampa 20 %", app.model.get("lamp") == 2, app.model.get("lamp"))
    app.send("LAMP 0")
    app.refresh()
    check("lampa vypnuta", app.model.get("lamp") == 0 and app.model.get("power") == 0, "%s/%s" % (app.model.get("lamp"), app.model.get("power")))
    app.send("LAMP COUNT 5")
    app.send("LAMP STEP 5 COLOR FF8C2D 100")
    app.send("LAMP STEP 2 COLOR 112233 33")
    app.send("LAMP STEP 4 FX 7 100")
    app.refresh()
    st = app.model.get("lamp_steps") or {}
    check("lampa pocet kroku + radky GUI", app.model.get("lamp_count") == 5 and len(app.lamp_rows) == 5,
          "%s / %d" % (app.model.get("lamp_count"), len(app.lamp_rows)))
    check("lampa krok 2 barva a jas", st[2]["rgb"] == "112233" and st[2]["pct"] == 33, st.get(2))
    check("lampa krok 4 efekt", st[4]["type"] == "FX" and st[4]["fx"] == 7, st.get(4))
    check("radky GUI odpovidaji typum", app.lamp_rows[3]["type"].get() == _("Efekt") and app.lamp_rows[1]["type"].get() == _("Barva")
          and app.lamp_rows[3]["fx"].get().endswith("Palette"))
    app.lamp_rows[0]["pct"].set(12)
    app.push_lamp_step(0)
    app.refresh()
    check("lampa jas kroku 1 z GUI", app.model["lamp_steps"][1]["pct"] == 12, app.model["lamp_steps"][1])
    app.set_lamp_temp(2, 2700)
    app.refresh()
    check("lampa teplota 2700 K (krok 3)", app.model["lamp_steps"][3]["rgb"] == "FFA656", app.model["lamp_steps"][3])
    check("odhad teploty z barvy", estimate_kelvin("FFA656") == 2700 and estimate_kelvin("112233") is None)
    app.set_lamp_temp(None, 4000)
    app.refresh()
    ok_all_steps = all(app.model["lamp_steps"][k]["rgb"] == "FFCEA6" for k in (1, 2, 3, 5)) and app.model["lamp_steps"][4]["type"] == "FX"
    check("lampa teplota vsech barevnych kroku (efekt zustal)", ok_all_steps)
    # delayed Tk callbacks of programmatic slider changes must not rewrite the lamp in the MCU
    app.send("LAMP STEP 5 COLOR 3366FF 40")
    app.refresh()
    before_steps = {k: dict(v) for k, v in app.model["lamp_steps"].items()}
    app.nb.select(app.tab_lamp)
    for _k in range(12):
        app.update()
        time.sleep(0.05)
    app._lamp_refresh_model()
    check("GUI neprepisuje lampu (zpozdene callbacky)", app.model["lamp_steps"] == before_steps)
    app.send("LAMP 4")
    app.refresh()
    check("lampa zobrazuje krok 4 (efekt)", app.model.get("lamp") == 4, app.model.get("lamp"))
    app.send("LAMP 0")
    app.send("LAMP COUNT 3")
    for k, pct in ((1, 5), (2, 20), (3, 70), (4, 100), (5, 100)):
        app.send("LAMP STEP %d COLOR FF8C2D %d" % (k, pct))
    app.refresh()
    check("lampa vychozi nastaveni obnoveno", app.model.get("lamp_count") == 3 and len(app.lamp_rows) == 3)
    app.send("POWER 1")

    # obnova puvodniho stavu
    app.apply_settings({"leds": m0["leds"], "bright": m0["bright"], "curlimit": m0["curlimit"],
                        "fx": {str(i): v for i, v in m0["fx"].items()}, "pal": m0["pal"], "mode": m0["mode"],
                        "lamp": {"count": m0.get("lamp_count"), "fade": m0.get("lamp_fade"), "steps": m0.get("lamp_steps")}})
    app.send("PROG DEMO FIREWORKS")
    app.send("MODE %d" % m0["mode"])
    app.send("SAVE")
    app.refresh()
    check("obnoven puvodni stav", app.model["bright"] == m0["bright"] and app.model["mode"] == m0["mode"])
    # dark mode keeps the editor text and the connection
    before = app.script_text()
    old_theme = THEME
    app.change_theme("dark" if old_theme == "light" else "light")
    check("theme switched", THEME != old_theme and (str(app.editor.cget("background")) == PALETTES["dark"]["field"]) == (THEME == "dark"),
          (THEME, app.editor.cget("background")))
    check("script kept after theme change", app.script_text().strip() == before.strip())
    check("connection kept after theme change", app.link.connected)
    app.change_theme(old_theme)
    cfg = load_config()
    cfg["theme"] = old_theme
    save_config(cfg)
    # language switching keeps the editor text and the connection
    before = app.script_text()
    old_lang = LANG
    app.change_language("cs")
    check("language cs", app.nb.tab(app.tab_control, "text") == "Ovládání", app.nb.tab(app.tab_control, "text"))
    app.change_language("en")
    check("language en", app.nb.tab(app.tab_control, "text") == "Control", app.nb.tab(app.tab_control, "text"))
    check("script kept after language change", app.script_text().strip() == before.strip())
    check("connection kept after language change", app.link.connected)
    app.refresh()
    check("about tab shows the firmware version", APP_VERSION in app.fw_var.get(), app.fw_var.get())
    check("about tab exists", app.nb.tab(app.tab_about, "text") == "About", app.nb.tab(app.tab_about, "text"))
    app.change_language(old_lang)
    app.on_close()
    print("SELFTEST " + ("OK" if ok_all else "SELHAL"))
    return 0 if ok_all else 1


def export_ai_guide(path):
    """Complete AI guide without a connection (docs/help_ai.txt + advanced guide + examples)."""
    parts = [AI_INTRO, "======== CONTROLLER LANGUAGE GUIDE (basic) ========\n" + BASIC_FALLBACK.read_text(encoding="utf-8").strip(),
             ADV_GUIDE.read_text(encoding="utf-8").strip()]
    for p in sorted(EXAMPLES_DIR.glob("*.txt")):
        parts.append("--- EXAMPLE: %s ---\nPROG BEGIN\n%s\nPROG END" % (p.stem, p.read_text(encoding="utf-8").rstrip()))
    parts.append("======== USER REQUEST ========\n(describe the effect you want here)")
    Path(path).write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    print("Saved:", path)


if __name__ == "__main__":
    if "--version" in sys.argv:
        print("%s GUI v%s" % (APP_NAME, APP_VERSION))
        sys.exit(0)
    if "--lang" in sys.argv:
        set_language(sys.argv[sys.argv.index("--lang") + 1])
    if "--theme" in sys.argv:
        set_theme(sys.argv[sys.argv.index("--theme") + 1])
    try:                                    # sharp text on high-DPI displays (Windows)
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    if "--export-ai-guide" in sys.argv:
        export_ai_guide(sys.argv[sys.argv.index("--export-ai-guide") + 1])
        sys.exit(0)
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        sys.exit(run_selftest(sys.argv[i + 1] if len(sys.argv) > i + 1 else None))
    App().mainloop()
