# 架构设计

## 为什么是这个架构

用户的约束：**不要网页打开**（拒绝浏览器常驻）、要 APK 放桌面、要官方界面、框架先行模型后置。
最终选择：APK 内嵌 WebView 承载**官方仪表盘** + 一条**自动启动链路**。

## 组件

```
┌─ Hermes助手 APK (Java, 无第三方依赖) ──────────────────┐
│  MainActivity                                          │
│   ├─ 启动 → GET /api/status 探测后端 (3s 超时)         │
│   ├─ 未运行 → Termux RUN_COMMAND intent 自动拉起       │
│   │    proot-distro login ubuntu -- bash -c            │
│   │    "/opt/start-hermes.sh start; sleep infinity"    │
│   ├─ 轮询 ≤30s → WebView 加载 http://127.0.0.1:9119   │
│   └─ 全屏 (NoActionBar + 状态条加载后隐藏)             │
└──────────────┬─────────────────────────────────────────┘
               │ 127.0.0.1
┌─ proot Ubuntu 22.04 (aarch64) ────────────────────────┐
│  :9119  hermes dashboard   ← Web UI (SPA)             │
│  :8787  hermes-bridge.py   ← OpenAI 兼容 API (备选)   │
│         └ 每请求: hermes --cli -z <prompt>            │
│  /opt/start-hermes.sh      ← pidfile 管理两服务       │
└───────────────────────────────────────────────────────┘
```

## 设计决策记录

| 决策 | 备选 | 理由 |
|---|---|---|
| 官方仪表盘 (hermes dashboard) | 自绘聊天 UI | 用户要官方界面；含配置/密钥/会话管理，功能全 |
| WebView 内嵌 | 跳系统浏览器 | 不离开 APP，体验像原生 |
| RUN_COMMAND 自动启动 | 手动 Termux 命令 | 打开即用，无感 |
| sleep infinity 保活 | 无 | proot 退出会杀后台进程 |
| 桥接 :8787 (hermes -z 冷启动) | hermes serve JSON-RPC/WS | 协议简单、APK 零依赖；代价是每次请求冷启动秒级延迟 |
| 模型配置直接写 config.yaml | hermes model 交互向导 | 可脚本化、可复制、可审计 |
| 手机本地构建 APK | 电脑构建再传 | 用户没有电脑，全链路手机完成 |

## 未来优化

- 桥接改为常驻会话（去掉冷启动延迟）
- 消息推送/通知
- 沉浸式全屏模式
- Ollama 本地模型（离线，规避公司网络监控）
