"""Local studio acceptance tests with separate browser cookie jars and real auth."""
import sys
from contextlib import ExitStack
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
PASSWORD = "practice-only-2026"


@pytest.fixture
def browser(tmp_path, monkeypatch):
    db_path = tmp_path / "studio.sqlite3"
    monkeypatch.setenv("STUDIO_DB", str(db_path))
    monkeypatch.setenv("STUDIO_OFFLINE_RULES", "1")
    import app
    import core

    # Other modules can have imported core earlier in the same pytest process.
    monkeypatch.setattr(core, "DB", db_path)
    monkeypatch.setattr(app, "voice_dir", lambda: None)
    with ExitStack() as clients:
        def open_browser():
            return clients.enter_context(TestClient(app.app))
        yield open_browser


def get(c, path, status=200):
    r = c.get("/api/" + path)
    assert r.status_code == status, (path, r.text)
    return r.json()


def post(c, path, status=200, **data):
    r = c.post("/api/" + path, json=data)
    assert r.status_code == status, (path, r.text)
    return r.json()


def register(c, username="manager_a", review="smart", industry="hotel", status=200):
    post(c, "register", status, username=username, password=PASSWORD, name="林店长",
         org="测试店-" + username, job="前台", industry=industry, review=review)


def invite(c, username="learner_a", job="前台", status=200):
    return post(c, "members", status, username=username, password=PASSWORD,
                name="测试员工", job=job).get("id")


def login(c, username, password=PASSWORD, status=200):
    post(c, "login", status, username=username, password=password)


def add(c, title="设施指引", body="健身房在八楼，出电梯后右转。", job="前台"):
    return post(c, "knowledge", title=title, body=body, job=job)


def test_local_boot_public_assets_and_private_pages(browser):
    c = browser()
    assert c.get("/").status_code == 200
    assert c.get("/main.js").status_code == 200
    health = get(c, "health")
    assert health["service"] == "onboard-studio"
    assert not health["model"] and not health["voice"]
    assert {p["id"] for p in get(c, "packs")} == {"food", "hotel", "retail", "general"}
    for route in ("me", "members", "knowledge", "lessons", "practice", "progress", "feedback", "pack"):
        get(c, route, 401)
    register(c, industry="unknown", status=422)
    register(c)
    voice = c.post("/api/voice", files={"file": ("empty.wav", b"")})
    assert voice.status_code == 503
    assert "语音" in voice.json()["detail"]


def test_registration_logout_restart_and_password_login(browser):
    c = browser()
    register(c)
    account = get(c, "me")
    assert account["role"] == "manager" and not account["demo"]
    assert not ({"secret", "password", "sid"} & set(account))
    assert account["username"] == "manager_a" and account["review"] == "smart"
    assert not account["ai"]
    register(c, username="MANAGER_A", status=409)
    assert get(c, "me")["org_id"] == account["org_id"]
    assert add(c)["status"] == "active"
    post(c, "logout")
    get(c, "me", 401)
    other = browser()
    login(other, "manager_a", "wrong-password", 401)
    get(other, "me", 401)
    login(other, "MANAGER_A")
    assert get(other, "me")["id"] == account["id"]
    assert get(other, "knowledge")[0]["title"] == "设施指引"
    post(other, "logout")
    get(other, "knowledge", 401)


def test_disable_then_enable_requires_new_login_on_every_device(browser):
    mgr, phone, desktop = browser(), browser(), browser()
    register(mgr)
    uid = invite(mgr)
    invite(mgr, username="LEARNER_A", status=409)
    invite(mgr, username="no_job", job="未配置岗位", status=422)
    post(mgr, f"members/{get(mgr, 'me')['id']}/toggle", 404)
    for device in (phone, desktop):
        login(device, "learner_a")
        assert get(device, "me")["id"] == uid
    post(mgr, f"members/{uid}/toggle")
    assert not next(m for m in get(mgr, "members") if m["id"] == uid)["enabled"]
    for device in (phone, desktop):
        get(device, "me", 401)
    login(phone, "learner_a", status=401)
    post(mgr, f"members/{uid}/toggle")
    get(phone, "me", 401)
    get(desktop, "me", 401)
    login(phone, "learner_a")
    assert get(phone, "me")["id"] == uid


