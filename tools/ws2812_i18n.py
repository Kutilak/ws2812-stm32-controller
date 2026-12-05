# WS2812 STM32 Controller - GUI translations
# Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
# SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
"""English translations of the GUI texts.

The GUI source uses Czech texts as keys: _("Czech text"). When the language is English the
text is looked up here (a missing key falls back to the Czech original). Add a new language by
creating another dictionary and registering it in LANGUAGES.
"""

EN = {
    # --- effect descriptions (Czech key -> English) ---
    "Jedna barva na celém pásku. HUE/SAT = barva.": "One colour on the whole strip. HUE/SAT = colour.",
    "Duha přes celý pásek, která se posouvá. SPEED = rychlost, SAT = sytost.":
        "A rainbow across the strip that scrolls. SPEED = rate, SAT = saturation.",
    "Celý pásek plynule mění barvu přes celé barevné kolo. SPEED = rychlost.":
        "The whole strip smoothly changes colour around the colour wheel. SPEED = rate.",
    "Běžící body (každá 3. LED). HUE/SAT = barva, SPEED = rychlost.":
        "Running dots (every 3rd LED). HUE/SAT = colour, SPEED = rate.",
    "Jednobarevný podklad (výchozí modrá) s krátkými ostrými třpytkami. SPEED = četnost, FADE = délka doznívání.":
        "Solid background (default blue) with short sharp sparkles. SPEED = sparkle rate, FADE = afterglow length.",
    "Tlumený podklad s jemným pomalým jiskřením. HUE/SAT = barva, SPEED = rychlost, FADE = délka doznívání.":
        "Dim background with gentle slow twinkling. HUE/SAT = colour, SPEED = rate, FADE = afterglow length.",
    "Plamen od začátku pásku. SPEED = rychlost.": "Flames from the start of the strip. SPEED = rate.",
    "Plynulý přechod 8 barev z palety (dole). SPEED = rychlost.":
        "Smooth blend of the 8 palette colours (below). SPEED = rate.",
    "Uživatelský skript (záložka Skript). Výchozí je ohňostroj. SPEED/HUE/SAT/GLOW čte skript.":
        "User script (Script tab). The default is fireworks. The script reads SPEED/HUE/SAT/GLOW.",

    # --- general ---
    "Není připojeno": "Not connected",
    "Žádná odpověď na: ": "No reply to: ",
    "(%d řádků skriptu)": "(%d script lines)",
    "Ovládání": "Control",
    "Skript": "Script",
    "AI pomocník": "AI helper",
    "Soubory a paměť": "Files & memory",
    "Konzole": "Console",
    "Chyba": "Error",
    "Chyba spojení: ": "Connection error: ",
    "(Základní návod není k dispozici: připojte MCU a použijte příkaz HELP AI.)":
        "(The basic guide is not available: connect the MCU and use the HELP AI command.)",
    "Vlny (vestavěné)": "Waves (built-in)",
    "Ohňostroj (vestavěný)": "Fireworks (built-in)",
    "Obnovit": "Refresh",
    "Připojit": "Connect",
    "Nepřipojeno": "Disconnected",
    "Živý náhled": "Live preview",
    "Nevybrán žádný port.": "No port selected.",
    "Nelze otevřít %s:\n%s\n\nPokud port používá jiný program (např. OpenRGB), zavřete ho.":
        "Cannot open %s:\n%s\n\nIf the port is used by another program (e.g. OpenRGB), close it.",
    "Zařízení na %s neodpovídá jako WS2812 kontroler.": "The device on %s does not answer like a WS2812 controller.",
    "Připojeno: %s": "Connected: %s",
    "Odpojit": "Disconnect",
    "Odběr ≈ %s mA%s": "Current ≈ %s mA%s",
    "   |   Spánek za %s": "   |   Sleep in %s",
    "   |   NOUZOVÝ REŽIM": "   |   SAFE MODE",
    "   |   Adalight aktivní": "   |   Adalight active",
    "Příjem Adalight: %s, aktivní: %s, přijato rámců: %s": "Adalight reception: %s, active: %s, frames received: %s",

    # --- control tab ---
    "Efekt": "Effect",
    "Parametry vybraného efektu": "Parameters of the selected effect",
    "SPEED (rychlost)": "SPEED (rate)",
    "HUE (odstín)": "HUE (hue)",
    "SAT (sytost)": "SAT (saturation)",
    "  barva  ": "  colour  ",
    "Společné": "Common",
    "Jas": "Brightness",
    "Počet LED (1–%d):": "LED count (1–%d):",
    "Proudový limit [mA] (0 = vypnuto):": "Current limit [mA] (0 = off):",
    "Nastavit": "Set",
    "Zapnuto": "On",
    "Nouzový režim": "Safe mode",
    "Spánek za [min]:": "Sleep in [min]:",
    "Spustit": "Start",
    "Zrušit": "Cancel",
    "Paleta (efekt Palette) – klikni na barvu": "Palette (Palette effect) – click a colour",
    "Uložit do paměti MCU": "Save to MCU memory",
    "Načíst z MCU": "Load from MCU",
    "Tovární nastavení": "Factory defaults",
    "Restart MCU": "Restart MCU",
    "Proudový limit nastaven na %s.": "Current limit set to %s.",
    "Barva %d v paletě": "Palette colour %d",
    "Nastavení uloženo do paměti MCU.": "Settings saved to the MCU memory.",
    "Uložení se nezdařilo.": "Saving failed.",
    "Nastavení načteno z paměti MCU.": "Settings loaded from the MCU memory.",
    "Obnovit tovární nastavení? (Uloží se až po SAVE / za 10 s.)":
        "Restore factory defaults? (They are stored after SAVE / in 10 s.)",
    "MCU se restartuje – za chvíli klikněte na Připojit.": "The MCU is restarting – click Connect in a moment.",

    # --- script tab ---
    "Nový": "New",
    "Otevřít…": "Open…",
    "Uložit…": "Save…",
    "Příklady": "Examples",
    "Nahrát do MCU a spustit (F5)": "Upload to MCU and run (F5)",
    "Stav (PROG STATUS)": "Status (PROG STATUS)",
    "Smazat skript v MCU": "Erase script in MCU",
    "; Nový skript – viz záložka AI pomocník nebo menu Příklady\nFOR i = 0 TO N - 1\n  PIXH i, HUE, SAT, 120\nEND\n":
        "; New script - see the AI helper tab or the Examples menu\nFOR i = 0 TO N - 1\n  PIXH i, HUE, SAT, 120\nEND\n",
    " (příklad)": " (example)",
    "(žádné příklady)": "(no examples)",
    "; Nový skript\n": "; New script\n",
    "Otevřít skript": "Open script",
    "Vše": "All",
    "Načteno: ": "Loaded: ",
    "Uložit skript": "Save script",
    "Uloženo: ": "Saved: ",
    "Řádek %s, sloupec %d   |   %d řádků skriptu": "Line %s, column %d   |   %d script lines",
    "Nejdřív se připojte k MCU.": "Connect to the MCU first.",
    "Skript je prázdný.": "The script is empty.",
    "Skript nahrán a spuštěn: ": "Script uploaded and running: ",
    "Skript nebyl přijat (původní skript v MCU zůstal).": "The script was rejected (the previous script in the MCU is kept).",
    "Smazat skript": "Erase script",
    "Smazat uložený skript v MCU (vrátí se ohňostroj)?": "Erase the stored script in the MCU (the fireworks return)?",
    "Skript smazán, v MCU je opět výchozí ohňostroj.": "Script erased, the MCU runs the default fireworks again.",

    # --- AI tab ---
    "1) Sestavení promptu pro AI chat (ChatGPT, Claude, Gemini…)": "1) Build a prompt for an AI chat (ChatGPT, Claude, Gemini…)",
    "Základní návod z MCU (HELP AI)": "Basic guide from the MCU (HELP AI)",
    "Pokročilý návod a doporučené postupy": "Advanced guide and best practices",
    "Ověřené ukázkové skripty": "Tested example scripts",
    "Údaje o pásku (počet LED…)": "Strip details (LED count…)",
    "Skript z editoru (pro úpravu)": "Script from the editor (to modify)",
    "Poslední chybu z MCU": "Last error from the MCU",
    "Co má efekt dělat (česky nebo anglicky):": "What should the effect do (in any language):",
    "Vytvoř efekt: ": "Create an effect: ",
    "Sestavit prompt a zkopírovat do schránky": "Build the prompt and copy it to the clipboard",
    "Uložit prompt do souboru…": "Save the prompt to a file…",
    "2) Odpověď AI – vložte sem celý text (blok ``` se rozpozná automaticky)":
        "2) AI reply – paste the whole text here (a ``` block is detected automatically)",
    "Vložit schránku": "Paste clipboard",
    "Do editoru skriptu": "To the script editor",
    "Nahrát přímo do MCU": "Upload straight to the MCU",
    "Zkopírováno: %d znaků (≈ %d tokenů). Vložte do AI chatu.": "Copied: %d characters (≈ %d tokens). Paste it into the AI chat.",
    "Uložit prompt": "Save prompt",
    "Prompt uložen: ": "Prompt saved: ",
    "Schránka je prázdná.": "The clipboard is empty.",
    "Vložte nejdřív odpověď AI.": "Paste the AI reply first.",
    "Skript vložen do editoru. Nahrajte ho tlačítkem / F5.": "Script placed in the editor. Upload it with the button / F5.",

    # --- files tab ---
    "Paměť MCU": "MCU memory",
    "Načíst nastavení z MCU": "Read settings from the MCU",
    "Uložit do paměti MCU (SAVE)": "Save to MCU memory (SAVE)",
    "Soubory": "Files",
    "Uložit projekt do souboru…": "Save project to a file…",
    "Načíst projekt ze souboru a poslat do MCU…": "Load a project from a file and send it to the MCU…",
    "Exportovat jako příkazy (.txt)…": "Export as commands (.txt)…",
    "Složka s historií skriptů": "Script history folder",
    "Projekt (.json) obsahuje nastavení všech efektů, paletu, jas, počet LED, proudový limit a SKRIPT z editoru.\nMCU si pamatuje jen přeložený skript (bez zdrojového textu), proto GUI ukládá každý nahraný skript do složky historie a zdroj patří do projektu.":
        "A project (.json) contains the settings of all effects, the palette, brightness, LED count, current limit and the SCRIPT from the editor.\nThe MCU only remembers the compiled script (without the source text), so the GUI saves every uploaded script to the history folder and the source belongs in the project.",
    "Jas: %s   LED: %s   Proudový limit: %s mA   Aktivní efekt: %s": "Brightness: %s   LEDs: %s   Current limit: %s mA   Active effect: %s",
    "Nastavení přečteno z MCU.": "Settings read from the MCU.",
    "Uložit projekt": "Save project",
    "Projekt uložen: ": "Project saved: ",
    "příkaz selhal: ": "command failed: ",
    "Načíst projekt": "Load project",
    "Soubor není projekt WS2812.": "The file is not a WS2812 project.",
    "Projekt nelze načíst: %s": "The project cannot be loaded: %s",
    "Projekt obsahuje skript. Nahrát ho také do MCU?": "The project contains a script. Upload it to the MCU too?",
    "Projekt načten a poslán do MCU (%d chyb).": "Project loaded and sent to the MCU (%d errors).",
    "Export příkazů": "Export commands",
    "; Příkazy pro terminál MCU (vložit po jednom řádku)": "; Commands for the MCU terminal (paste one line at a time)",
    "Příkazy uloženy: ": "Commands saved: ",

    # --- Adalight tab ---
    "USB režim Adalight\n\nMCU rozumí protokolu Adalight (rámec: 'Ada', počet LED-1 jako dva bajty, kontrolní bajt, RGB data). Jakmile dorazí rámec, má obraz z PC přednost před efekty; 30 s bez rámců = zpět k efektu. Jas se bere z PC programu (MCU nepřidává svůj jas), proudový limit platí vždy.\n\nZapojení do OpenRGB (nebo Hyperion, Prismatik…):\n  1. V tomto GUI klikněte na „Odpojit“ (port může používat jen jeden program).\n  2. V OpenRGB otevřete nastavení sériových zařízení (Adalight / Serial devices) a přidejte zařízení:\n     port = COM port MCU, rychlost = 115200 (u USB CDC nezáleží), počet LED = počet LED v MCU.\n  3. Spusťte hledání zařízení – pásek se objeví jako nové zařízení a lze mu nastavit barvu/efekt.\n  4. Po zavření OpenRGB se po 30 s vrátí na vlastní efekt (nebo v GUI: Adalight vypnout/zapnout).\n\nTest z tohoto GUI pošle 6 s duhovou animaci přes Adalight (ověří, že příjem funguje).":
        "USB mode Adalight\n\nThe MCU understands the Adalight protocol (frame: 'Ada', LED count-1 as two bytes, check byte, RGB data). As soon as a frame arrives the picture from the PC takes priority over the effects; 30 s without frames = back to the effect. Brightness comes from the PC program (the MCU adds none of its own), the current limit always applies.\n\nConnecting OpenRGB (or Hyperion, Prismatik…):\n  1. Click \"Disconnect\" in this GUI (only one program can use the port).\n  2. In OpenRGB open the serial device settings (Adalight / Serial devices) and add a device:\n     port = the MCU's COM port, baud rate = 115200 (irrelevant for USB CDC), LED count = the LED count in the MCU.\n  3. Start the device scan - the strip appears as a new device and its colour/effect can be set.\n  4. After OpenRGB is closed the strip returns to its own effect after 30 s (or in the GUI: switch Adalight off/on).\n\nThe test in this GUI sends a 6 s rainbow animation over Adalight (checks that reception works).",
    "Příjem Adalight zapnut": "Adalight reception enabled",
    "Test: duha přes Adalight": "Test: rainbow over Adalight",
    "Zastavit test": "Stop test",
    "Test Adalight dokončen.": "Adalight test finished.",
    "Poslat": "Send",

    # --- language, About tab ---
    "Jazyk:": "Language:",
    "O programu": "About",
    "Verze GUI: %s": "GUI version: %s",
    "Verze firmwaru: %s": "Firmware version: %s",
    "Verze firmwaru: nepřipojeno": "Firmware version: not connected",
    "Autor: %s": "Author: %s",
    "Stránka projektu:": "Project page:",
    "Licence": "License",
    ("Volná licence (MIT) s podmínkou uvedení původu.\n"
     "Software můžete zdarma používat, kopírovat, upravovat a šířit, i komerčně. V každém forku, "
     "úpravě nebo odvozeném díle (zdrojový kód i binární podoba) musí být uveden původní software "
     "„%s“, jeho autor %s a odkaz na projekt %s – v dokumentaci (README) i v informacích o programu "
     "(záložka „O programu“, příkaz VERSION).\n"
     "Software je poskytován „tak jak je“, bez jakékoli záruky."):
        ("Free license (MIT) with an attribution requirement.\n"
         "You may use, copy, modify and distribute the software free of charge, also commercially. Every fork, "
         "modification or derivative work (source code and binary form) must credit the original software "
         "\"%s\", its author %s and the project link %s - in the documentation (README) and in the program "
         "information (the \"About\" tab, the VERSION command).\n"
         "The software is provided \"as is\", without any warranty."),
    "Celé znění licence": "Full license text",
    "Zkopírovat text s uvedením původu": "Copy attribution text",
    "Otevřít stránku projektu": "Open project page",
    "Použité komponenty: Python + tkinter, pyserial (GUI); PlatformIO, STM32duino / Arduino core pro STM32 (firmware).":
        "Components used: Python + tkinter, pyserial (GUI); PlatformIO, STM32duino / Arduino core for STM32 (firmware).",
    "Zkopírováno: ": "Copied: ",
    "Lampa:": "Lamp:",
    "Lampička (tlačítko PB11)": "Lamp (button PB11)",
    "Stav:": "State:",
    "Barva…": "Colour…",
    "Krok %d": "Step %d",
    "Lampička": "Lamp",
    "Barva": "Colour",
    "Počet kroků:": "Number of steps:",
    "Teplota všech barevných kroků:": "Temperature of all colour steps:",
    ("Krátký stisk tlačítka PB11: zhasnuto → krok 1 → … → poslední krok → zhasnuto. Podržení: zhasnout; ze zhasnutého stavu "
     "poslední krok. Krok je buď barva (teplota bílé) s jasem, nebo efekt s jeho nastavením (u efektu je jas poměr k celkovému "
     "jasu). Změna mezi dvěma různými efekty: zhasnutí a rozsvícení (každé s nastavenou dobou fade)."):
        ("Short press of the PB11 button: off → step 1 → … → last step → off. Hold: off; from off the last step. A step is "
         "either a colour (white temperature) with a brightness, or an effect with its own settings (for an effect the "
         "brightness is relative to the global brightness). Changing between two different effects fades out and in (each with the set fade time)."),
    "FADE (doznívání)": "FADE (afterglow)",
    "Vybrat barvu…": "Pick colour…",
    "Barva efektu (HUE/SAT)": "Effect colour (HUE/SAT)",
    "Doba fade [× 0,1 s]": "Fade time [x 0.1 s]",
    "Test rychlosti (doporučí baudrate)": "Speed test (recommends a baud rate)",
    "OK": "OK",
    "CHYBA zápisu": "write ERROR",
    "CHYBA (ztraceno %d, poškozeno %d)": "ERROR (lost %d, damaged %d)",
    "snímků/s": "frames/s",
    "Žádná testovaná rychlost neprošla bez chyb – zkuste jiný kabel / USB port.":
        "No tested speed passed without errors - try another cable / USB port.",
    "DOPORUČENÍ: maximální rychlost %d Bd (nejvyšší bez chyby).": "RECOMMENDATION: maximum speed %d Bd (the highest without errors).",
    "Zvládnuto až %.0f snímků/s při %d LED – víc než ~60 fps nepotřebujete (jak ukáže OpenRGB).":
        "Handled up to %.0f frames/s with %d LEDs - you hardly need more than ~60 fps.",
    "Poznámka: USB CDC (Blue Pill) rychlost portu ignoruje. Test posílá snímky tempem, jaké by unesla sériová linka dané rychlosti; v programu (OpenRGB…) lze zadat libovolnou rychlost.":
        "Note: USB CDC (Blue Pill) ignores the port speed. The test sends frames at the pace a serial line of that speed would carry; any speed can be set in the program (OpenRGB...).",
    "Test rychlosti: každá rychlost minimálně 5 s, od %d do %d Bd.": "Speed test: every speed for at least 5 s, from %d to %d Bd.",
    "Testuji %d Bd … %.0f / %.0f s": "Testing %d Bd ... %.0f / %.0f s",
    "Test přerušen.": "Test cancelled.",
    "Test selhal: ": "Test failed: ",
    "Spojení ztraceno.": "Connection lost.",
    "Tmavý režim": "Dark mode",
    "Teplota všech kroků:": "Temperature of all steps:",
    "Teplota [K]": "Temperature [K]",
    "Jas [%]": "Brightness [%]",
    "Vyp": "Off",
    "(teplá bílá, plynulý přechod 1 s; hardwarové tlačítko PB11)": "(warm white, 1 s fades; hardware button on PB11)",
}

LANGUAGES = {
    "cs": ("Čeština", {}),
    "en": ("English", EN),
}
