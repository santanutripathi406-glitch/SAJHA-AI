@echo off
cd /d "%~dp0"
python -m pip install -r backend\requirements.txt || goto :fail
start "SAJHA API" cmd /k "cd backend && python -m uvicorn app.main:app --port 8000"
cd frontend
call npm install || goto :fail
start "" http://localhost:5173
call npm run dev
goto :eof
:fail
echo Setup failed. Check that Python and Node.js are installed.
pause
