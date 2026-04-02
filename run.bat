@echo off
echo Starting JARVIS System...

:: Start backend (prefer existing .venv if present)
if exist ".venv\Scripts\activate.bat" (
  start cmd /k ".venv\Scripts\activate && python main.py"
) else (
  start cmd /k "jarvis_env\Scripts\activate && python main.py"
)

:: Wait a bit then start frontend
timeout /t 3 >nul
start cmd /k "cd ui && npm run dev"

echo.
echo JARVIS started!
echo Frontend: http://localhost:3000
pause

