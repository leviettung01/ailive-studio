@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0\.."

echo ==================================================
echo   AILive Studio - Cai dat nhanh tren Windows
echo ==================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay Python. Cai Python 3.11 (tick "Add Python to PATH") tu python.org
    exit /b 1
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [CANH BAO] Chua co FFmpeg trong PATH.
    echo Chay lenh sau trong PowerShell de cai FFmpeg:
    echo     winget install Gyan.FFmpeg
    echo.
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo [1/3] Dang tao Python venv...
    where uv >nul 2>nul
    if %errorlevel%==0 (
        uv venv backend\.venv --python 3.11
    ) else (
        python -m venv backend\.venv
    )
)

echo [2/3] Dang cai thu vien backend...
where uv >nul 2>nul
if %errorlevel%==0 (
    uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.txt
) else (
    backend\.venv\Scripts\python.exe -m pip install --upgrade pip
    backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
)

set /p INSTALL_TT="Ban co muon cai goi TikTokLive (doc cmt kenh that)? [y/N]: "
if /i "%INSTALL_TT%"=="y" (
    backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-tiktok.txt
)

where npm >nul 2>nul
if %errorlevel%==0 (
    echo [3/3] Dang cai & build frontend React...
    pushd frontend
    call npm install
    call npm run build
    popd
) else (
    echo [3/3] Bo qua build frontend vi khong co Node.js (dung san frontend\dist neu da copy).
)

echo.
echo [HOAN TAT] Chay file start.bat de mo AILive Studio!
