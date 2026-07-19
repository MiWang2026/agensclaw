#!/bin/bash
# AgensClaw 启动脚本 (Linux/Mac)

echo "========================================"
echo "  AgensClaw 短剧生成平台"
echo "========================================"
echo ""

# 切换到脚本所在目录
cd "$(dirname "$0")"

# 检查Python
echo "[1/2] 检查Python环境..."
if ! command -v python3 &> /dev/null; then
    echo "[错误] 未找到Python3，请先安装"
    exit 1
fi
echo "[OK] Python环境正常"

echo ""
echo "[2/2] 启动服务器..."
echo ""
echo "访问地址: http://localhost:8000"
echo "按 Ctrl+C 停止服务"
echo "========================================"
echo ""

python3 run.py server 8000