def test_role_modes_take_effect_in_existing_sessions(browser):
    owner, learner = browser(), browser()
    register(owner)
    job = "夜班接待"
    post(owner, "jobs", 422, job=job, modes=[])
    post(owner, "jobs", 422, job=job, modes=["unsupported"])
    post(owner, "jobs", job=job, modes=["chat"])
    invite(owner, job=job)
    login(learner, "learner_a")
    item = add(owner, title="夜班交接", body="先核对房态，再登记未完成的事项。", job=job)
    key = f"rule:{item['id']}"
    assert get(learner, "scenarios")["modes"] == ["chat"]
    assert any(row["id"] == key for row in get(learner, "scenarios")["scenarios"])
    post(learner, "practice/start", 403, scenario_id=key, mode="flow")
    old = post(learner, "practice/start", scenario_id=key, mode="chat")
    post(owner, "jobs", job=job, modes=["flow"])
    assert get(learner, "me")["modes"] == ["flow"]
    assert get(learner, f"practice/{old['id']}")["stale"]
    post(learner, f"practice/{old['id']}/turn", 409, text="我先查一下。")
    post(learner, "practice/start", 403, scenario_id=key, mode="chat")
    flow = post(learner, "practice/start", scenario_id=key, mode="flow")
    assert flow["actions"] and flow["mode"] == "flow"
    post(owner, "jobs", job=job, modes=["flow", "chat"])
    assert set(get(learner, "scenarios")["modes"]) == {"flow", "chat"}


def test_staff_only_access_own_comments_and_public_training(browser):
    owner, first, second = browser(), browser(), browser()
    register(owner)
    a = invite(owner)
    b = invite(owner, username="learner_b", job="礼宾员")
    login(first, "learner_a")
    login(second, "learner_b")
    post(owner, "feedback", uid=a, comment="练一遍延迟退房。")
    post(owner, "feedback", uid=b, comment="核对行李登记。")
    assert {m["uid"] for m in get(owner, "feedback")} == {a, b}
    assert [m["comment"] for m in get(first, "feedback")] == ["练一遍延迟退房。"]
    assert [m["comment"] for m in get(second, "feedback")] == ["核对行李登记。"]
    for path in ("members", "progress", "pack"):
        get(first, path, 403)
    post(first, "settings", 403, review="all", ai=False)
    post(first, "jobs", 403, job="前台", modes=["chat"])
    invite(first, username="forbidden", status=403)
    post(first, f"members/{b}/toggle", 403)
    post(first, "feedback", 403, uid=b, comment="学员不能代发带教留言。")
    post(first, "pack/0", 403)
    assert len(get(owner, "feedback")) == 2
    assert len(get(owner, "members")) == 3
    assert get(second, "me")["id"] == b


def test_organization_boundaries_and_independent_review_modes(browser):
    a, b, employee = browser(), browser(), browser()
    register(a, review="all")
    register(b, username="manager_b")
    uid = invite(a)
    login(employee, "learner_a")
    member_ids = {m["id"] for m in get(b, "members")}
    assert uid not in member_ids
    post(b, f"members/{uid}/toggle", 404)
    post(b, "feedback", 404, uid=uid, comment="不能跨店留言。")
    assert get(employee, "me")["id"] == uid
    post(a, "feedback", uid=uid, comment="接待客人先问候。")
    assert get(b, "feedback") == []
    draft = add(a)
    assert draft["status"] == "pending"
    assert get(employee, "lessons") == []
    other = add(b, body="健身房在五楼。")
    assert other["status"] == "active"
    get(a, f"lessons/{other['id']}", 404)
    post(employee, f"lessons/{other['id']}", 404, choice=0)
    post(b, f"knowledge/{draft['id']}/review", 404, action="approve")
    post(a, "settings", review="smart", ai=False)
    assert get(employee, "me")["review"] == "smart"
    assert get(employee, "lessons") == []  # Previous drafts keep their own review state.
    post(a, f"knowledge/{draft['id']}/review", action="approve")
    assert [x["id"] for x in get(employee, "lessons")] == [draft["id"]]
    assert "八楼" in post(employee, "ask", question="健身房在哪")["answer"]
    assert "五楼" in post(b, "ask", question="健身房在哪")["answer"]
    assert add(a, title="路线", body="大堂向右到达餐厅。")["status"] == "active"
    assert add(a, title="房费减免", body="需要经理审批。")["status"] == "pending"
    post(a, "settings", review="all", ai=False)
    assert get(b, "me")["review"] == "smart"


