@echo off
title Allo Tantie (mode tunnel)
cd /d "%~dp0"
if not exist node_modules call npm install
echo.
echo === Lancement en mode tunnel : scannez le QR code avec Expo Go ===
call npx expo start --tunnel
pause
