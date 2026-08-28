#!/usr/bin/env python3
"""hermes-bridge: 把 Hermes Agent 的问答能力包装成 OpenAI 兼容 HTTP 接口。

支持:
- POST /v1/chat/completions  (普通 JSON)
- POST /v1/chat/completions  (stream=true, SSE 流式——NextChat 等前端默认流式)
- GET  /health
"""
import argparse
import json
import os
import subprocess

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

VENV_BIN = "/opt/hermes-venv/bin"
HERMES = os.path.join(VENV_BIN, "hermes")
HOME = "/root"

app = FastAPI(title="hermes-bridge", version="1.1")


def run_hermes(prompt: str, timeout: int = 600) -> dict:
    env = dict(os.environ)
    env["PATH"] = f"{VENV_BIN}:" + env.get("PATH", "/usr/bin:/bin")
    env["HOME"] = HOME
    env["TERM"] = "dumb"
    env["NO_COLOR"] = "1"
    try:
        proc = subprocess.run(
            [HERMES, "--cli", "-z", prompt],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        text = out or err
        if not text:
            text = f"(hermes 退出码 {proc.returncode}，无输出)"
        return {"ok": True, "text": text}
    except subprocess.TimeoutExpired:
        return {"ok": False, "text": f"hermes 回答超时（>{timeout}s）"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "text": f"桥接错误: {e}"}




@app.get("/v1/models")
def list_models():
    """模型列表 (供 NextChat 等前端拉取)"""
    return {
        "object": "list",
        "data": [
            {"id": "deepseek-v4-flash-0731", "object": "model", "owned_by": "aiaaa"},
            {"id": "deepseek-v4-pro-0813", "object": "model", "owned_by": "aiaaa"},
        ],
    }

@app.get("/health")
def health():
    return {"status": "ok", "hermes": HERMES, "exists": os.path.exists(HERMES)}


def _build_choice(text: str) -> dict:
    return {
        "index": 0,
        "message": {"role": "assistant", "content": text},
        "finish_reason": "stop",
    }


def _sse(data: dict) -> bytes:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")


def _stream_response(text: str, model: str) -> StreamingResponse:
    def gen():
        # 第一条: 角色 + 完整内容 (单块直出)
        yield _sse({
            "id": "chatcmpl-hermes-bridge",
            "object": "chat.completion.chunk",
            "model": model,
            "choices": [{"index": 0, "delta": {"role": "assistant", "content": text}, "finish_reason": None}],
        })
        # 第二条: 结束标记
        yield _sse({
            "id": "chatcmpl-hermes-bridge",
            "object": "chat.completion.chunk",
            "model": model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        })
        yield b"data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "invalid json"})

    messages = body.get("messages") or []
    prompt = ""
    for m in reversed(messages):
        if m.get("role") in ("user", "system") and str(m.get("content", "")).strip():
            prompt = str(m["content"])
            break
    if not prompt:
        return JSONResponse(status_code=400, content={"error": "no user message"})

    model = body.get("model", "hermes")
    result = run_hermes(prompt)

    if body.get("stream"):
        return _stream_response(result["text"], model)

    return {
        "id": "chatcmpl-hermes-bridge",
        "object": "chat.completion",
        "model": model,
        "choices": [_build_choice(result["text"])],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args()
    import uvicorn

    print(f"hermes-bridge listening on {args.host}:{args.port} (hermes={HERMES})", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
