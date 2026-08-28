#!/usr/bin/env python3
"""hermes-bridge: 把 Hermes Agent 的问答能力包装成 OpenAI 兼容 HTTP 接口。"""
import argparse
import os
import subprocess

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

VENV_BIN = "/opt/hermes-venv/bin"
HERMES = os.path.join(VENV_BIN, "hermes")
HOME = "/root"

app = FastAPI(title="hermes-bridge", version="1.0")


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


@app.get("/health")
def health():
    return {"status": "ok", "hermes": HERMES, "exists": os.path.exists(HERMES)}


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

    result = run_hermes(prompt)

    choice = {
        "index": 0,
        "message": {"role": "assistant", "content": result["text"]},
        "finish_reason": "stop",
    }
    return {
        "id": "chatcmpl-hermes-bridge",
        "object": "chat.completion",
        "model": body.get("model", "hermes"),
        "choices": [choice],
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
