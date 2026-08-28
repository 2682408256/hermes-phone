# 踩坑经验总结 (Lessons Learned)

> 本文档记录在 Android 手机 (aarch64, proot Ubuntu 22.04) 上部署 hermes-agent
> 并构建 Android APK 的全部实战经验。多数坑在公开资料里搜不到，是反编译源码、
> 试错才定位的。按"杀伤力"排序。

## 1. pip 在 Android proot 里直接崩（jnius 报错）

**现象**：`pip install` 报 `ModuleNotFoundError: No module named 'jnius'`。

**根因**：pip 内置的 `platformdirs` 在安卓上走 `android.py` 分支，proot 环境下
没有安卓 API 可调用，`else` 分支直接 `raise OSError`。

**修复**：
```python
# /usr/lib/python3/dist-packages/pip/_vendor/platformdirs/android.py
# else:  raise OSError(...)  改成:
else:
    result = ""
```
改完 `pip install -U pip` 升级到新版本即愈。

## 2. hermes-agent 要求 Python >=3.11,<3.14，Ubuntu 22.04 只有 3.10

**方案**：源码编译 3.11.9（华为云镜像快）：
```bash
apt install -y build-essential zlib1g-dev libssl-dev libffi-dev libbz2-dev liblzma-dev libsqlite3-dev
wget https://mirrors.huaweicloud.com/python/3.11.9/Python-3.11.9.tgz
./configure --prefix=/opt/python311 && make -j8 && make install   # 8 核约 3-4 分钟
```

## 3. aapt2 没有 aarch64 版（Android SDK 的世纪大坑）

**现象**：AGP 构建时找不到 aapt2，或下载 aapt2 失败。

**根因**：Google 只发布 x86_64 aapt2 二进制（Google Maven 的 aapt2-* 包全是 x86_64）。

**方案**：qemu 用户态模拟 + 交叉 glibc：
```bash
apt install qemu-user-static libc6-amd64-cross libstdc++6-amd64-cross
ln -s /usr/x86_64-linux-gnu/lib /usr/x86_64-linux-gnu/lib64
# /opt/dl/bin/aapt2  (名字必须以 aapt2 结尾！见下条)
#!/bin/sh
exec env LD_LIBRARY_PATH=/usr/x86_64-linux-gnu/lib \
  qemu-x86_64-static -L /usr/x86_64-linux-gnu /opt/dl/aapt2-bin "$@"
```
gradle.properties:
```properties
android.aapt2FromMavenOverride=/opt/dl/bin/aapt2
```

## 4. AGP 校验 aapt2 覆盖路径必须以 "aapt2" 结尾（全网搜不到）

**现象**：路径正确、文件存在、可执行，仍报
`Custom AAPT2 location does not point to an AAPT2 executable`。

**定位**：反编译 AGP 的 `Aapt2FromMaven$Companion.create`：
```java
// javap -p -c Aapt2FromMaven
if (!path.endsWith(FN_AAPT2)) throw new IllegalStateException(
    "Custom AAPT2 location does not point to an AAPT2 executable");
```
**结论**：覆盖路径的文件名**必须**以 `aapt2` 结尾。把 wrapper 命名为 `aapt2` 即解。

## 5. Gradle 发行版在 gradle.org 超时 → 用腾讯镜像

```bash
# services.gradle.org 在国内经常超时
wget https://mirrors.cloud.tencent.com/gradle/gradle-8.11.1-bin.zip
# AGP 依赖用阿里/腾讯 maven 镜像（gradle.properties 里配 repositories）
```

## 6. hermes 三种形态别搞混（serve ≠ dashboard）

| 命令 | 形态 | 说明 |
|---|---|---|
| `hermes -z "prompt"` | 一次性 CLI | 每请求冷启动，秒级延迟 |
| `hermes serve` | **无头**后端 | JSON-RPC/WebSocket，给 Electron 桌面 App 用，**不吐网页**(根路径 404) |
| `hermes dashboard` | **Web 仪表盘** | 真正的网页 UI（Vite SPA），聊天/配置/密钥/会话管理 |

验证是否 Web 版：`curl http://127.0.0.1:9119/` 应返回 `<!doctype html>` + `<title>Hermes Agent - Dashboard</title>`。

## 7. hermes 模型配置格式（反编译源码确认）

配置文件：`~/.hermes/config.yaml`（设置）+ `~/.hermes/.env`（密钥）。

```yaml
# config.yaml — 模型名放 model.default！(main.py:934 `model_cfg.get("default")`)
model:
  default: deepseek-v4-flash-0731
  provider: custom          # 关键：custom 直连 OpenAI 兼容端点
  base_url: https://xxx/v1
  api_key: sk-xxx
custom_providers:           # 供 hermes model 菜单复用
  - name: my-endpoint
    base_url: https://xxx/v1
    api_key: sk-xxx
    model: deepseek-v4-flash-0731
```
```bash
# .env — 官方管理的环境变量
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=https://xxx/v1
```
验证：`hermes --cli -z "你好"` 能回答即成功。切换模型：改 `model.default` 后 restart。

## 8. HOME 不一致导致"配置了却没用"

桥接/仪表盘/手动 CLI 若 HOME 不同，会各读各的 `~/.hermes`。
**统一方案**：`start-hermes.sh` 里 `export HOME=/root`，所有入口走同一份配置。

## 9. proot 会话退出会带走后台进程（保活陷阱）

