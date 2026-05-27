#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== QQ 实时对话 AI 分析系统 — 安装 ==="

# 1. 创建虚拟环境
if [ ! -d "venv" ]; then
    echo "[1/4] 创建虚拟环境..."
    python3 -m venv venv
else
    echo "[1/4] 虚拟环境已存在，跳过"
fi

# 2. 安装依赖
echo "[2/4] 安装 Python 依赖..."
./venv/bin/pip install -r requirements.txt -q

# 3. 创建默认配置
if [ ! -f "config.yaml" ]; then
    echo "[3/4] 创建默认配置 config.yaml..."
    cp config.example.yaml config.yaml
    echo "  → 请编辑 config.yaml 填入 API Key"
else
    echo "[3/4] config.yaml 已存在，跳过"
fi

# 4. 安装全局命令
INSTALL_DIR="${HOME}/.local/bin"
mkdir -p "$INSTALL_DIR"
ln -sf "$SCRIPT_DIR/bin/qq-analyzer" "$INSTALL_DIR/qq-analyzer"
echo "[4/4] 全局命令已安装: qq-analyzer"

# 检查 PATH
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    echo ""
    echo "⚠ $INSTALL_DIR 不在 PATH 中，请将以下行加入 ~/.bashrc 或 ~/.zshrc："
    echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

echo ""
echo "安装完成！"
echo ""
echo "  启动服务:    cd $SCRIPT_DIR && python run.py"
echo "  CLI 操作:    qq-analyzer status"
echo ""
