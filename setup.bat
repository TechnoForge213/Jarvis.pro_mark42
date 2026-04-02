@echo off
echo Setting up JARVIS...

:: Create virtual environment (if you already use .venv, you can skip this)
python -m venv jarvis_env
call jarvis_env\Scripts\activate

:: Install Python dependencies
pip install -r Requirements.txt

:: Setup UI
cd ui
npm install
cd ..

echo.
echo Setup complete!
echo.
echo To run JARVIS:
echo - Run: python main.py
echo - Or double-click: run.bat
pause

