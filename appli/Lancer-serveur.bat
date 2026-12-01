@echo off
title Serveur Tantie
cd /d "%~dp0server"
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js n'est pas installe. Voir https://nodejs.org
  pause
  exit /b 1
)
if not exist .env (
  copy .env.example .env >nul
  echo.
  echo Le fichier server\.env vient d'etre cree.
  echo Ouvrez-le avec le Bloc-notes, remplacez le texte apres le signe = par votre cle API Anthropic,
  echo enregistrez, puis relancez ce fichier.
  notepad .env
  pause
  exit /b 0
)
node server.js
pause
