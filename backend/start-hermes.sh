#!/bin/sh
# Hermes Agent 服务管理：仪表盘(9119) + 桥接(8787)
export HOME=/root
# 用法: /opt/start-hermes.sh {start|stop|status|restart}
VENV=/opt/hermes-venv
BRIDGE_PID=/tmp/hermes_bridge.pid
DASH_PID=/tmp/hermes_dash.pid
BRIDGE_LOG=/tmp/hermes_bridge.log
DASH_LOG=/tmp/hermes_dash.log

is_alive() { [ -f "$1" ] && kill -0 "$(cat $1)" 2>/dev/null; }

start() {
    # 桥接服务 (OpenAI 兼容 API, 8787)
    if is_alive $BRIDGE_PID; then
        echo "桥接服务已在运行 (pid $(cat $BRIDGE_PID))"
    else
        nohup $VENV/bin/python /opt/hermes-bridge.py --port 8787 >$BRIDGE_LOG 2>&1 &
        echo $! > $BRIDGE_PID
        echo "桥接服务已启动 (pid $(cat $BRIDGE_PID))"
    fi
    # 仪表盘 (官方 Web UI, 9119)
    if is_alive $DASH_PID; then
        echo "仪表盘已在运行 (pid $(cat $DASH_PID))"
    else
        nohup $VENV/bin/hermes dashboard --no-open --port 9119 >$DASH_LOG 2>&1 &
        echo $! > $DASH_PID
        echo "仪表盘已启动 (pid $(cat $DASH_PID))"
    fi
    sleep 2
}

stop() {
    for pf in $BRIDGE_PID $DASH_PID; do
        if [ -f "$pf" ]; then kill "$(cat $pf)" 2>/dev/null; rm -f "$pf"; fi
    done
    echo "已停止"
}

status() {
    echo "桥接(8787): $(is_alive $BRIDGE_PID && echo 运行中 || echo 未运行)"
    echo "仪表盘(9119): $(is_alive $DASH_PID && echo 运行中 || echo 未运行)"
}

case "$1" in
    start) start ;;
    stop) stop ;;
    restart) stop; sleep 1; start ;;
    status) status ;;
    *) echo "用法: $0 {start|stop|status|restart}"; exit 1 ;;
esac
