@echo off
rem Publishes the website with the download turned on.
cd /d "%~dp0.."
.venv\Scripts\python website\publish.py on
pause
