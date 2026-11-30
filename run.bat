@echo off
chcp 65001 >nul
cd /d "%~dp0"
setlocal

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Tao moi truong Python .venv ...
  python -m venv .venv || goto :err
)
echo [2/3] Cai thu vien server ...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto :err

if not exist "web\dist\index.html" (
  where npm >nul 2>nul
  if errorlevel 1 (
    echo Chua co giao dien da build va may chua cai Node.js.
    echo Cai Node.js LTS tu https://nodejs.org roi chay lai run.bat
    goto :err
  )
  echo [3/3] Build giao dien web ...
  pushd web
  call npm install --no-fund --no-audit || (popd & goto :err)
  call npm run build || (popd & goto :err)
  popd
)

if not exist ".env" copy ".env.example" ".env" >nul && echo Da tao .env tu .env.example - mo ra sua ENGINE_DIR / MEDIA_DIR neu can.
echo.
echo Mo trinh duyet: http://127.0.0.1:8787  (Ctrl+C de tat)
".venv\Scripts\python.exe" -m server
goto :eof

:err
echo.
echo Co loi, xem thong bao ben tren.
pause
exit /b 1
