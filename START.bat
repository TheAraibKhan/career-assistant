@echo off
setlocal

echo Starting CareerAssist...

python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.9+ is required.
    pause
    exit /b 1
)

python -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

echo Running test suite...
python -m pytest -q
if errorlevel 1 (
    echo WARNING: Some tests reported failures - check output above.
)

echo.
echo CareerAssist is running at http://localhost:5000
echo   Home:            http://localhost:5000/
echo   Workspace:       http://localhost:5000/app
echo   Resume Lab:      http://localhost:5000/app/resume-lab
echo   Guidance Hub:    http://localhost:5000/guidance/
echo   ATS Diagnostics: http://localhost:5000/features/ats-detection
echo.
python app.py
pause