**现象**：在 proot 里 nohup 启动服务后退出容器，服务没了。

**原因**：proot 是用户态 ptrace 模拟，登录进程退出时清理被跟踪进程树。

**修复**：启动命令末尾挂住会话：
```bash
proot-distro login ubuntu -- bash -c "/opt/start-hermes.sh start; sleep infinity"
```
Termux:Boot 开机自启同理。

## 10. APK 自动启动 proot 里的服务：Termux RUN_COMMAND

Android 应用无法直接执行 proot 命令，但可以发 Intent 给 Termux：

```java
Intent i = new Intent("com.termux.RUN_COMMAND");
i.setClassName("com.termux", "com.termux.app.RunCommandService");
i.putExtra("com.termux.RUN_COMMAND_PATH",
        "/data/data/com.termux/files/usr/bin/proot-distro");
i.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", new String[]{
        "login", "ubuntu", "--", "bash", "-c",
        "/opt/start-hermes.sh start; sleep infinity"});
i.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
startService(i);
```
前置条件：Termux 设置 → 「允许外部应用」。未开启会抛 SecurityException，需兜底提示。

## 11. WebView 全屏的坑

- 标题栏：默认主题是 `Theme.Material.Light.DarkActionBar`，会显示 app label 占一行。
  改 `@android:style/Theme.Material.Light.NoActionBar`。
- 状态条也占地方：加载成功后把顶部状态条 View `setVisibility(GONE)`，仪表盘全屏。
- 明文 HTTP：manifest 需要 `android:usesCleartextTraffic="true"`，否则 WebView 拒载 127.0.0.1。

## 12. 官方图标从哪拿

pip 包里只有 favicon.ico；完整图标在源码仓库：
```
apps/desktop/assets/icon.png   (1024×1024, 桌面版官方图标)
```
用 PIL 缩放到 mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi} 即得 5 档图标。

## 13. 通用技巧

- 沙箱/容器里 `ps/pgrep/pkill` 可能看不到进程（/proc 不全）→ 用 PID 文件 + `kill -9 <pid>`
- 大文件下载优先镜像（华为云 python / 腾讯 gradle / 清华 pypi）
- github 直连不稳 → `wget -c -t 8` 断点续传
- 反编译 AGP jar 定位校验逻辑：`javap -p -c com.android.build.gradle.internal.res.Aapt2FromMaven`

## 14. NextChat (ChatGPT-Next-Web) 部署三连坑

**选择理由**：中文界面、支持自定义 OpenAI 兼容地址、无数据库、Node 轻量部署——
比 LobeChat 轻、比 Open WebUI 省资源，最适合手机。

1. **BASE_URL 不要带 /v1**：NextChat 拼 URL 是 `baseUrl + "/" + "v1/chat/completions"`，
   设 `BASE_URL=http://127.0.0.1:8787` 会得到 `/v1/chat/completions`；
   带 /v1 会得到 `/v1/v1/chat/completions`（FastAPI 404 特征：`{"detail":"Not Found"}`）。
2. **API 路径带 v1 前缀**：客户端调 `/api/openai/v1/chat/completions`（不是 `/api/openai/chat/completions`），
   否则 403 "you are not allowed to request ..."（OpenaiPath 白名单是 v1/*）。
3. **npm 父进程被杀，子进程 next-server 成孤儿**：`kill npm` 不会杀 `next start` 的子进程，
   重启前必须扫 `/proc/[0-9]*/cmdline` 里匹配 `next-server` 的进程杀掉，否则旧环境变量继续占端口。

其他：
- 构建脚本用 yarn，没 yarn 就手动 `npm run mask && BUILD_MODE=standalone npx next build`
- 默认模型环境变量 `DEFAULT_MODEL`；模型列表从桥接的 `GET /v1/models` 拉取（桥接需实现）
- `next start` 对 standalone 构建会告警，但实际可用；APK 侧健康检查指向 `http://127.0.0.1:3000/`

## 15. 桥接服务 SSE 支持（v1.1）

NextChat 默认 `stream:true`。hermes -z 是一次性输出，无法真流式，
但可以**单块直出**：跑完 hermes 后发一条含完整 delta.content 的 chunk + `[DONE]`，
所有 OpenAI 客户端都能正常接收。同时实现了 `GET /v1/models` 供前端拉模型列表。

## 16. 仪表盘默认英文的真相 + 强制中文补丁

**真相**：hermes dashboard 的语言**只读浏览器 localStorage**（key `hermes-locale`），
**不读 config.yaml**（`display.language` 只管 CLI 静态消息）。无存储时硬编码英文：
```js
function getInitialLocale() {
  const stored = localStorage.getItem("hermes-locale");
  if (stored && isLocale(stored)) return stored;
  return "en";   // ← 兜底硬编码
}
```

**强制中文补丁**（改 pip 包内构建产物）：
```bash
JS=$(ls /opt/hermes-venv/lib/python3.11/site-packages/hermes_cli/web_dist/assets/index-*.js)
# 把 minified 的  catch{}return`en`}  改成  catch{}return`zh`}
# 注意: 用引号包住 heredoc 写补丁脚本，反引号会被 shell 当命令执行!
```
localStorage 有值时仍优先（用户在 UI 切换过就尊重用户选择）。改完重启仪表盘生效。
⚠️ APK WebView 可能缓存旧 JS → 若打开还是英文，清掉 Hermes助手 的应用缓存再开。
