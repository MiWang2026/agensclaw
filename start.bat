@echo off
chcp 65001 >nul
title AgensClaw Server

echo ========================================
echo   AgensClaw 短剧生成平台
echo ========================================
echo.

cd /d "%~dp0"

echo [1/2] 检查Python环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到Python，请先安装Python 3.8+
    pause
    exit /b 1
)
echo [OK] Python环境正常

echo.
echo [2/2] 启动服务器...
echo.
echo 访问地址: http://localhost:8000
echo 按 Ctrl+C 停止服务
echo ========================================
echo.

python run.py server 8000

pause
