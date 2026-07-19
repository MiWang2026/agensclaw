# AgensClaw PowerShell 启动脚本

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  AgensClaw 短剧生成平台" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 切换到脚本所在目录
Set-Location $PSScriptRoot

# 检查Python
Write-Host "[1/2] 检查Python环境..." -ForegroundColor Yellow
try {
    $pythonVersion = python --version 2>&1
    Write-Host "[OK] $pythonVersion" -ForegroundColor Green
} catch {
    Write-Host "[错误] 未找到Python，请先安装Python 3.8+" -ForegroundColor Red
    Read-Host "按回车退出"
    exit 1
}

Write-Host ""
Write-Host "[2/2] 启动服务器..." -ForegroundColor Yellow
Write-Host ""
Write-Host "访问地址: http://localhost:8000" -ForegroundColor Green
Write-Host "按 Ctrl+C 停止服务" -ForegroundColor Gray
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

python run.py server 8000

Read-Host "按回车退出"
