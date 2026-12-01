@echo off
title Allo Tantie
cd /d "%~dp0"

echo === Verification de Node.js ===
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js n'est pas installe. Installez la version LTS sur https://nodejs.org puis relancez.
  pause
  exit /b 1
)
node -v

echo.
echo === Installation des modules ^(rapide si deja fait^) ===
call npm install
if errorlevel 1 (
  echo.
  echo ERREUR pendant l'installation. Copiez les lignes "npm error" ci-dessus.
  pause
  exit /b 1
)

echo.
echo === Lancement : scannez le QR code avec Expo Go ===
call npx expo start
pause