def test_lesson_mistake_retry_and_coverage_after_archival(browser):
    owner, learner = browser(), browser()
    register(owner)
    uid = invite(owner)
    login(learner, "learner_a")
    article = add(owner)
    path = f"lessons/{article['id']}"
    quiz = get(learner, path)
    assert len(quiz["choices"]) == 3 and "八楼" not in quiz["prompt"]
    right = quiz["choices"].index("八楼")
    bad = post(learner, path, choice=(right + 1) % len(quiz["choices"]))
    assert not bad["ok"] and "八楼" in bad["quote"]
    assert get(learner, "lessons")[0]["history"]["mastered"] == 0
    assert get(learner, path)["choices"] == quiz["choices"]
    assert post(learner, path, choice=right)["ok"]
    progress = get(learner, "lessons")[0]["history"]
    assert progress["tries"] == 2 and progress["mastered"] == 1
    assert get(owner, "lessons")[0]["history"] is None

    def covered():
        return next(m["learned"] for m in get(owner, "members") if m["id"] == uid)

    assert covered() == 1
    post(owner, f"knowledge/{article['id']}/review", action="archive")
    assert get(learner, "lessons") == []
    get(learner, path, 404)
    post(learner, path, 404, choice=right)
    assert covered() == 0


def test_invalid_quiz_choice_does_not_add_an_attempt(browser):
    c = browser()
    register(c)
    path = f"lessons/{add(c)['id']}"
    choices = get(c, path)["choices"]
    for index in (-1, len(choices)):
        post(c, path, 422, choice=index)
    assert get(c, "lessons")[0]["history"] is None

@pytest.mark.parametrize("industry, job, name, question, fact, status", [
    ("hotel", "前台", "酒店-健身房位置与开放时间", "健身房在哪？", "六楼", "active"),
    ("food", "服务员", "餐饮-催菜和赠菜权限", "赠菜需要谁批准？", "值班经理", "pending"),
    ("retail", "导购", "服装-质量投诉与退换货", "退换货谁来决定？", "店长", "pending"),
    ("general", "客服", "通用-服务中心来访指引", "服务中心几点开门？", "09:00", "active"),
])
def test_sample_documents_end_to_end(browser, industry, job, name, question, fact, status):
    owner, worker = browser(), browser()
    post(owner, "register", username="sample_owner", password=PASSWORD, name="负责人",
         org="试用企业", job=job, industry=industry)
    invite(owner, job=job)
    login(worker, "learner_a")
    sample = Path(__file__).resolve().parents[1] / "docs" / "虚构门店练习资料" / (name + ".txt")
    raw = owner.post("/api/knowledge/parse", files={"file": (sample.name, sample.read_bytes())})
    assert raw.status_code == 200
    assert get(worker, "lessons") == []
    row = post(owner, "knowledge", **raw.json(), job=job)
    assert row["status"] == status
    if status == "pending":
        assert not post(worker, "ask", question=question)["grounded"]
        post(owner, f"knowledge/{row['id']}/review", action="approve")
    answer = post(worker, "ask", question=question)
    assert answer["grounded"] and fact in answer["answer"]
    assert answer["citations"][0]["id"] == row["id"]
    assert get(worker, "lessons")[0]["id"] == row["id"]
    case = post(worker, "practice/start", scenario_id=f"rule:{row['id']}", mode="flow", difficulty="hard")
    assert case["actions"] and case["sources"][0]["id"] == row["id"]

def test_backup_opens_independently_and_drops_old_login(browser, tmp_path, monkeypatch):
    import backup
    import core
    import sqlite3
    from contextlib import closing
    first = browser()
    register(first)
    add(first)
    original = core.DB
    copy = backup.backup(original, tmp_path / "备份")
    assert get(first, "me")["username"] == "manager_a"
    with closing(sqlite3.connect(str(copy))) as snapshot:
        assert snapshot.execute("SELECT COUNT(*) FROM sessions").fetchone() == (0,)
        assert snapshot.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    monkeypatch.setattr(core, "DB", copy)
    get(first, "me", 401)
    other = browser()
    login(other, "manager_a")
    assert "八楼" in post(other, "ask", question="健身房在哪里")["answer"]
