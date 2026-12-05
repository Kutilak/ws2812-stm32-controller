# WS2812 STM32 Controller v1.1.0

*Česky · [English](README.md)*

Kontroler adresovatelných LED WS2812 na STM32F103 (Blue Pill). Autor: **Tomáš Stránský** – https://github.com/Kutilak/ws2812-stm32-controller · licence: viz [Licence a uvedení původu](#licence-a-uvedení-původu).

Efekty jsou zabudované ve firmwaru, ovládají se čtyřmi tlačítky a jejich parametry
(rychlost, barva, jas, počet LED, uživatelská paleta) se upravují přes USB (virtuální COM port).
Nastavení jde uložit do flash a po zapnutí se obnoví.

## Stažení

Poslední **přenosné GUI pro Windows** (`WS2812-Controller-GUI-…-windows.zip`, bez instalace) a **firmware**
(`.bin` / `.elf`) najdeš na stránce [Releases](https://github.com/Kutilak/ws2812-stm32-controller/releases/latest).
Rozbal, připoj desku a spusť `WS2812-Controller.exe` (Windows může ukázat upozornění SmartScreen, protože soubor
není podepsaný: *Další informace → Přesto spustit*). Na jiných systémech spusť GUI ze zdrojů (viz [GUI](#ovládací-aplikace-gui)).

## Zapojení

| Signál | Pin | Poznámka |
|---|---|---|
| WS2812 DIN | PB6 (TIM4_CH1 + DMA) | doporučen level shifter 3,3 V → 5 V (74AHCT125), společná zem |
| Tlačítko MODE | PB12 → GND | krátce: další efekt, dlouze: zap/vyp |
| Tlačítko BRIGHT | PB13 → GND | cyklicky jas 8/32/64/128/255 |
| Tlačítko SPEED | PB14 → GND | cyklicky rychlost aktuálního efektu |
| Tlačítko COLOR | PB15 → GND | krátce: odstín +32, dlouze: **uložit do flash** (zelený záblesk) |
| Tlačítko LAMP | PB11 → GND | lampička (1–10 kroků): krátce: zhasnuto → krok 1 → … → poslední krok → zhasnuto, dlouze: zhasnout (ze zhasnutého: poslední krok) |
| USB | PA11/PA12 | pozor: některé Blue Pill mají špatný pull-up R10 (1,5 kΩ → 1,8 kΩ) |

Pásek napájej z vlastního zdroje 5 V (cca 60 mA na LED při plné bílé).

## Efekty

0 Solid · 1 Rainbow · 2 ColorCycle · 3 Chase · 4 Glitter · 5 Twinkle · 6 Fire · 7 Palette · 8 Script (uživatelský skript, výchozí ohňostroj)
(plynulý přechod 8 uživatelských barev). Každý efekt má vlastní `speed`, `hue`, `sat`.

## Build a nahrání

```powershell
git clone https://github.com/Kutilak/ws2812-stm32-controller.git
cd ws2812-stm32-controller
```

```powershell
pio run
pio run -t upload
```

Používá PlatformIO (STM32duino, USB CDC). **Windows:** `ar.exe` v toolchainu selže
při příliš dlouhé cestě k projektu — projekt drž v krátké cestě (např. `C:\w\ws2812`).

## USB protokol

Připoj se terminálem (115200, cokoliv — je to USB CDC) nebo `python tools/ws2812_ctl.py COMx`.
Příkaz = řádek textu, odpověď končí `OK` nebo `ERR ...`.

```
GET                       výpis nastavení
MODE <0..8>               efekt
POWER <0|1>
BRIGHT <0..255>
LEDS <1..128>             počet LED (MAX_LEDS v config.h)
SPEED|HUE|SAT <v> [efekt] parametr aktuálního nebo zadaného efektu
FADE <1..255> [efekt]     délka doznívání (Glitter / Twinkle; 128 = normální; konstanta skriptu GLOW)
PAL <0..7> <RRGGBB>       barva uživatelské palety
SAVE | LOAD | RESET
```

Příklad: `MODE 7`, `PAL 0 FF0000`, `PAL 1 0000FF`, `SPEED 200`, `SAVE`.

## Struktura

- `src/ws2812.cpp` – ovladač: TIM4 PWM + DMA1 kanál 7, bez přerušení (USB nevadí)
- `src/effects.cpp` – efekty
- `src/buttons.cpp` – debounce, krátký/dlouhý stisk
- `src/usb_cmd.cpp` – textový protokol
- `src/settings.cpp` – uložení do poslední 1 kB stránky flash (`0x0800FC00`)

## Stav ověření

Firmware (flash ≈ 62 kB z 62,4 kB vyhrazených, RAM ≈ 15 kB) běží na Blue Pillu s 120 LED; GUI má automatický test
(`--selftest`). Adalight byl ověřen vlastním odesílačem rámců, ne s reálným OpenRGB. Časování WS2812
(T0H ≈ 0,40 µs, T1H ≈ 0,80 µs) vychází z 72 MHz hodin; pokud blikají první LED, uprav `T0H`/`T1H` v `ws2812.cpp`.
Flash je téměř plná (MCU hlásí 64 kB) – dlouhé texty (návody pro AI) patří do GUI/dokumentace, ne do firmwaru.

## Automatické ukládání a nápověda

- Po **10 s bez změny** nastavení (USB i tlačítka) se aktuální stav – aktivní efekt, parametry všech efektů,
  jas, paleta, počet LED – sám uloží do flash a použije se po spuštění. `POWER` se neukládá (po startu je zapnuto).
- Příkaz `HELP` vrací kompletní textový návod pro programování (protokol, příkazy, efekty, příklady, Python).

## Vlastní efekty (skripty, efekt 8) a AI

MCU obsahuje malý skriptovací jazyk. Skript se spouští jednou za snímek, má proměnné `a..z`, paměť `M[0..127]`,
fyzikální konstanty (`DT`, `T`, `N`, `SPEED`, `HUE`, `SAT`, `GLOW`) a kreslicí příkazy (`PIXH`, `ADDH`, `FADE`, ...).

1. V terminálu k MCU pošli `HELP AI` (nebo použij hotový text v [docs/help_ai.txt](docs/help_ai.txt)) a vlož ho do chatu s AI.
2. Požádej o efekt („udělej pomalé vlny“, „ohňostroj s dvoubarevnými výbuchy“…).
3. AI vrátí blok `PROG BEGIN … PROG END`. Vlož ho do terminálu (`python tools/ws2812_ctl.py COM4`) nebo ulož do souboru
   a nahraj `python tools/ws2812_ctl.py COM4 --prog efekt.txt`.
4. MCU skript přeloží, uloží do flash a spustí. Při chybě vrátí `ERR line N: …` – pošli to AI zpět, ať ji opraví.

Příkazy: `PROG BEGIN/END/ABORT/RUN/STATUS/CLEAR`, `PROG DEMO [FIREWORKS|WAVES]`, `PIXELS` (ladění).
Výchozí skript je **ohňostroj** (pomalá raketa s gravitací, částice výbuchu odlétají na obě strany různou rychlostí, mají odpor vzduchu; jednobarevné, vícebarevné,
dvoubarevné a duhové výbuchy, různé barvy rakety). Rychlost se mění `SPEED`.
Limity: 500 instrukcí, 20 000 kroků na snímek (nekonečná smyčka MCU nezablokuje), `MAX_LEDS` je 128.

## Lampička

Páté tlačítko (PB11 → GND) udělá z pásku lampičku s **1–10 kroky** (výchozí 3). Každá změna stavu je 1s plynulý přechod.

| Akce | Výsledek |
|---|---|
| krátký stisk, zhasnuto | krok 1 |
| krátký stisk na kroku *k* | krok *k+1* |
| krátký stisk na posledním kroku | zhasnout |
| podržení z libovolného svítícího stavu (i efektu) | zhasnout |
| podržení ze zhasnutého stavu | poslední krok |

Krok je buď **barva** (libovolná RGB barva nebo teplota bílé 1500–6500 K) s vlastním jasem, nebo **efekt** s jeho nastavením
(rychlost / odstín / sytost daného efektu; jas kroku je pak poměr k celkovému jasu). Výchozí jsou tři kroky teplé bílé
na 5 / 20 / 70 %. Změna mezi dvěma různými efekty plynule zhasne a znovu rozsvítí (po 1 s). Krátký stisk během efektu
přepne na krok 1; zvolení efektu (tlačítko MODE nebo `MODE n`) lampičku opustí.

Nastavení v GUI (záložka *Lampička*) nebo přes USB (ukládá se do flash): `LAMP COUNT 5`, `LAMP STEP 1 COLOR FF8C2D 5`,
`LAMP STEP 2 TEMP 3000 20`, `LAMP STEP 4 FX 6 100` (efekt 6 = Fire), `LAMP STEP 2 PCT 30`, `LAMP 3` (zobrazit krok 3), `LAMP 0` (zhasnout).
Při vysokém jasu pásek odebírá hodně proudu (bílých 120 LED při 70 % asi 25 mA na LED), výchozí `CURRLIMIT 2000` je proto
ztlumí – zvyš ho, pokud to zdroj dovolí.

## Proudový limit

Firmware odhaduje odběr pásku (20 mA na kanál R/G/B při plném jasu + 1 mA klidově na LED) a při překročení limitu
automaticky sníží jas celého snímku, takže zdroj nepřetížíš a barvy zůstanou ve správném poměru.
`CURRLIMIT <mA>` nastaví limit (výchozí 2000 mA, `0` = vypnuto), ukládá se do flash.
`GET` ukazuje `CURRENT` (odhad) a `LIMITING`, když limit právě zasahuje. Je to odhad, ne měření – limit nastav o něco
níž, než zvládá zdroj. Při napájení jen z USB použij cca `CURRLIMIT 400`.

## Nouzový režim (safe mode)

Když špatně nastavený proud, jas nebo skript rozsvítí pásek tak, že nejde nic dělat, **podrž tlačítko MODE (PB12)
při restartu** (stiskni RESET nebo připoj napájení a drž MODE aspoň půl sekundy). Pásek zůstane zhasnutý a jen
**první LED slabě bliká červeně** (cca 3 mA). Tlačítka jsou v tomto režimu vypnutá, USB funguje:
oprav `CURRLIMIT`, `BRIGHT`, `LEDS`, `PROG CLEAR`, `RESET` …, ulož (`SAVE` nebo 10 s autosave) a `REBOOT`
(případně `SAFE 0` pro okamžitý návrat bez restartu). `SAFE 1` nouzový režim zapne i bez tlačítka.
Nahrávání firmwaru přes ST-Link funguje vždy bez ohledu na režim.

## Časovač spánku

**Dlouhý stisk tlačítka BRIGHT** (PB13) spustí časovač: první LED 10 s bliká zeleně a po **30 minutách** se pásek vypne.
Dalším dlouhým stiskem se časovač zruší (první LED 2 s bliká červeně). Zapnutí zpět: tlačítko MODE.
Přes USB: `SLEEP [minuty]` (default 30, `SLEEP 0` zruší), `GET` ukazuje zbývající čas (`SLEEP=…`).
Časovač se neukládá (po restartu je vypnutý) a po vypnutí se po startu pásek vždy rozsvítí.

## Ovládací aplikace (GUI)

`tools/ws2812_gui.py` (Windows: dvojklik na `tools/start_gui.bat`, vyžaduje Python a `pip install pyserial`).

- **Ovládání** – výběr efektu, rychlost / odstín / sytost (s výběrem barvy) / doznívání každého efektu, jas, počet LED, proudový limit, spánek,
  nouzový režim, editor palety (klik na barvu), uložení do paměti MCU, tovární nastavení. Nahoře živý náhled pásku.
- **Lampička** – doba fade (0–10 s), počet kroků (1–10); každý krok je barva (výběr barvy nebo posuvník teploty bílé) s vlastním jasem, nebo efekt
  s jasem; tlačítka pro zobrazení kroku; předvolby teploty pro všechny barevné kroky.
- **Skript** – editor se zvýrazněním syntaxe a číslováním řádků, příklady (kometa, déšť, meteory, polární záře,
  dýchání + vestavěné), nahrání do MCU (F5), chyba `ERR line N` se zvýrazní přímo v editoru.
- **AI pomocník** – sestaví prompt (základní návod z MCU + pokročilý návod + ověřené příklady + údaje o pásku,
  volitelně aktuální skript a poslední chyba) a zkopíruje ho do schránky. Odpověď AI vložíte zpět, GUI z ní
  vyjme kód (i z bloku ```) a nahraje ho do editoru nebo rovnou do MCU.
- **Soubory a paměť** – načtení nastavení z MCU, uložení / načtení projektu (`.json` s nastavením i skriptem),
  export jako příkazy. Každý nahraný skript se ukládá do `~/.ws2812_gui/scripts` (MCU zdrojový text nedrží).
- **Adalight / OpenRGB** – návod, test a **test rychlosti** (každá rychlost 115200 … 1 000 000 Bd 5 s, tempem sériové linky; doporučí nejvyšší rychlost bez chyb); **Konzole** – surová komunikace s MCU.

Kompletní návod pro AI bez GUI je v `docs/ai_guide_full.txt` (vytvoří ho `python tools/ws2812_gui.py --export-ai-guide soubor`);
pokročilá část je v `tools/ai_advanced_guide.txt`, ověřené příklady v `tools/examples/`.
Automatický test GUI proti zařízení: `python tools/ws2812_gui.py --selftest COM4`.

## Změny

Viz [CHANGELOG.md](CHANGELOG.md) (anglicky).

## USB režim Adalight (OpenRGB, Hyperion…)

MCU rozumí protokolu Adalight: rámec `Ada` + `hi` + `lo` + `hi^lo^0x55` + `RGB × (((hi<<8)|lo)+1)`. Po přijetí rámce má
obraz z PC přednost před efekty (jas 255, proudový limit platí), 30 s bez rámců = zpět k efektu. Příkaz `ADALIGHT 0|1`
příjem vypne/zapne, `GET` ukazuje `ADALIGHT=… active=… frames=…`. V OpenRGB přidej Adalight zařízení (COM port MCU,
počet LED = počet LED v MCU); GUI musí být odpojené, port používá jen jeden program.

## Příkaz VERSION a verze

`VERSION` vypíše název, verzi, autora a licenci firmwaru; `GET` obsahuje řádek `VERSION=…`. GUI zobrazuje verzi
na záložce **O programu** a v titulku okna. Jazyk GUI (čeština / angličtina) se přepíná vpravo nahoře a pamatuje se.

## Licence a uvedení původu

Volná licence **MIT s podmínkou uvedení původu** (soubor [LICENSE](LICENSE)). Software můžete zdarma používat,
upravovat a šířit, i komerčně. V každém forku, úpravě nebo odvozeném díle (zdroj i binárka) musí být **uveden
původní software „WS2812 STM32 Controller“, jeho autor Tomáš Stránský a odkaz https://github.com/Kutilak/ws2812-stm32-controller** – v dokumentaci
(README) i v informacích o programu (záložka „O programu“ v GUI, příkaz `VERSION` ve firmwaru). Stačí věta:

> Based on WS2812 STM32 Controller by Tomáš Stránský – https://github.com/Kutilak/ws2812-stm32-controller

Upravené verze musí být označené jako upravené a nesmí se tvářit jako původní software.
