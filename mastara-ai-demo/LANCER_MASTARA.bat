@echo off
rem Lance MASTARA AI : double-cliquer sur ce fichier, ou taper .\LANCER_MASTARA.bat
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_local.ps1" %*
if errorlevel 1 pause
