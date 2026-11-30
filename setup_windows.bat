@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m scripts.run_workbench --case data\case_alpha
if errorlevel 1 (
  echo.
  echo Setup or analysis failed. Read the error above.
  exit /b 1
)
echo.
echo TraceGraph setup completed.
echo Open outputs\case_alpha\dashboard.html in your browser,
echo or run: python -m scripts.serve_dashboard --case case_alpha
endlocal
