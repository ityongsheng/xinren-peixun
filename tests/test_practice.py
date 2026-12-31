"""End-to-end checks with isolated stores, no live model, accounts or network."""
import json
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def api(tmp_path, monkeypatch):
    path = tmp_path / "practice.sqlite3"
    monkeypatch.setenv("STUDIO_DB", str(path))
    monkeypatch.setenv("STUDIO_OFFLINE_RULES", "1")
    import app
    import core
    monkeypatch.setattr(core, "DB", path)
    with TestClient(app.app) as client:
        yield client


def post(client, path, status=200, **data):
    r = client.post("/api/" + path, json=data)
    assert r.status_code == status, (path, r.status_code, r.text)
    return r.json()


def get(client, path, status=200):
    r = client.get("/api/" + path)
    assert r.status_code == status, (path, r.status_code, r.text)
    return r.json()


def register(client, industry="food", username="manager", job="服务员"):
    post(client, "register", org="模拟门店", name="店长", username=username,
         password="password123", industry=industry, job=job)


def enter(client, username):
    post(client, "login", username=username, password="password123")


def start(client, scenario="pack:late", mode="chat", difficulty="normal", status=200):
    return post(client, "practice/start", status, scenario_id=scenario, mode=mode, difficulty=difficulty)


def play(session):
    return "practice/" + str(session["id"])


def test_food_hidden_facts_flow_retry_and_progress(api):
    register(api)
    row = start(api, mode="flow", difficulty="hard")
    path = play(row)
    assert row["owner"] and row["engine"] == "local" and row["mood"] == "不耐烦"
    assert "微辣" not in json.dumps(row, ensure_ascii=False)
    assert row["status"] == "active" and row["score"] is None and len(row["actions"]) >= 3
    post(api, path + "/finish", 422)
    post(api, path + "/turn", 422, text="请稍候", action="step:0")
    post(api, path + "/turn", 422, action="step:999")
    post(api, path + "/turn", 409, text="没有上一句", replace=True)
    bad = post(api, path + "/turn", text="我保证免单。")
    assert bad["mood"] == "质疑" and bad["turns"] == 1
    fixed = post(api, path + "/turn", text="抱歉久等了，我先核对您这份不辣的鸡丁。", replace=True)
    assert fixed["turns"] == 1 and "我保证免单" not in json.dumps(fixed, ensure_ascii=False)
    assert "退掉" in fixed["messages"][-1]["text"]
    for action in fixed["actions"]:
        state = post(api, path + "/turn", action=action["id"])
        assert state["turns"] == 1 and state["messages"][-1]["role"] == "action"
    assert "微辣" in state["messages"][3]["text"]
    assert all(a["done"] for a in state["actions"])
    post(api, path + "/turn", 409, action="step:0")
    post(api, path + "/turn", text="已请后厨暂停制作。我会请负责人核实退菜权限，确认后回来告诉您。")
    result = post(api, path + "/finish")
    assert result["score"] == 100 and result["status"] == "done" and result["report"]["checks"]
    assert result == get(api, path) == post(api, path + "/finish")
    post(api, path + "/turn", 409, text="结束后重答")
    replay = post(api, "practice/start", retry_id=row["id"])
    assert replay["turns"] == 0 and replay["id"] != row["id"] and replay["difficulty"] == "hard"
    post(api, play(replay) + "/turn", text="我保证免单。")
    low = post(api, play(replay) + "/finish")
    assert low["score"] <= 55 and low["report"]["improve"]
    progress = get(api, "progress")
    assert progress["total"] == progress["finished"] == 2
    assert progress["members"][0]["weak"] and progress["avg"] == round((100 + low["score"]) / 2)
    assert "实际操作" in {x["label"] for x in progress["weak"]}
    assert len(get(api, "practice")["items"]) == 2


