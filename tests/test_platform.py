"""Platform integration with a fresh DB, separate sessions, and a closed fake model transport."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
import sys

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
PASSWORD = "test-only-pass"
FAKE_KEY = "offline-test-credential"


def reply(content='{"accepted": true}', *, end="stop", tokens=17):
    return httpx.Response(200, json={
        "choices": [{"finish_reason": end, "message": {"content": content}}],
        "usage": {"total_tokens": tokens},
    })


@pytest.fixture
def lab(tmp_path, monkeypatch):
    dbfile = tmp_path / "platform.sqlite"
    monkeypatch.setenv("STUDIO_DB", str(dbfile))
    # Exercise the real provider gate, but no real keys, model or network.
    monkeypatch.setenv("STUDIO_OFFLINE_RULES", "0")
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    monkeypatch.setenv("STUDIO_GLOBAL_DAILY_CALLS", "120")
    monkeypatch.setenv("STUDIO_CLOUD_ORGS", "")
    import app
    import core
    import providers
    monkeypatch.setattr(core, "DB", dbfile)
    monkeypatch.setattr(core, "MODEL", tmp_path / "unused-model")
    monkeypatch.setattr(core, "_generate", lambda *a, **k: pytest.fail("Unexpected inference"))
    monkeypatch.setattr(app, "voice_dir", lambda: None)
    monkeypatch.setattr(providers, "_key", lambda: FAKE_KEY)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request",
                        lambda *a, **k: pytest.fail("Network transport is forbidden in these tests"))
    state = SimpleNamespace(calls=[], response=reply(), core=core, providers=providers)

    def fake_post(url, **options):
        assert url == providers.URL
        assert options["headers"]["Authorization"] == "Bearer " + FAKE_KEY
        assert options["follow_redirects"] is False
        state.calls.append(options["json"])
        if isinstance(state.response, Exception):
            raise state.response
        return state.response

    monkeypatch.setattr(providers.httpx, "post", fake_post)
    with ExitStack() as stack:
        def browser(username=None):
            c = stack.enter_context(TestClient(app.app))
            if username:
                post(c, "register", org="虚构企业" + username, name="带教师傅",
                     username=username, password=PASSWORD)
            return c
        state.open = browser
        yield state


def post(c, path, code=200, **payload):
    result = c.post("/api/" + path, json=payload)
    assert result.status_code == code, (path, result.text)
    return result.json()


def get(c, path, code=200):
    result = c.get("/api/" + path)
    assert result.status_code == code, (path, result.text)
    return result.json()


def entry(title="区域分布", body="工具间位于东侧走廊。", **kw):
    return dict(title=title, body=body, **kw)


def add(c, *records):
    return post(c, "intake", entries=records or [entry()])["items"]


def source(c):
    item = add(c)[0]
    assert item["status"] == "active"
    return item["id"]


def authorize(c, *ids, scope="all", quota=30, code=200):
    return post(c, "ai", code, scope=scope, quota=quota, consent=True, allowed=ids)


def infer(lab, u, ids, purpose="ask", text="示例内容"):
    return lab.core.ai_json(u, "教学示范", {"text": text}, purpose=purpose, source_ids=ids)


def invite(mgr, learner):
    uid = post(mgr, "members", name="虚构学员", job="新员工", username="learner", password=PASSWORD)["id"]
    post(learner, "login", username="learner", password=PASSWORD)
    return uid


def test_normalized_dedup_across_uploads_and_review_states(lab):
    a, b = lab.open("alpha"), lab.open("beta")
    original = entry("工作区", "工作台 Ａ 在左侧。", filename="C:\\source\\工作区.txt")
    again = entry("另一名称", "工作台A\n在左侧。")
    partial = entry("扫描缺页", "资料存放在南区。", partial=True)
    items = add(a, original, again, partial, dict(partial, title="不同标题"))
    assert [i["status"] for i in items] == ["active", "duplicate", "pending", "duplicate"]
    assert items[0]["id"] == items[1]["id"] and items[2]["id"] == items[3]["id"]
    assert add(a, again)[0]["status"] == "duplicate"
    rows = {r["id"]: r for r in get(a, "knowledge")}
    assert len(rows) == 2 and rows[items[0]["id"]]["filename"] == "工作区.txt"
    assert "部分内容" in rows[items[2]["id"]]["reason"]
    assert add(b, again)[0]["status"] == "active"
    assert add(a, dict(again, job="新员工"))[0]["status"] == "active"
    post(a, f"knowledge/{items[2]['id']}/review", action="reject")
    assert add(a, partial)[0]["status"] == "pending"
    assert not lab.calls


def test_intake_is_atomic_and_job_scoped(lab):
    a, b, learner = lab.open("org_a"), lab.open("org_b"), lab.open()
    post(b, "jobs", job="其他企业岗位", modes=["chat"])
    post(a, "intake", 422, entries=[entry(), entry("内部", "只在另一家公司生效。", job="其他企业岗位")])
    assert get(a, "knowledge") == []
    post(a, "intake", 422, entries=[])
    post(a, "intake", 422, entries=[entry()] * 51)
    post(a, "intake", 422, entries=[entry(), entry("空白", "    ")])
    assert get(a, "knowledge") == []
    post(learner, "intake", 401, entries=[entry()])
    invite(a, learner)
    post(learner, "intake", 403, entries=[entry()])
    assert get(a, "knowledge") == []


def test_default_demo_and_missing_consent_never_send(lab, monkeypatch):
    a, demo = lab.open("default_mgr"), lab.open()
    rid = source(a)
    assert get(a, "me")["cloud_scope"] == "local"
    assert get(a, "ai")["allowed"] == []
    assert post(a, "course/generate")["provider"] == "rules"
    post(a, "ai", 422, scope="all", allowed=[rid])
    post(a, "ai", 422, scope="course", allowed=[rid], consent=False)
    authorize(a, code=409)
    authorize(a, rid, code=422, quota=0)
    post(demo, "demo/universal")
    demo_id = get(demo, "knowledge")[0]["id"]
    authorize(demo, demo_id, code=403)
    assert post(demo, "course/generate")["provider"] == "rules"
    assert get(demo, "ai")["scope"] == "local"
    monkeypatch.setattr(lab.providers, "_key", lambda: "")
    authorize(a, rid, code=409)
    assert get(a, "ai")["scope"] == "local"
    assert not lab.calls


def test_policy_rechecks_tenant_account_role_active_version_and_revocation(lab):
    a, b, learner = lab.open("manager_a"), lab.open("manager_b"), lab.open()
    aid, bid = source(a), source(b)
    uid = invite(a, learner)
    post(a, "jobs", job="核价", modes=["chat"])
    hidden, pending = add(a, entry("库存区", "蓝色周转箱在东区。", job="核价"),
                          entry("缺失页面", "这份材料尚未提取完整。", partial=True))
    get(learner, "ai", 403)
    authorize(learner, aid, code=403)
    authorize(a, bid, code=409)
    authorize(a, pending["id"], code=409)
    authorize(a, aid, 999999, code=409)
    authorize(a, aid, hidden["id"])
    actor, staff = get(a, "me"), get(learner, "me")
    assert "cloud_allowed" not in staff and FAKE_KEY not in str(get(a, "ai"))
    assert infer(lab, actor, [bid]) is None
    assert infer(lab, staff, [aid], purpose="course") is None
    assert infer(lab, staff, [hidden["id"]]) is None
    assert infer(lab, dict(staff, role="manager", job="核价"), [hidden["id"]]) is None
    assert infer(lab, staff, [aid, hidden["id"]]) is None
    assert not lab.calls
    assert infer(lab, staff, [aid]) == {"accepted": True}
    post(a, f"members/{uid}/toggle")
    assert infer(lab, staff, [aid]) is None
    post(a, "settings", ai=False, review="smart")
    assert infer(lab, actor, [aid]) is None
    assert get(a, "ai")["scope"] == "local" and get(a, "ai")["allowed"] == []
    post(a, "settings", ai=True, review="smart")
    assert get(a, "me")["cloud_scope"] == "local"
    assert infer(lab, actor, [aid]) is None
    authorize(a, aid)
    actor = get(a, "me")
    new = post(a, f"knowledge/{aid}/edit", title="区域分布", body="工具间位于西侧走廊。")
    assert new["status"] == "active" and new["version"] == 2
    assert infer(lab, actor, [aid]) is None
    assert infer(lab, actor, [new["id"]]) is None
    authorize(a, aid, code=409)
    authorize(a, new["id"])
    assert infer(lab, actor, [new["id"]]) is None
    actor = get(a, "me")
    assert infer(lab, actor, [new["id"]]) == {"accepted": True}
    post(a, "ai", scope="local")
    assert infer(lab, actor, [new["id"]]) is None
    assert get(a, "ai")["usage"]["calls"] == len(lab.calls) == 2
    assert get(b, "ai")["usage"]["calls"] == 0


def test_course_only_consent_filters_local_sources_and_does_not_cover_coaching(lab):
    c = lab.open("course_only")
    allowed, local = add(c, entry(), entry("专用资料", "内部代号石榴只在本机处理。"))
    authorize(c, allowed["id"], scope="course")
    actor = get(c, "me")
    for purpose in ("ask", "coach", "practice", "unknown"):
        assert infer(lab, actor, [allowed["id"]], purpose=purpose) is None
    for ids in ([], [local["id"]], [allowed["id"], local["id"]]):
        assert infer(lab, actor, ids, purpose="course") is None
    assert not lab.calls
    plan = post(c, "course/generate")
    assert "石榴" in str(plan["units"])
    assert len(lab.calls) == 1
    messages = str(lab.calls[0]["messages"])
    assert "东侧走廊" in messages and "石榴" not in messages and "专用资料" not in messages


def test_single_remaining_call_is_reserved_atomically_and_redacted(lab):
    c = lab.open("quota")
    rid = source(c)
    authorize(c, rid, quota=1)
    actor = get(c, "me")
    def submit(_):
        return infer(lab, actor.copy(), [rid], text="合成邮件 trainee@example.invalid 及练习资料")
    with ThreadPoolExecutor(max_workers=6) as pool:
        answers = list(pool.map(submit, range(6)))
    assert answers.count({"accepted": True}) == len(lab.calls) == 1
    assert answers.count(None) == 5
    payload = str(lab.calls[0]["messages"])
    assert "trainee@example.invalid" not in payload and "已隐去" in payload
    assert get(c, "ai")["usage"] == dict(calls=1, tokens=17, errors=0)
    assert not infer(lab, actor, [rid])
    assert len(lab.calls) == 1


@pytest.mark.parametrize("bad", [
    httpx.ConnectTimeout("synthetic timeout"), httpx.Response(503),
    reply(end="length"), reply(content="incomplete json"), reply(content="[]"),
    httpx.Response(200, json={"choices": [None]}),
    httpx.Response(200, json={"usage": None}),
    httpx.Response(200, json=[]),
], ids=["timeout", "503", "truncated", "invalid_json", "wrong_shape", "invalid_choice",
        "invalid_usage", "invalid_response"])
def test_model_failure_falls_back_and_still_counts_toward_quota(lab, monkeypatch, bad):
    c = lab.open("fallback")
    rid = source(c)
    authorize(c, rid, quota=1)
    actor = get(c, "me")
    lab.response = bad
    monkeypatch.setattr(lab.core, "model_ready", lambda: True)
    monkeypatch.setattr(lab.core, "_generate", lambda *args: {"fallback": "synthetic"})
    assert infer(lab, actor, [rid]) == {"fallback": "synthetic"}
    assert actor["_provider"] == "qwen"
    monkeypatch.setattr(lab.core, "model_ready", lambda: False)
    assert infer(lab, actor, [rid]) is None
    assert get(c, "ai")["usage"]["errors"] == 1
    assert len(lab.calls) == 1


def test_account_header_stops_old_tab_reads_and_writes(lab):
    c, other = lab.open("tab_a"), lab.open("tab_b")
    first = get(c, "me")
    c.headers["X-Studio-Account"] = str(first["id"])
    assert get(c, "me")["org_id"] == first["org_id"]
    post(c, "login", username="tab_b", password=PASSWORD)
    get(c, "me", 401)
    get(c, "knowledge", 401)
    post(c, "intake", 401, entries=[entry()])
    post(c, "ai", 401, scope="local")
    assert get(other, "knowledge") == []
    c.headers["X-Studio-Account"] = str(get(other, "me")["id"])
    assert get(c, "me")["org_id"] != first["org_id"]
    assert source(c) > 0 and len(get(other, "knowledge")) == 1
    assert not lab.calls


def test_policy_and_scope_headers_reject_unseen_consent_changes(lab):
    a = lab.open("policy_version")
    rid = source(a)
    initial = get(a, "me")
    authorize(a, rid, scope="course")
    a.headers["X-Studio-Cloud-Scope"] = initial["cloud_scope"]
    post(a, "course/generate", 412)
    a.headers["X-Studio-Cloud-Scope"] = "course"
    a.headers["X-Studio-Policy"] = initial["policy_version"]
    post(a, "course/generate", 412)
    assert get(a, "course")["draft"] is None
    assert not lab.calls
    a.headers["X-Studio-Policy"] = get(a, "me")["policy_version"]
    post(a, "course/generate")
    assert len(lab.calls) == 1


def test_server_allowlist_and_daily_ceiling_apply_across_tenants(lab, monkeypatch):
    a, b = lab.open("allowed_a"), lab.open("allowed_b")
    aid, bid = source(a), source(b)
    monkeypatch.setenv("STUDIO_CLOUD_ORGS", str(get(a, "me")["org_id"]))
    authorize(a, aid)
    authorize(b, bid, code=403)
    monkeypatch.setenv("STUDIO_CLOUD_ORGS", str(get(b, "me")["org_id"]))
    authorize(b, bid)
    assert infer(lab, get(a, "me"), [aid]) is None
    assert not lab.calls
    monkeypatch.setenv("STUDIO_CLOUD_ORGS", "")
    monkeypatch.setenv("STUDIO_GLOBAL_DAILY_CALLS", "1")
    assert infer(lab, get(a, "me"), [aid]) == {"accepted": True}
    assert infer(lab, get(b, "me"), [bid]) is None
    assert get(b, "ai")["server_full"] and get(b, "ai")["usage"]["calls"] == 0
    assert len(lab.calls) == 1


def test_concurrent_reimport_yields_one_active_copy(lab):
    a, b = lab.open("import_manager"), lab.open()
    post(b, "login", username="import_manager", password=PASSWORD)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [x[0] for x in pool.map(add, (a, b))]
    assert {x["status"] for x in results} == {"active", "duplicate"}
    assert len({x["id"] for x in results}) == len(get(a, "knowledge")) == 1


def test_token_usage_is_bounded_before_sqlite_storage(lab):
    c = lab.open("usage_bounds")
    rid = source(c)
    authorize(c, rid)
    actor = get(c, "me")
    for count in (10**40, -300):
        lab.response = reply(tokens=count)
        assert infer(lab, actor, [rid]) == {"accepted": True}
    assert get(c, "ai")["usage"] == dict(calls=2, tokens=100_000_000, errors=0)
