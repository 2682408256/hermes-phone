#!/bin/sh
# Hermes Agent 服务管理：仪表盘(9119) + 桥接(8787) + 中文聊天UI(3000)
# 用法: /opt/start-hermes.sh {start|stop|status|restart}
export HOME=/root
VENV=/opt/hermes-venv
BRIDGE_PID=/tmp/hermes_bridge.pid
DASH_PID=/tmp/hermes_dash.pid
UI_PID=/tmp/hermes_ui.pid
BRIDGE_LOG=/tmp/hermes_bridge.log
DASH_LOG=/tmp/hermes_dash.log
UI_LOG=/tmp/hermes_ui.log

is_alive() { [ -f "$1" ] && kill -0 "$(cat $1)" 2>/dev/null; }

start() {
    if is_alive $BRIDGE_PID; then
        echo "桥接(8787): 已在运行 (pid $(cat $BRIDGE_PID))"
    else
        nohup $VENV/bin/python /opt/hermes-bridge.py --port 8787 >$BRIDGE_LOG 2>&1 &
        echo $! > $BRIDGE_PID
        echo "桥接(8787): 已启动 (pid $(cat $BRIDGE_PID))"
    fi
    if is_alive $DASH_PID; then
        echo "仪表盘(9119): 已在运行 (pid $(cat $DASH_PID))"
    else
        nohup $VENV/bin/hermes dashboard --no-open --port 9119 >$DASH_LOG 2>&1 &
        echo $! > $DASH_PID
        echo "仪表盘(9119): 已启动 (pid $(cat $DASH_PID))"
    fi
    if is_alive $UI_PID; then
        echo "中文UI(3000): 已在运行 (pid $(cat $UI_PID))"
    else
        # 清理残留的 next-server (npm 父进程被杀时子进程可能存活)
        for p in /proc/[0-9]*/cmdline; do
            if grep -q "next-server" "$p" 2>/dev/null; then
                pid=$(basename "$(dirname "$p")")
                kill -9 "$pid" 2>/dev/null
                echo "已清理残留 next-server (pid $pid)"
            fi
        done
        if [ -d /opt/nextchat/.next ]; then
            (cd /opt/nextchat && export BASE_URL=http://127.0.0.1:8787 && \
             export OPENAI_API_KEY=sk-dummy-hermes && \
             export DEFAULT_MODEL=deepseek-v4-flash-0731 && \
             nohup /opt/node/bin/npm start -- -p 3000 >$UI_LOG 2>&1 & echo $! > $UI_PID)
            echo "中文UI(3000): 已启动 (pid $(cat $UI_PID))"
        else
            echo "中文UI(3000): 未构建 (.next 不存在)，先构建: cd /opt/nextchat && npm run build"
        fi
    fi
    sleep 2
}

stop() {
    for pf in $BRIDGE_PID $DASH_PID $UI_PID; do
        if [ -f "$pf" ]; then kill "$(cat $pf)" 2>/dev/null; rm -f "$pf"; fi
    done
    echo "已停止"
}

status() {
    echo "桥接(8787):  $(is_alive $BRIDGE_PID && echo 运行中 || echo 未运行)"
    echo "仪表盘(9119): $(is_alive $DASH_PID && echo 运行中 || echo 未运行)"
    echo "中文UI(3000): $(is_alive $UI_PID && echo 运行中 || echo 未运行)"
}

case "$1" in
    start) start ;;
    stop) stop ;;
    restart) stop; sleep 1; start ;;
    status) status ;;
    *) echo "用法: $0 {start|stop|status|restart}"; exit 1 ;;
esac
