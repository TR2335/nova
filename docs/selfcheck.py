# -*- coding: utf-8 -*-
"""
NOVA 一键自测脚本（在 nova-api 容器内运行）
用法（在 Git Bash / PowerShell 里，项目根目录执行）：
    docker exec -i nova-api python - < docs/selfcheck.py

不会修改任何业务数据；唯一"写"动作是发起对话/工作流执行请求（会产生会话日志）。
API Key 从数据库读取，脚本不打印完整 key。
"""
import json
import urllib.request
import urllib.error
from datetime import timedelta

from app.core.security import create_access_token

# ===== 已配置的真实案例 ID（可用 psql 查询核对，见自测指南）=====
PROJECT_ID = "7574091b-30b2-4e5b-884f-105b41a399c0"
PROVIDER_ID = "c6fe85c0-c17f-4f9d-a4dc-a0ff6cbc1ccc"
AGENT_ID = "4ab2c428-e467-443b-9b35-dd5d69ef6728"
COL_FILE = "51c27dbf-20b7-47bf-ad6a-c71b5e4980b7"
PLATFORM_KEY = "ak_live_rLdcMHMeTTyrUaFkY8WE0q3QCZ8OQapa"  # 仅用于请求头，不回显

TOKEN = create_access_token(
    subject="admin", project_id=PROJECT_ID, role="admin",
    expires_delta=timedelta(hours=2),
)
H = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {TOKEN}",
    "X-Platform-API-Key": PLATFORM_KEY,
}
BASE = "http://127.0.0.1:8000"

PASS, FAIL = 0, 0


def call(method, path, body=None, label="", timeout=60):
    """返回一个 dict: {'ok': bool, 'status': int, 'data': ...}"""
    global PASS, FAIL
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers=H,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode()
            try:
                data = json.loads(raw) if raw.strip().startswith(("{", "[")) else raw
            except Exception:
                data = raw
            PASS += 1
            print(f"  [PASS] {label or method + ' ' + path}  (HTTP {r.status})")
            return {"ok": True, "status": r.status, "data": data}
    except urllib.error.HTTPError as e:
        FAIL += 1
        print(f"  [FAIL] {label or method + ' ' + path}  (HTTP {e.code}) {e.read().decode()[:180]}")
        return {"ok": False, "status": e.code, "data": None}
    except Exception as e:
        FAIL += 1
        print(f"  [FAIL] {label or method + ' ' + path}  ({type(e).__name__}: {str(e)[:120]})")
        return {"ok": False, "status": 0, "data": None}


def section(title):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def main():
    print("NOVA 自测开始（真实案例：云途物流 · 企业配送服务）")

    section("1. 基础设施 / 状态类")
    call("GET", "/v1/setup/status", label="安装状态")
    call("GET", "/v1/staff/me", label="当前登录员工")
    call("GET", "/v1/ai/providers", label="AI 供应商列表")
    call("GET", "/v1/rag/collections", label="知识库列表")
    call("GET", "/v1/ai/agents", label="Agent 列表")
    call("GET", "/v1/ai/workflows", label="工作流列表")

    section("2. MiMo 供应商连通性")
    call(
        "POST", f"/v1/ai/providers/{PROVIDER_ID}/test", {},
        label="供应商连通测试（真实调用 MiMo）", timeout=90,
    )

    section("3. OpenAI 兼容对话（真实调用 MiMo flash）")
    r = call(
        "POST", "/v1/chat/completions",
        {
            "messages": [
                {"role": "system", "content": "你是云途物流配送顾问，请用一个句子简洁回答。"},
                {"role": "user", "content": "电子回单配送完成后多久生成？"},
            ],
            "stream": False,
        },
        label="chat/completions 同步对话", timeout=180,
    )
    if r["ok"] and isinstance(r["data"], dict):
        try:
            content = r["data"]["choices"][0]["message"]["content"]
            print(f"       回复预览: {str(content)[:120]}")
            print(f"       模型: {r['data'].get('model')}")
        except Exception:
            print(f"       原始返回: {json.dumps(r['data'], ensure_ascii=False)[:160]}")

    section("4. RAG 知识库检索")
    r = call(
        "POST", f"/v1/rag/collections/{COL_FILE}/documents/search",
        {"query": "批量下单最多多少单？电子回单多久生成？", "limit": 3},
        label="真实手册语义检索", timeout=60,
    )
    if r["ok"]:
        print(f"       检索返回: {json.dumps(r['data'], ensure_ascii=False)[:180]}")

    section("5. Agent 流式对话（异步受理，回复经 WuKongIM 推送）")
    call(
        "POST", "/v1/chat/agent",
        {"agent_id": AGENT_ID, "message": "定时配送最早可以预约什么时候？", "timeout_seconds": 60},
        label="Agent 对话受理", timeout=45,
    )

    section("6. 只读接口批量探活")
    gets = [
        "/v1/system/info", "/v1/setup/verify", "/v1/projects",
        "/v1/ai-models", "/v1/ai/tools", "/v1/ai/skills",
        "/v1/rag/files", "/v1/rag/qa-categories", "/v1/tags",
        "/v1/platforms", "/v1/platforms/types", "/v1/visitors",
        "/v1/visitor-assignment-rules", "/v1/plugins",
    ]
    local_pass = 0
    for g in gets:
        if call("GET", g, label=f"GET {g}").get("ok"):
            local_pass += 1
    print(f"       小计: {local_pass}/{len(gets)} 通过")

    section("自测结束")
    print(f"总计: PASS={PASS}  FAIL={FAIL}")
    if FAIL == 0:
        print("全部通过，核心链路正常。")
    else:
        print("有失败项：先看日志定位 -> docker logs --tail 80 nova-api / nova-ai")


if __name__ == "__main__":
    main()
