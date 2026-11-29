@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

title Anime Abyss - Local Server (http://127.0.0.1:5055)

if not exist ".venv\Scripts\waitress-serve.exe" (
    echo [Error] .venv\Scripts\waitress-serve.exe not found!
    echo Please run inside the Anime Abyss project folder with .venv installed.
    pause
    exit /b 1
)

netstat -ano | findstr ":5055 " | findstr "LISTENING" >nul
if %errorlevel%==0 (
    echo [Info] Anime Abyss is already running on http://127.0.0.1:5055
    start "" "http://127.0.0.1:5055"
    timeout /t 2 /nobreak >nul
    exit /b 0
)

echo ============================================================
echo   Anime Abyss (动画深渊) 正在启动...
echo   访问地址: http://127.0.0.1:5055
echo   按 Ctrl+C 或直接关闭本窗口即可停止服务
echo ============================================================
echo.

start "" /b cmd /c "timeout /t 2 /nobreak >nul && start "" http://127.0.0.1:5055"
".venv\Scripts\waitress-serve.exe" --host=127.0.0.1 --port=5055 --threads=8 --call abyss:create_app

pause
