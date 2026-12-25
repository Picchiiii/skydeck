@echo off
rem Publishes the website with the download turned off.
cd /d "%~dp0.."
.venv\Scripts\python website\publish.py off
pause
