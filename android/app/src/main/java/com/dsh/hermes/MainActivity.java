package com.dsh.hermes;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Hermes 助手 — 官方 Web 仪表盘容器
 * 打开时: 检查后端(9119) → 未运行则通过 Termux RUN_COMMAND 自动启动 → WebView 加载仪表盘
 */
public class MainActivity extends Activity {

    private static final String DASH_URL = "http://127.0.0.1:9119";
    private static final String STATUS_URL = DASH_URL + "/api/status";
    private static final String DISTRO = "ubuntu";          // proot-distro 发行版名
    private static final int START_WAIT_MS = 30000;         // 等待后端启动上限
    private static final int POLL_INTERVAL_MS = 2000;

    private final Handler main = new Handler(Looper.getMainLooper());
    private WebView webView;
    private TextView statusText;
    private Button retryBtn;
    private LinearLayout statusBar;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        setContentView(buildUi());
        checkAndStart();
    }

    // ================= UI =================

    private View buildUi() {
        float dp = getResources().getDisplayMetrics().density;
        int pad = (int) (10 * dp);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        // 状态栏
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setPadding(pad, pad, pad, pad);
        bar.setBackgroundColor(Color.parseColor("#ECEFF1"));
        statusText = new TextView(this);
        statusText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        statusText.setGravity(Gravity.CENTER_VERTICAL);
        bar.addView(statusText, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        retryBtn = new Button(this);
        retryBtn.setText("重试");
        retryBtn.setVisibility(View.GONE);
        retryBtn.setOnClickListener(v -> checkAndStart());
        bar.addView(retryBtn);
        statusBar = bar;
        root.addView(bar);

        // 仪表盘
        webView = createWebView();
        root.addView(webView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        return root;
    }

    @SuppressLint("SetJavaScriptEnabled")
    private WebView createWebView() {
        WebView wv = new WebView(this);
        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        wv.setWebViewClient(new WebViewClient());
        wv.setVisibility(View.GONE);
        return wv;
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    // ================= 后端检查 / 启动 =================

    private void checkAndStart() {
        retryBtn.setVisibility(View.GONE);
        setStatus("正在检查后端服务…", "#616161");
        new Thread(() -> {
            if (isBackendUp()) {
                main.post(() -> {
                    setStatus("后端在线 ✓", "#2E7D32");
                    loadDashboard();
                });
            } else {
                main.post(this::tryStartBackend);
            }
        }).start();
    }

    private boolean isBackendUp() {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(STATUS_URL).openConnection();
            c.setConnectTimeout(3000);
            c.setReadTimeout(3000);
            return c.getResponseCode() == 200;
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private void tryStartBackend() {
        setStatus("后端未运行，尝试自动启动…", "#F57C00");
        if (!sendTermuxStart()) return;

        setStatus("等待后端启动…", "#F57C00");
        new Thread(() -> {
            long deadline = System.currentTimeMillis() + START_WAIT_MS;
            while (System.currentTimeMillis() < deadline) {
                if (isBackendUp()) {
                    main.post(() -> {
                        setStatus("后端已启动 ✓", "#2E7D32");
                        loadDashboard();
                    });
                    return;
                }
                try {
                    Thread.sleep(POLL_INTERVAL_MS);
                } catch (InterruptedException e) {
                    return;
                }
            }
            main.post(this::showManualHint);
        }).start();
    }

    /** 通过 Termux RUN_COMMAND 启动 proot 里的服务（proot 会话用 sleep infinity 保持存活） */
    private boolean sendTermuxStart() {
        try {
            getPackageManager().getPackageInfo("com.termux", 0);
        } catch (Exception e) {
            setStatus("未检测到 Termux，无法自动启动", "#C62828");
            showManualHint();
            return false;
        }
        try {
            Intent i = new Intent("com.termux.RUN_COMMAND");
            i.setClassName("com.termux", "com.termux.app.RunCommandService");
            i.putExtra("com.termux.RUN_COMMAND_PATH",
                    "/data/data/com.termux/files/usr/bin/proot-distro");
            i.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", new String[]{
                    "login", DISTRO, "--", "bash", "-c",
                    "/opt/start-hermes.sh start; sleep infinity"
            });
            i.putExtra("com.termux.RUN_COMMAND_WORKDIR",
                    "/data/data/com.termux/files/home");
            i.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
            startService(i);
            return true;
        } catch (SecurityException e) {
            setStatus("Termux 未允许外部应用启动", "#C62828");
            showManualHint();
            return false;
        } catch (Exception e) {
            setStatus("自动启动失败: " + e.getClass().getSimpleName(), "#C62828");
            showManualHint();
            return false;
        }
    }

    private void showManualHint() {
        setStatus("后端未启动 — proot 里运行 /opt/start-hermes.sh start", "#C62828");
        retryBtn.setVisibility(View.VISIBLE);
        Toast.makeText(this, "也可在 Termux 设置里开启「允许外部应用」后点重试",
                Toast.LENGTH_LONG).show();
    }

    private void loadDashboard() {
        // 加载成功 → 隐藏顶部状态条，仪表盘全屏显示
        if (statusBar != null) statusBar.setVisibility(View.GONE);
        retryBtn.setVisibility(View.GONE);
        webView.setVisibility(View.VISIBLE);
        webView.loadUrl(DASH_URL);
    }

    private void setStatus(String text, String color) {
        statusText.setText(text);
        statusText.setTextColor(Color.parseColor(color));
    }
}
