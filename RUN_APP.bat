@echo off
REM Double-click to start the Smart City Transportation Optimizer app.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First-time setup: creating virtual environment and installing packages...
  py -m venv .venv
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  .venv\Scripts\python.exe -m pip install -e .
)
echo Opening http://localhost:8501  (Pakistan routes: left sidebar ^> Pakistan Routes)
.venv\Scripts\python.exe -m streamlit run app\streamlit_app.py
pause
