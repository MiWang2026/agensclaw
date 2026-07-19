@echo off
chcp 65001 >nul
title AgensClaw Status Check

echo ========================================
echo   AgensClaw 服务状态检查
echo ========================================
echo.

netstat -ano | findstr :8000 >nul 2>&1
if %errorlevel%==0 (
    echo [OK] 服务器正在运行
    echo.
    echo 访问地址: http://localhost:8000
    echo.
    echo 按 Ctrl+C 停止服务
    echo.
    python run.py tool get_video_status --arguments "{}" 2>nul
) else (
    echo [提示] 服务器未运行
    echo.
    echo 启动命令:
    echo   双击 start.bat
    echo   或运行: python run.py server 8000
)

echo.
pause
