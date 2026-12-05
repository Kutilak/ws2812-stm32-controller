@echo off
rem Spusti ovladaci aplikaci WS2812 (vyzaduje Python a: pip install pyserial)
python "%~dp0ws2812_gui.py" %*