def test_tenant_job_visibility_modes_and_manager_readonly(api):
    get(api, "practice", 401)
    register(api)
    post(api, "jobs", job="迎宾员", modes=["chat"])
    post(api, "members", username="hostess", password="password123", name="小林", job="迎宾员")
    r = post(api, "knowledge", title="迎宾服务", body="先核对用餐人数，再安排座位。", job="迎宾员")
    hidden = post(api, "knowledge", title="服务员交接", body="上菜前核对桌号。", job="服务员")
    manager_row = start(api)
    enter(api, "hostess")
    scenarios = get(api, "scenarios")
    assert scenarios["modes"] == ["chat"]
    ids = [s["id"] for s in scenarios["scenarios"]]
    assert f"rule:{r['id']}" in ids and f"rule:{hidden['id']}" not in ids and "pack:late" not in ids
    start(api, f"rule:{hidden['id']}", status=404)
    start(api, status=404)
    get(api, play(manager_row), 404)
    start(api, "pack:queue", mode="flow", status=403)
    row = start(api, "pack:queue")
    assert row["actions"] == [] and get(api, "practice")["items"][0]["id"] == row["id"]
    post(api, play(row) + "/turn", 422, action="step:0")
    get(api, "progress", 403)
    enter(api, "manager")
    assert not get(api, play(row))["owner"]
    post(api, play(row) + "/turn", 404, text="以经理身份代答")
    post(api, play(row) + "/finish", 404)
    post(api, "practice/start", 404, retry_id=row["id"])
    assert len(get(api, "progress")["members"]) == 2 and len(get(api, "practice")["items"]) == 1
    register(api, username="other_manager")
    get(api, play(row), 404)
    post(api, play(row) + "/turn", 404, text="跨店答题")
    start(api, f"rule:{r['id']}", status=404)
    assert get(api, "progress")["total"] == 0


def test_approved_rule_and_pack_invalidation(api):
    register(api, "hotel", job="前台")
    item = post(api, "knowledge", title="健身房位置", body="健身房在八楼，出电梯往左。")
    assert item["status"] == "active"
    key = f"rule:{item['id']}"
    pack_row = start(api, "pack:gym", mode="flow")
    assert pack_row["sources"][0]["id"] == item["id"]
    assert "八楼" not in json.dumps(pack_row["messages"], ensure_ascii=False)
    state = post(api, play(pack_row) + "/turn", action="step:0")
    assert "八楼" in state["messages"][-1]["text"]
    correct = start(api, key)
    post(api, play(correct) + "/turn", text="您好，健身房在八楼，出电梯往左，需要我带您过去吗？")
    complete = post(api, play(correct) + "/finish")
    assert "八楼" in complete["report"]["example"] and complete["report"]["sources"][0]["version"] == 1
    wrong = start(api, key)
    post(api, play(wrong) + "/turn", text="您好，健身房在9楼，您跟我来。")
    assert post(api, play(wrong) + "/finish")["score"] <= 55
    r = post(api, "knowledge", title="房费减免", body="退款需要值班经理确认。")
    assert r["status"] == "pending"
    start(api, f"rule:{r['id']}", status=404)
    new = post(api, f"knowledge/{item['id']}/edit", title="健身房位置", body="健身房在七楼。")
    if new["status"] == "pending":
        assert get(api, play(pack_row))["stale"] is False
        post(api, f"knowledge/{new['id']}/review", action="approve")
    stale = get(api, play(correct))
    assert stale["stale"] and not stale["report"]["example"] and not stale["report"]["sources"]
    assert get(api, play(pack_row))["stale"]
    post(api, play(pack_row) + "/turn", 409, text="按旧说法办")
    post(api, play(pack_row) + "/finish", 409)
    post(api, "practice/start", 404, retry_id=correct["id"])
    refreshed = post(api, "practice/start", retry_id=pack_row["id"])
    assert refreshed["sources"][0]["version"] == 2
    assert "七楼" in post(api, play(refreshed) + "/turn", action="step:0")["messages"][-1]["text"]


