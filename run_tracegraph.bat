@echo off
setlocal
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m scripts.run_workbench --case data\case_alpha
if errorlevel 1 exit /b 1
python -m scripts.serve_dashboard --case case_alpha
endlocal
