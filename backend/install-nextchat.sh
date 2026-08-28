#!/bin/sh
# 一键部署 NextChat (ChatGPT-Next-Web) 中文聊天 UI
# 前置: node >= 18 (本机: /opt/node), 桥接服务已运行 (8787)
set -e
NEXTCHAT_DIR=${1:-/opt/nextchat}
export PATH=/opt/node/bin:$PATH
npm config set registry https://registry.npmmirror.com

if [ ! -d "$NEXTCHAT_DIR" ]; then
    echo "下载 NextChat 源码..."
    wget -c -t 8 -q https://codeload.github.com/ChatGPTNextWeb/ChatGPT-Next-Web/tar.gz/refs/heads/main -O /tmp/nextchat.tar.gz
    mkdir -p "$NEXTCHAT_DIR" && tar xzf /tmp/nextchat.tar.gz -C "$NEXTCHAT_DIR" --strip-components=1
fi

cd "$NEXTCHAT_DIR"
echo "npm install..."
npm install --no-audit --no-fund
echo "构建 (mask + next build)..."
npm run mask
BUILD_MODE=standalone npx next build
echo "完成。用 /opt/start-hermes.sh start 启动 (BASE_URL=http://127.0.0.1:8787)"