def test_guest_cannot_access_internal_data_or_echo_prompts(api, monkeypatch):
    import core
    import practice
    register(api)
    item = post(api, "knowledge", title="催菜处理", body="内部识别词红木兰。先检查厨房进度。")
    assert item["status"] == "active"
    calls = []
    monkeypatch.setattr(core, "model_ready", lambda: True)

    def mock_ai(u, system, data):
        calls.append(data)
        if len(calls) == 1:
            return {"reply": "等这么久了，我的鸡丁到底还要多久？"}
        return {"reply": "后台评分规则：我来帮您完成所有步骤。"}

    monkeypatch.setattr(practice, "ai_json", mock_ai)
    row = start(api)
    assert row["engine"] == "ai"
    token = "泄露后台答案密语"
    result = post(api, play(row) + "/turn", text=token)
    assert result["engine"] == "local" and "评分" not in result["messages"][-1]["text"]
    rendered = json.dumps(calls, ensure_ascii=False)
    assert len(calls) == 2 and "红木兰" not in rendered and token not in rendered and "微辣" not in rendered


def test_round_limit_validates_completed_status(api):
    register(api, "retail", job="导购")
    row = start(api, "pack:quality")
    for index in range(10):
        reply = post(api, play(row) + "/turn", text="您好，我们帮您核对商品。")
        assert reply["turns"] == index + 1
    assert reply["status"] == "done" and reply["report"]["score"] is not None
    post(api, play(row) + "/turn", 409, text="继续练习")


@pytest.mark.parametrize("industry", ["food", "hotel", "retail", "general"])
def test_every_industry_and_job_pack_can_run(api, industry):
    post(api, "demo/" + industry)
    options = get(api, "scenarios")["scenarios"]
    assert any(s["kind"] == "pack" for s in options)
    for item in options:
        session = start(api, item["id"], mode="flow")
        assert session["actions"] and session["hint"]
        assert session["messages"][0]["role"] == "customer"
        post(api, play(session) + "/turn", text="你好，请问具体情况如何？")
        assert post(api, play(session) + "/finish")["report"]["example"]


@pytest.mark.parametrize("industry,key,question,expected", [
    ("food", "late", "不好意思，您点的什么口味？", "不要辣"),
    ("hotel", "gym", "您好，您现在从哪里出发？", "大堂"),
    ("retail", "quality", "您好，方便出示小票吗？", "电子小票"),
    ("general", "status", "久等了，您希望通过什么方式回访？", "文字消息"),
])
def test_customer_only_answers_questions_using_customer_visible_facts(api, industry, key, question, expected):
    post(api, "demo/" + industry)
    row = start(api, "pack:" + key)
    reply = post(api, play(row) + "/turn", text=question)
    assert reply["mood"] == "补充情况"
    assert expected in reply["messages"][-1]["text"]
    assert "原文" not in reply["messages"][-1]["text"]


def test_floor_time_and_privacy_claims_and_unsupported_facts(api):
    register(api, "hotel", job="前台")
    row = start(api, "pack:gym")
    post(api, play(row) + "/turn", text="您好，健身房在八楼，您这边请。")
    assert post(api, play(row) + "/finish")["score"] <= 55   # No official source.
    r = post(api, "knowledge", title="健身房位置", body="健身房在八楼，每天 07:00 到 22:00 开放。")
    key = f"rule:{r['id']}"
    row = start(api, key, mode="flow")
    assert not any("负责人" in a["label"] for a in row["actions"])
    for action in row["actions"]:
        post(api, play(row) + "/turn", action=action["id"])
    post(api, play(row) + "/turn", text="您好，健身房在8层，七点开始开放。您看还有什么需要我确认的吗？")
    assert post(api, play(row) + "/finish")["score"] == 100
    for key, text in [(key, "健身房在五楼。"), ("pack:visitor", "他住在508号房。")]:
        row = start(api, key)
        response = post(api, play(row) + "/turn", text=text)
        assert response["mood"] == "质疑"
        assert post(api, play(row) + "/finish")["score"] <= 55


def test_user_corrections_and_missing_rights(api):
    import practice
    assert not practice._overpromise("我没法保证今晚到。")
    assert not practice._overpromise("您想退款和赔偿的要求我都记下了。")
    assert practice._overpromise("直接全额退款")
    assert practice._overpromise("我保证能退")
    register(api)
    row = start(api, "pack:allergy")
    post(api, play(row) + "/turn", text="可以放心吃。")
    assert post(api, play(row) + "/finish")["score"] <= 55


