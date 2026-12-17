@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==================================================
echo   AILive Studio - Khoi dong Phong Live AI
echo ==================================================

if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [OK] Da tao file .env tu .env.example
    )
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo [INFO] Chua co moi truong Python, dang chay cai dat...
    call setup\install_windows.bat
    if errorlevel 1 (
        echo [LOI] Cai dat that bai. Kiem tra Python 3.10/3.11 va thu lai.
        pause
        exit /b 1
    )
)

if not exist "frontend\dist\index.html" (
    where npm >nul 2>nul
    if %errorlevel%==0 (
        echo [INFO] Dang build giao dien React...
        pushd frontend
        if not exist "node_modules" call npm install
        call npm run build
        popd
    ) else (
        echo [CANH BAO] Chua co frontend\dist\index.html va may chua cai Node.js.
        echo Hay build san tren may code (npm run build) roi copy thu muc frontend\dist sang.
    )
)

echo.
echo [OK] Mo trinh duyet tai: http://127.0.0.1:8765
echo [OK] URL dan vao OBS:    http://127.0.0.1:8765/stage
echo Nhan Ctrl+C de dung server.
echo.
start "" "http://127.0.0.1:8765"
backend\.venv\Scripts\python.exe backend\run.py
pause
