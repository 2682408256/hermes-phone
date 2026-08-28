# Hermes Agent on Android (proot) — 手机端 AI Agent 完整方案

在 Android 手机的 proot Ubuntu 容器里部署 [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent)，
并用自建 Android APK 把它变成手机桌面应用（官方 Web 仪表盘 + 自动启动后端）。

```
┌─────────────── 手机 (Android) ───────────────┐
│                                              │
│   Hermes助手 APK (WebView)                    │
│     ├── 打开时检查 http://127.0.0.1:3000      │
│     ├── 未运行 → Termux RUN_COMMAND 自动启动  │
│     └── 加载中文聊天界面 NextChat (全屏)            │
│              │                               │
│   Termux (宿主) ──proot-distro── Ubuntu 22.04 │
│       ├── hermes-agent 0.19.0 (Python 3.11)  │
│       ├── 中文UI :3000 (NextChat)            │
│       ├── 仪表盘  :9119 (hermes dashboard)   │
│       ├── 桥接服务 :8787 (OpenAI 兼容+SSE)    │
│       └── Gradle/JDK/SDK (APK 构建链, aarch64)│
└──────────────────────────────────────────────┘
```

## 特性

- ✅ **纯中文聊天界面**（NextChat / ChatGPT-Next-Web，官方开源，中文优先）
- ✅ 官方 Hermes Web 仪表盘（:9119，英文，用于配置/会话管理）
- ✅ APK 打开自动检查 → 自动启动后端 → 全屏 WebView（无标题栏）
- ✅ 官方 Hermes 图标（5 种分辨率）
- ✅ 任意 OpenAI 兼容第三方端点（config.yaml 一行切换）
- ✅ 开机自启方案（Termux:Boot）
- ✅ 附赠：OpenAI 兼容桥接 API (:8787)，供其他客户端使用

## 目录

| 路径 | 说明 |
|---|---|
| `android/` | Android APK 工程（Gradle 8.11.1 / AGP 8.10.1，含 wrapper） |
| `backend/` | 桥接服务 + 服务管理脚本 + NextChat 部署脚本 + 模型配置示例 |
| `docs/lessons-learned.md` | **踩坑经验总结**（必读，都是搜不到的坑） |
| `dist/hermes-v3.0.apk` | 已签名的安装包（官方图标版，指向中文 UI :3000） |

## 快速开始

### 1. 准备 proot 环境（手机）

```bash
# Termux 里
pkg install proot-distro
proot-distro install ubuntu
proot-distro login ubuntu
```

### 2. 安装 hermes-agent（proot 内）

```bash
# hermes 要求 Python >=3.11,<3.14；Ubuntu 22.04 自带 3.10 → 源码编译
apt install -y build-essential zlib1g-dev libssl-dev libffi-dev libbz2-dev liblzma-dev libsqlite3-dev
wget https://mirrors.huaweicloud.com/python/3.11.9/Python-3.11.9.tgz
tar xzf Python-3.11.9.tgz && cd Python-3.11.9
./configure --prefix=/opt/python311 && make -j8 && make install

# pip 在 proot 有 bug：platformdirs 检测安卓会崩，打补丁
# /usr/lib/python3/dist-packages/pip/_vendor/platformdirs/android.py
#   else: raise OSError(...)  →  else: result = ""

/opt/python311/bin/python3.11 -m venv /opt/hermes-venv
/opt/hermes-venv/bin/pip install -U pip
/opt/hermes-venv/bin/pip install "hermes-agent[cli]" fastapi uvicorn
```

### 3. 配置模型（第三方 OpenAI 兼容端点）

```bash
cp backend/config.example.yaml /root/.hermes/config.yaml
cp backend/.env.example /root/.hermes/.env
chmod 600 /root/.hermes/config.yaml /root/.hermes/.env
# 编辑填上你的 base_url 和 api_key，chmod 后生效
/opt/start-hermes.sh restart
# 测试: hermes --cli -z "你好"
```

> 注意：`~/.hermes` 的 HOME 必须一致（本方案统一 `/root`，`start-hermes.sh` 里已 export）。

### 4. 构建 APK（aarch64 手机直接构建）

```bash
cd android
./gradlew :app:assembleDebug
# 产物: app/build/outputs/apk/debug/app-debug.apk
```

> 关键：AGP 的 aapt2 只有 x86_64 版，aarch64 上必须用 qemu 包装，
> 且覆盖路径必须**以 aapt2 结尾**，详见 docs/lessons-learned.md。
> 若直接用 dist/ 里的现成 APK 可跳过本步。

### 5. 安装到手机

```bash
# Termux 里 (容器外)
termux-setup-storage
cp $PREFIX/var/lib/proot-distro/installed-rootfs/*/home/dsh/workspace/hermes-phone/dist/hermes-v2.1.apk ~/storage/downloads/
```

然后手机"文件"→ 下载 → 安装。

### 6. 一次性设置

- Termux 设置 → 勾选「允许外部应用」（APK 自动启动后端的开关）
- 首次打开 APK：自动检查 → 自动启动 → 全屏仪表盘

### 7. 开机自启（可选）

F-Droid 装 Termux:Boot，在 Termux 里创建：

```bash
mkdir -p ~/.termux/boot
cat > ~/.termux/boot/start-hermes.sh <<'SH'
#!/data/data/com.termux/files/usr/bin/bash
proot-distro login ubuntu -- bash -c "/opt/start-hermes.sh start; sleep infinity"
SH
chmod +x ~/.termux/boot/start-hermes.sh
```

> ⚠️ `sleep infinity` 必须保留：proot 登录会话退出时会带走容器内的后台进程。

## 服务管理

```bash
/opt/start-hermes.sh {start|stop|status|restart}
# 仪表盘 :9119 (hermes dashboard) + 桥接 :8787 (OpenAI 兼容)
```

## 切换模型

```bash
# 方式一：交互式
hermes model
# 方式二：改 /root/.hermes/config.yaml 的 model.default 后 restart
```

## 安全提醒

- API key 存在 /root/.hermes/ 下，权限 600，**不要提交到 git**
- 本仓库只含占位符示例，绝无真实密钥
- 公司/公共 WiFi 建议配合 VPN 使用（第三方 API 流量会走网络）