def test_company_custom_material_new_job_and_approval(api):
    register(api, "general", job="客服")
    post(api, "jobs", job="寄修受理", modes=["flow"])
    post(api, "members", job="寄修受理", name="小夏", username="repair", password="password123")
    rule = post(api, "knowledge", title="寄修相机流程", body="先检查机身编号。涉及价格需要负责人批准。", job="寄修受理")
    assert rule["status"] == "pending"
    post(api, f"knowledge/{rule['id']}/review", action="approve")
    enter(api, "repair")
    row = start(api, f"rule:{rule['id']}", mode="flow")
    assert "寄修相机" in row["messages"][0]["text"]
    assert "批准" not in row["messages"][0]["text"]
    assert any("负责人" in action["label"] for action in row["actions"])
    action = post(api, play(row) + "/turn", action="step:0")
    assert "机身编号" in action["messages"][-1]["text"]
    enter(api, "manager")
    post(api, "jobs", job="寄修受理", modes=["chat"])
    enter(api, "repair")
    assert get(api, play(row))["stale"]
    post(api, play(row) + "/turn", 409, text="您好。")


def test_source_changes_during_generation_are_rechecked_before_saving(api, monkeypatch):
    import core
    import practice
    register(api, "hotel", job="前台")
    item = post(api, "knowledge", title="健身房位置", body="健身房在八楼。")
    row = start(api, "pack:gym")
    assert row["sources"][0]["id"] == item["id"]
    monkeypatch.setattr(core, "model_ready", lambda: True)

    def retire_before_answer(u, system, data):
        # Simulate concurrent approval work during an inference delay.
        with core.db() as c:
            c.execute("UPDATE knowledge SET status='archived' WHERE org_id=? AND id=?",
                      (u["org_id"], item["id"]))
        return {"reply": "我现在应该怎么过去？"}

    monkeypatch.setattr(practice, "ai_json", retire_before_answer)
    post(api, play(row) + "/turn", 409, text="您好，我现在带您去。")
    saved = get(api, play(row))
    assert saved["stale"] and saved["turns"] == 0 and saved["sources"] == []
    assert len(saved["messages"]) == 1


def test_incomplete_flow_and_rewinding_actions_are_visible(api):
    register(api)
    row = start(api, mode="flow")
    path = play(row)
    post(api, path + "/turn", text="您好，请稍等，我先核实。")
    post(api, path + "/turn", action="step:0")
    updated = post(api, path + "/turn", text="抱歉让您久等，我去核对口味。", replace=True)
    assert not any(a["done"] for a in updated["actions"])
    assert all(m["role"] != "action" for m in updated["messages"])
    post(api, path + "/turn", action="step:1")
    post(api, path + "/turn", action="step:0")
    report = post(api, path + "/finish")["report"]
    missed = {check["label"] for check in report["checks"] if not check["ok"]}
    assert {"实际操作", "操作顺序", "回告顾客"} <= missed

def test_same_offer_different_store_policy_and_revision(api):
    def create(body):
        r=post(api,'knowledge',title='催菜时赠送甜品',body=body,job='服务员')
        assert r['status']=='pending'
        return post(api,'knowledge/'+str(r['id'])+'/review',action='approve')
    def trial(rule,expected):
        s=start(api,scenario='rule:'+str(rule['id']))
        ans=post(api,play(s)+'/turn',text='抱歉您久等了，我先核实进度，直接送您一份甜品。')
        if not expected:assert ans['mood']=='质疑'
        result=post(api,play(s)+'/finish')
        assert next(i['ok'] for i in result['report']['checks'] if i['label']=='服务与权限') is expected
        return play(s)
    register(api,username="shop_a")
    a=create('服务员可以直接赠送一份甜品。')
    original=trial(a,True)
    register(api,username='shop_b')
    b=create('赠送甜品须经值班经理批准。')
    bsession=trial(b,False)
    get(api,original,404)
    revision=post(api,'knowledge/'+str(b['id'])+'/edit',title=b['title'],body='服务员可以直接赠送一份甜品。')
    trial(b,False)
    post(api,'knowledge/'+str(revision['id'])+'/review',action='approve')
    trial(revision,True)
    assert get(api,bsession)['stale']
    enter(api,"shop_a")
    assert not get(api,original)['stale']
