import os
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Point database & sandbox to a temporary directory BEFORE importing app modules
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR.name) / 'test_skydiving.db'}"
os.environ["SANDBOX_DIR"] = str(Path(_TMP_DIR.name) / "sandbox")
os.environ["SEED_DEFAULT_USER"] = "true"
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["GROQ_API_KEY"] = ""
os.environ["AI_API_KEY"] = ""

from app.main import app  # noqa: E402
from app.orchestrator.manu_graph import detect_sensitive_intent, select_agents_for_prompt  # noqa: E402
from app.security.sandbox import execute_sandboxed_python, resolve_sandbox_path  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def auth_headers(client):
    resp = client.post(
        "/api/auth/login",
        json={"email": "pilot@skydiving.ai", "password": "SkydivingOS!2026"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_swagger(client):
    h = client.get("/api/health")
    assert h.status_code == 200
    data = h.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert client.get("/openapi.json").status_code == 200


def test_authentication_flow(client):
    # Unauthenticated request denied
    assert client.get("/api/auth/me").status_code == 401

    # Wrong password rejected
    bad = client.post("/api/auth/login", json={"email": "pilot@skydiving.ai", "password": "wrongpassword"})
    assert bad.status_code == 401

    # Register new user
    reg = client.post(
        "/api/auth/register",
        json={"email": "tester@skydiving.ai", "username": "Tester", "password": "StrongPassword!1"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    # Duplicate register rejected
    dup = client.post(
        "/api/auth/register",
        json={"email": "tester@skydiving.ai", "username": "Tester", "password": "StrongPassword!1"},
    )
    assert dup.status_code == 409

    # Profile check succeeds
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "tester@skydiving.ai"


def test_agents_seeded_and_controls(client, auth_headers):
    resp = client.get("/api/agents", headers=auth_headers)
    assert resp.status_code == 200
    agents = resp.json()
    codes = {a["code"] for a in agents}
    assert codes == {
        "MANU", "ATLAS", "NEXUS", "ORACLE", "ECHO",
        "HUNTER", "CORTEX", "PULSE", "SENTINEL", "NOVA",
    }

    # MANU cannot be disabled
    bad = client.patch("/api/agents/MANU", json={"is_enabled": False}, headers=auth_headers)
    assert bad.status_code == 400

    # Specialist can be toggled off and back on
    off = client.patch("/api/agents/HUNTER", json={"is_enabled": False}, headers=auth_headers)
    assert off.status_code == 200
    assert off.json()["is_enabled"] is False
    on = client.patch("/api/agents/HUNTER", json={"is_enabled": True}, headers=auth_headers)
    assert on.status_code == 200
    assert on.json()["is_enabled"] is True


def test_agent_routing_and_parallel_selection():
    enabled = ["MANU", "ATLAS", "NEXUS", "ORACLE", "ECHO", "HUNTER", "CORTEX", "PULSE", "SENTINEL", "NOVA"]
    assert "NEXUS" in select_agents_for_prompt("Debug this Python FastAPI error", enabled)
    assert "ORACLE" in select_agents_for_prompt("Write a SQL query and Excel DAX formula for revenue", enabled)
    assert "ATLAS" in select_agents_for_prompt("Research the latest web sources on battery tech", enabled)
    assert "ECHO" in select_agents_for_prompt("Draft a reply email to the hiring manager", enabled)
    assert "HUNTER" in select_agents_for_prompt("Analyze this job vacancy and tailor my resume", enabled)
    assert "PULSE" in select_agents_for_prompt("Schedule a recurring reminder every morning at 9am", enabled)
    assert detect_sensitive_intent("Please send an email to boss@company.com") is not None
    assert detect_sensitive_intent("Delete all stored memories now") is not None
    assert detect_sensitive_intent("What is the average of 10, 20, 30?") is None


def test_security_sandbox_blocks_escape_and_imports():
    with pytest.raises(ValueError):
        resolve_sandbox_path("../../etc/passwd")

    with pytest.raises(ValueError):
        execute_sandboxed_python("import os; result = os.listdir('.')")

    with pytest.raises(ValueError):
        execute_sandboxed_python("result = open('/etc/passwd').read()")

    ok = execute_sandboxed_python("result = sum(i * i for i in range(1, 5))")
    assert ok["result"] == "30"


def test_mcp_honest_status_and_tool_execution(client, auth_headers):
    servers = client.get("/api/mcp/servers", headers=auth_headers).json()
    by_slug = {s["slug"]: s for s in servers}

    # Built-ins are connected; unconfigured external services are NEVER faked as connected
    assert by_slug["filesystem"]["status"] == "connected"
    assert by_slug["python_tools"]["status"] == "connected"
    assert by_slug["github"]["status"] == "unconfigured"
    assert by_slug["gmail"]["status"] == "unconfigured"
    assert by_slug["google_calendar"]["status"] == "unconfigured"
    assert by_slug["postgresql"]["status"] == "unconfigured"

    # Write & read inside sandbox
    fs_id = by_slug["filesystem"]["id"]
    w = client.post(
        f"/api/mcp/servers/{fs_id}/execute",
        json={"tool_name": "fs_write_file", "args": {"path": "note.txt", "content": "hello manu"}},
        headers=auth_headers,
    )
    assert w.status_code == 200
    assert w.json()["status"] == "succeeded"

    r = client.post(
        f"/api/mcp/servers/{fs_id}/execute",
        json={"tool_name": "fs_read_file", "args": {"path": "note.txt"}},
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert r.json()["output_result"]["content"] == "hello manu"

    # Path traversal rejected
    esc = client.post(
        f"/api/mcp/servers/{fs_id}/execute",
        json={"tool_name": "fs_read_file", "args": {"path": "../../etc/hosts"}},
        headers=auth_headers,
    )
    assert esc.status_code == 200
    assert esc.json()["status"] == "failed"

    # Sensitive delete requires SENTINEL approval
    d = client.post(
        f"/api/mcp/servers/{fs_id}/execute",
        json={"tool_name": "fs_delete_file", "args": {"path": "note.txt"}},
        headers=auth_headers,
    )
    assert d.status_code == 200
    assert d.json()["status"] == "awaiting_approval"
    assert d.json()["requires_approval"] is True

    # Missing required arg fails validation cleanly
    py_id = by_slug["python_tools"]["id"]
    bad = client.post(
        f"/api/mcp/servers/{py_id}/execute",
        json={"tool_name": "python_eval", "args": {}},
        headers=auth_headers,
    )
    assert bad.status_code == 200
    assert bad.json()["status"] == "failed"


def test_memory_crud_and_search(client, auth_headers):
    created = client.post(
        "/api/memories",
        json={
            "memory_type": "long_term",
            "title": "Preferred Stack",
            "content": "User prefers FastAPI with React and TypeScript.",
            "tags": ["stack", "dev"],
            "importance": 5,
            "is_pinned": True,
        },
        headers=auth_headers,
    )
    assert created.status_code == 201
    mem_id = created.json()["id"]

    found = client.get("/api/memories?search=FastAPI", headers=auth_headers).json()
    assert any(m["id"] == mem_id for m in found)

    updated = client.patch(
        f"/api/memories/{mem_id}",
        json={"title": "Preferred Full Stack"},
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Preferred Full Stack"

    stats = client.get("/api/memories/stats", headers=auth_headers).json()
    assert stats["total"] >= 1

    deleted = client.delete(f"/api/memories/{mem_id}", headers=auth_headers)
    assert deleted.status_code == 200


def test_chat_orchestration_and_approval_gate(client, auth_headers):
    # Safe sandbox listing & stats via MANU
    res = client.post(
        "/api/chat",
        json={"message": "Calculate the average statistics for 10, 20, 30, 40"},
        headers=auth_headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["requires_approval"] is False
    tools_run = body["assistant_message"]["tool_calls"]
    assert any(t["tool"] == "stats_summary" and t["status"] == "succeeded" for t in tools_run)

    # Sensitive request gated by SENTINEL
    gated = client.post(
        "/api/chat",
        json={"message": "Send an email to investor@example.com with Q4 update"},
        headers=auth_headers,
    )
    assert gated.status_code == 200
    g_body = gated.json()
    assert g_body["requires_approval"] is True
    approval_id = g_body["approval_id"]
    assert approval_id is not None

    # Reject the approval
    dec = client.post(
        f"/api/approvals/{approval_id}/decide",
        json={"decision": "rejected", "note": "Testing rejection"},
        headers=auth_headers,
    )
    assert dec.status_code == 200
    assert dec.json()["approval"]["status"] == "rejected"


def test_automation_crud_and_trigger(client, auth_headers):
    created = client.post(
        "/api/automations",
        json={
            "name": "Daily Status Check",
            "automation_type": "recurring",
            "target_agent": "PULSE",
            "action_prompt": "Summarize open tasks",
            "schedule_cron": "0 8 * * *",
            "notify_on_complete": True,
        },
        headers=auth_headers,
    )
    assert created.status_code == 201
    auto_id = created.json()["id"]

    run_res = client.post(f"/api/automations/{auto_id}/run", headers=auth_headers)
    assert run_res.status_code == 200
    assert run_res.json()["run_count"] == 1
    assert run_res.json()["last_status"] == "success"

    assert client.delete(f"/api/automations/{auto_id}", headers=auth_headers).status_code == 200


def test_dashboard_and_metrics(client, auth_headers):
    dash = client.get("/api/dashboard", headers=auth_headers)
    assert dash.status_code == 200
    assert dash.json()["agents_summary"]["total"] == 10
    metrics = client.get("/api/metrics", headers=auth_headers)
    assert metrics.status_code == 200
    assert "system" in metrics.json()


def test_project_export_zip(client, auth_headers):
    import io
    import zipfile
    resp = client.get("/api/export/project", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
        names = zf.namelist()
        assert "skydiving-ai/README.md" in names
        assert "skydiving-ai/backend/app/main.py" in names
        assert "skydiving-ai/backend/.env.example" in names
        assert not any(n.endswith("/.env") for n in names)


def test_voice_status_and_validation(client, auth_headers):
    # Requires auth
    assert client.get("/api/voice/status").status_code == 401
    st = client.get("/api/voice/status", headers=auth_headers)
    assert st.status_code == 200
    data = st.json()
    assert data["stores_audio"] is False
    assert data["websocket_path"] == "/api/voice/ws"

    # Rejects unsupported audio extension (when server key configured or checks auth)
    assert client.post("/api/voice/transcribe").status_code == 401
    if data["server_stt_available"]:
        bad = client.post(
            "/api/voice/transcribe",
            files={"file": ("virus.exe", b"not-audio", "application/octet-stream")},
            headers=auth_headers,
        )
        assert bad.status_code == 400
        empty = client.post(
            "/api/voice/transcribe",
            files={"file": ("empty.webm", b"", "audio/webm")},
            headers=auth_headers,
        )
        assert empty.status_code == 400


def test_voice_websocket_flow(client, auth_headers):
    from starlette.websockets import WebSocketDisconnect
    # Unauthenticated WebSocket rejected with 4401
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/voice/ws"):
            pass
    assert exc_info.value.code == 4401

    token = auth_headers["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/api/voice/ws?token={token}") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "connected"
        assert hello["orchestrator"] == "MANU"

        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"

        ws.send_json({"type": "command", "text": "List files in sandbox"})
        events = []
        for _ in range(10):
            ev = ws.receive_json()
            events.append(ev)
            if ev["type"] == "response":
                break
        types = [e["type"] for e in events]
        assert "state" in types
        assert "routing" in types
        assert "response" in types
        final = next(e for e in events if e["type"] == "response")
        assert isinstance(final["speech_text"], str) and len(final["speech_text"]) > 0


def test_ai_keys_crud_and_encryption(client, auth_headers):
    from app.database.session import SessionLocal
    from app.models.entities import AIKey

    # Unauthenticated blocked
    assert client.get("/api/ai-keys").status_code == 401

    # Presets available
    presets = client.get("/api/ai-keys/providers", headers=auth_headers)
    assert presets.status_code == 200
    assert any(p["id"] == "groq" for p in presets.json()["providers"])

    # Add two keys
    secret_a = "gsk_TESTSECRETPRIMARY_1111AAAA"
    secret_b = "sk-TESTSECRETBACKUP_2222BBBB"
    k1 = client.post(
        "/api/ai-keys",
        json={
            "label": "Groq Test Primary",
            "provider": "groq",
            "base_url": "https://api.groq.com/openai/v1",
            "api_key": secret_a,
            "priority": 1,
            "is_default": True,
        },
        headers=auth_headers,
    )
    assert k1.status_code == 201
    assert secret_a not in k1.text
    assert k1.json()["key_masked"].endswith("AAAA")
    k1_id = k1.json()["id"]

    k2 = client.post(
        "/api/ai-keys",
        json={
            "label": "OpenAI Test Backup",
            "provider": "openai",
            "base_url": "https://api.openai.com/v1",
            "api_key": secret_b,
            "priority": 2,
            "is_default": False,
        },
        headers=auth_headers,
    )
    assert k2.status_code == 201
    assert secret_b not in k2.text
    k2_id = k2.json()["id"]

    # Confirm DB stores encrypted ciphertext, NOT plaintext
    db = SessionLocal()
    try:
        row = db.query(AIKey).filter(AIKey.id == k1_id).first()
        assert row is not None and secret_a not in row.encrypted_key
    finally:
        db.close()

    # List never reveals secrets
    listing = client.get("/api/ai-keys", headers=auth_headers)
    assert listing.status_code == 200
    assert secret_a not in listing.text and secret_b not in listing.text
    assert len(listing.json()["keys"]) >= 2

    # Promote backup to default
    promoted = client.post(f"/api/ai-keys/{k2_id}/set-default", headers=auth_headers)
    assert promoted.status_code == 200
    assert promoted.json()["is_default"] is True

    # Cleanup
    assert client.delete(f"/api/ai-keys/{k1_id}", headers=auth_headers).status_code == 200
    assert client.delete(f"/api/ai-keys/{k2_id}", headers=auth_headers).status_code == 200


@pytest.mark.asyncio
async def test_ai_provider_automatic_failover(client, auth_headers, monkeypatch):
    import httpx
    from app.database.session import SessionLocal
    from app.models.entities import AIKey, User
    from app.services.ai_provider import ai_provider

    r1 = client.post(
        "/api/ai-keys",
        json={
            "label": "Failover Primary 429",
            "provider": "groq",
            "base_url": "https://mock1.local/v1",
            "api_key": "gsk_MOCK_PRIMARY_KEY_1111",
            "default_model": "model-a",
            "priority": 1,
            "is_default": True,
        },
        headers=auth_headers,
    ).json()
    r2 = client.post(
        "/api/ai-keys",
        json={
            "label": "Failover Backup 200",
            "provider": "groq",
            "base_url": "https://mock2.local/v1",
            "api_key": "gsk_MOCK_BACKUP_KEY_2222",
            "default_model": "model-b",
            "priority": 2,
            "is_default": False,
        },
        headers=auth_headers,
    ).json()

    async def fake_post(self, url, headers=None, json=None):
        if "mock1.local" in str(url):
            return httpx.Response(429, text="rate limit reached", request=httpx.Request("POST", url))
        return httpx.Response(
            200,
            json={
                "model": "model-b",
                "choices": [{"message": {"content": "BACKUP_OK"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2},
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "pilot@skydiving.ai").first()
        reply, meta = await ai_provider.chat_completion(
            [{"role": "user", "content": "ping"}],
            db=db,
            user_id=user.id,
        )
        assert reply == "BACKUP_OK"
        assert meta["failover_used"] is True
        assert meta["key_label"] == "Failover Backup 200"

        k1_row = db.query(AIKey).filter(AIKey.id == r1["id"]).first()
        k2_row = db.query(AIKey).filter(AIKey.id == r2["id"]).first()
        assert k1_row.last_status == "rate_limited"
        assert k2_row.last_status == "healthy"
        assert k2_row.usage_count == 1
    finally:
        db.close()

    client.delete(f"/api/ai-keys/{r1['id']}", headers=auth_headers)
    client.delete(f"/api/ai-keys/{r2['id']}", headers=auth_headers)


def test_training_studio_and_jsonl_export(client, auth_headers):
    assert client.get("/api/training/present-context").status_code == 401
    ctx = client.get("/api/training/present-context", headers=auth_headers)
    assert ctx.status_code == 200
    assert "date_label" in ctx.json() and "ist" in ctx.json()

    ing = client.post(
        "/api/training/ingest",
        json={
            "title": "Current Launch Target",
            "content": "SKYDIVING AI v1.0 is live with MANU orchestrator and 10 agents as of December 29, 2026.",
            "tags": ["release", "2026"],
            "pin": True,
            "also_create_training_pair": True,
        },
        headers=auth_headers,
    )
    assert ing.status_code == 201
    mem_id = ing.json()["memory_id"]
    ex_id = ing.json()["training_example_id"]
    assert ex_id is not None

    # JSONL export returns valid JSON lines
    exp = client.get("/api/training/export-jsonl", headers=auth_headers)
    assert exp.status_code == 200
    assert "jsonl" in exp.headers["content-type"]
    lines = [ln for ln in exp.text.strip().splitlines() if ln]
    assert len(lines) >= 1
    import json
    parsed = json.loads(lines[0])
    assert "messages" in parsed and len(parsed["messages"]) == 3

    # Cleanup
    assert client.delete(f"/api/training/examples/{ex_id}", headers=auth_headers).status_code == 200
    assert client.delete(f"/api/memories/{mem_id}", headers=auth_headers).status_code == 200




