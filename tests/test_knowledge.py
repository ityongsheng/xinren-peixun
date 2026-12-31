"""Knowledge workflow checks. Every test uses synthetic data and a temporary DB."""
import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "knowledge.db"
    monkeypatch.setenv("STUDIO_DB", str(path))
    monkeypatch.setenv("STUDIO_OFFLINE_RULES", "1")
    import core
    import app
    monkeypatch.setattr(core, "DB", path)
    with TestClient(app.app) as c:
        yield c


def post(c, url, code=200, **data):
    result = c.post("/api/" + url, json=data)
    assert result.status_code == code, result.text
    return result.json()


def register(c, username="hotel_manager", review="smart"):
    return post(c, "register", name="经理", org="虚构旅舍", username=username, review=review,
                password="practice-only", industry="hotel", job="前台")


def review(c, rule, action="approve", code=200, **kwargs):
    return post(c, f"knowledge/{rule['id']}/review", action=action, code=code, **kwargs)


def ask(c, text):
    return post(c, "ask", question=text)


def test_knowledge_versions_and_risk(client):
    register(client)
    item = post(client, "knowledge", title="设施指引", body="健身房在三楼。", job="前台")
    assert item["status"] == "active" and item["version"] == 1
    assert not ask(client, "健身房几点营业？")["grounded"]
    assert not ask(client, "健身房收费多少？")["grounded"]
    assert not ask(client, "酒店游泳池在哪？")["grounded"]
    rev = post(client, f"knowledge/{item['id']}/edit", title="新指引", body="健身房在五楼。现有住客免费。")
    assert rev["status"] == "pending" and rev["id"] != item["id"] and rev["version"] == 2
    assert rev["job"] == "前台"
    assert "三楼" in ask(client, "请问健身房在哪里？")["answer"]
    review(client, rev, "reject", note="未确认")
    assert "三楼" in ask(client, "健身房在哪一层")["answer"]
    rev = post(client, f"knowledge/{item['id']}/edit", title="新指引", body="健身房在八楼。现有住客免费。")
    assert rev["version"] == 3
    post(client, f"knowledge/{item['id']}/edit", code=409, title="新指引", body="健身房在六楼。")
    review(client, rev)
    assert client.get(f"/api/lessons/{item['id']}").status_code == 404
    answer = ask(client, "健身房在哪一层？")
    assert "八楼" in answer["answer"]
    assert answer["citations"][0]["version"] == 3
    review(client, rev, "archive")
    review(client, rev, "approve", code=409)
    assert not ask(client, "健身房在哪")["grounded"]
    assert client.get("/api/lessons").json() == []


def test_conflicts_and_race(client):
    register(client)
    a = post(client, "knowledge", title="设施", body="健身房在三楼。")
    b = post(client, "knowledge", title="临时通知", body="健身房已搬到二楼。", source="upload")
    assert b["status"] == "pending" and b["conflicts"][0]["id"] == a["id"]
    review(client, b, code=409)
    review(client, b, code=409, resolve_ids=[a["id"], 9999])
    assert "三楼" in ask(client, "健身房在哪")["answer"]
    new = post(client, f"knowledge/{a['id']}/edit", title="设施", body="健身房在四楼。")
    review(client, b, code=409, resolve_ids=[a["id"]])
    assert next(r for r in client.get("/api/knowledge").json() if r["id"] == b["id"])["conflicts"][0]["id"] == new["id"]
    review(client, b, resolve_ids=[new["id"]])
    assert "二楼" in ask(client, "健身房位置")["answer"]
    assert {r["status"] for r in client.get("/api/knowledge").json()} == {"active", "superseded"}


def test_policy_and_interview_conflict(client):
    register(client)
    a = post(client, "knowledge", title="客诉处理", body="赠菜须经理同意。")
    assert a["status"] == "pending"
    review(client, a)
    b = post(client, "knowledge", title="顾客催餐", body="服务员可以直接送甜品。", source="interview")
    assert b["status"] == "pending" and b["conflicts"][0]["id"] == a["id"]
    assert "经理" in ask(client, "赠菜须谁同意")["answer"]
    review(client, b, code=409)
    review(client, b, "reject")
    assert "经理" in ask(client, "赠菜")["answer"]


def test_all_review_and_confidentiality(client):
    assert client.get("/api/knowledge").status_code == 401
    register(client, review="all")
    shared = post(client, "knowledge", title="前台接待", body="迎宾先问好。", source="upload", filename="内部文件.md")
    assert shared["status"] == "pending" and not ask(client, "迎宾")["grounded"]
    review(client, shared, note="店长可读的审核信息")
    secret = post(client, "knowledge", title="设施", body="健身房在三楼。", job="前台")
    review(client, secret)
    post(client, "knowledge", title="草稿", body="草稿示例")
    post(client, "members", name="员工", username="staff", password="practice-only", job="礼宾员")
    post(client, "login", username="staff", password="practice-only")
    rows = client.get("/api/knowledge").json()
    assert [r["id"] for r in rows] == [shared["id"]]
    assert not rows[0]["note"] and not rows[0]["filename"]
    assert not ask(client, "健身房在哪")["grounded"]
    assert ask(client, "如何迎宾")["grounded"]
    post(client, "knowledge", code=403, title="草稿", body="新内容")
    review(client, shared, "archive", code=403)
    post(client, "interview", code=403)
    assert client.post("/api/knowledge/parse", files={"file": ("x.txt", b"hello")}).status_code == 403
    register(client, username="hotel_manager_2")
    assert client.get("/api/knowledge").json() == []
    assert not ask(client, "迎宾")["grounded"]
    post(client, f"knowledge/{shared['id']}/edit", code=404, title="新标题", body="修改")
    review(client, secret, "archive", code=404)


def test_interview(client):
    register(client)
    q = post(client, "interview", topic="催菜", job="前台")
    assert q["question"] and not q["body"] and not q["ready"]
    turns = [{"question": q["question"], "answer": "先回应并安抚。"}]
    nxt = post(client, "interview", topic="催菜", turns=turns)
    assert "后厨" in nxt["question"]
    assert "安抚" in nxt["body"] and "后厨" not in nxt["body"]
    for line in ["查单据，核对菜名。", "向后厨协调出餐。", "有争议就交给经理。", "回桌说明预计进度。"]:
        turns.append({"question": nxt["question"], "answer": line})
        nxt = post(client, "interview", topic="催菜", turns=turns)
    assert nxt["ready"] and not nxt["question"]
    assert all(t["answer"] in nxt["body"] for t in turns)
    assert client.get("/api/knowledge").json() == []
    saved = post(client, "knowledge", title=nxt["title"], body=nxt["body"], source="interview")
    assert saved["status"] == "pending"
    post(client, "interview", code=422, turns=[{"question": "例子", "answer": " "}])
    post(client, "interview", code=422, turns=turns + turns)


def test_model_selection_cannot_invent_answer(client, monkeypatch):
    import core
    import knowledge
    register(client)
    item = post(client, "knowledge", title="健身房", body="请到九楼。")
    monkeypatch.setattr(core, "model_ready", lambda: True)
    monkeypatch.setattr(knowledge, "ai_json", lambda *args: {"id": item["id"], "answer": "十楼"})
    result = ask(client, "健身房在哪")
    assert result["mode"] == "ai" and "九楼" in result["answer"] and "十楼" not in str(result)
    monkeypatch.setattr(knowledge, "ai_json", lambda *args: {"id": 99874, "answer": "十楼"})
    assert "九楼" in ask(client, "健身房在哪")["answer"]
    monkeypatch.setattr(knowledge, "ai_json", lambda *args: {"id": 0})
    assert not ask(client, "健身房在哪")["grounded"]
    monkeypatch.setattr(knowledge, "ai_json", lambda *args: {"question": "当天怎样查到余量？", "body": "自行退款"})
    follow = post(client, "interview", turns=[{"question": "先做什么？", "answer": "先问好。"}])
    assert follow["mode"] == "ai" and "自行退款" not in follow["body"]


def test_discontinued_while_asking(client, monkeypatch):
    import core
    import knowledge
    register(client)
    item = post(client, "knowledge", title="健身房", body="健身房在二楼。")
    monkeypatch.setattr(core, "model_ready", lambda: True)

    def remove_while_busy(u, *args):
        knowledge.review_rule(item["id"], knowledge.Review(action="archive"), u)
        return {"id": item["id"]}
    monkeypatch.setattr(knowledge, "ai_json", remove_while_busy)
    assert not ask(client, "健身房在哪")["grounded"]


def test_file_import_and_limits(client):
    from docx import Document
    from openpyxl import Workbook
    from pptx import Presentation
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    register(client)

    def parse(filename, blob, status=200):
        r = client.post("/api/knowledge/parse", files={"file": (filename, blob)})
        assert r.status_code == status, r.text
        return r.json()

    for name, data in [("manual.TXT", "先问好".encode("gb18030")),
                       ("manual.md", "# 先问好".encode()), ("manual.csv", "接待,先问好".encode())]:
        assert "先问好" in parse(name, data)["body"]

    stream = io.BytesIO()
    word = Document()
    word.add_paragraph("设施")
    word.add_table(rows=1, cols=1).cell(0, 0).text = "健身房"
    word.save(stream)
    assert "健身房" in parse("handbook.docx", stream.getvalue())["body"]

    stream = io.BytesIO()
    pres = Presentation()
    pres.slides.add_slide(pres.slide_layouts[0]).shapes.title.text = "行李寄存"
    pres.save(stream)
    assert "行李寄存" in parse("slides.pptx", stream.getvalue())["body"]

    stream = io.BytesIO()
    wb = Workbook()
    wb.active.append(["时间", "上午六点"])
    hidden = wb.create_sheet("hidden-sheet")
    hidden.append(["机密备注"])
    hidden.sheet_state = "hidden"
    wb.save(stream)
    result = parse("front-desk.xlsx", stream.getvalue())
    assert "上午六点" in result["body"] and "机密备注" not in result["body"]

    stream = io.BytesIO()
    writer = PdfWriter()
    page = writer.add_blank_page(width=500, height=500)
    writer.write(stream)
    parse("image.pdf", stream.getvalue(), 422)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                                 NameObject("/Subtype"): NameObject("/Type1"),
                                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        })
    })
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 20 30 Td (Front desk) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    stream = io.BytesIO()
    writer.write(stream)
    assert "Front desk" in parse("guide.pdf", stream.getvalue())["body"]

    parse("image.png", b"not a document", 422)
    parse("invalid.docx", b"invalid", 422)
    parse("empty.txt", b" ", 422)
    parse("long.txt", b"x" * 60001, 413)
    parse("big.txt", b"x" * (10 * 1024 * 1024 + 1), 413)
    assert client.get("/api/knowledge").json() == []  # Preview does not publish.


@pytest.mark.parametrize(("industry", "question", "evidence", "unsupported"), [
    ("hotel", "早上几点可以去健身房", "07:00", "健身房能带小孩吗"),
    ("food", "餐厅几点关门", "21:00", "包间收费多少"),
    ("retail", "试衣间在哪里", "收银台后方", "试衣间几点下班"),
    ("general", "服务中心怎么走", "大厅", "服务中心预约要付多少钱"),
])
def test_demo_qa(client, industry, question, evidence, unsupported):
    post(client, "demo/" + industry)
    found = ask(client, question)
    assert found["grounded"] and evidence in found["answer"]
    assert not ask(client, unsupported)["grounded"]
    source = found["citations"][0]
    row = next(r for r in client.get("/api/knowledge").json() if r["id"] == source["id"])
    assert row["status"] == "active" and source["quote"] in row["body"]


def test_low_risk_sources_and_pending_edits(client):
    register(client)
    draft = post(client, "knowledge", title="礼貌服务", body="问候时保持微笑。", source="interview")
    assert draft["status"] == "pending" and not ask(client, "问候")["grounded"]
    updated = post(client, f"knowledge/{draft['id']}/edit", title="礼貌服务", body="问候时先介绍自己。")
    assert updated["status"] == "pending" and updated["version"] == 2
    review(client, draft, code=409)
    review(client, updated, note="店长已确认")
    assert "介绍自己" in ask(client, "问候")["answer"]
    review(client, updated, "archive", note="停用")
    history = client.get("/api/knowledge").json()
    assert "店长已确认" in history[0]["note"] and "停用" in history[0]["note"]
    template = post(client, "pack/0")
    assert template["status"] == "pending"
    post(client, "pack/0", code=409)
    assert not ask(client, "健身房在哪")["grounded"]


def test_interview_avoids_repeating_a_step(client):
    register(client)
    turns = []
    q = post(client, "interview", job="前台")
    for _ in range(8):
        if q["ready"]:
            break
        turns.append({"question": q["question"], "answer": "暂时不清楚。"})
        q = post(client, "interview", job="前台", turns=turns)
    assert q["ready"]
    assert len({t["question"] for t in turns}) == len(turns)
    assert "退款" not in q["body"]


def test_template_revision_auth_and_effective_source(client):
    register(client)
    entry = post(client, "pack/0")
    review(client, entry)
    # A low-risk template change still needs a manager's explicit approval.
    draft = post(client, f"knowledge/{entry['id']}/edit", title="健身房位置", body="健身房在十楼。")
    assert draft["status"] == "pending"
    assert "十楼" not in ask(client, "健身房在哪")["answer"]
    post(client, "members", name="测试员工", username="team", password="practice-only", job="前台")
    post(client, "login", username="team", password="practice-only")
    post(client, f"knowledge/{entry['id']}/edit", code=403, title="自行改写", body="健身房在五楼。")
    review(client, draft, code=403)
    assert [r["id"] for r in client.get("/api/knowledge").json()] == [entry["id"]]
    post(client, "login", username="hotel_manager", password="practice-only")
    review(client, draft)
    post(client, "login", username="team", password="practice-only")
    result = ask(client, "健身房在哪")
    assert result["citations"][0]["id"] == draft["id"] and "十楼" in result["answer"]
    assert [r["id"] for r in client.get("/api/knowledge").json()] == [draft["id"]]

def test_context_keeps_original_evidence_only(client):
    register(client)
    item = post(client, "knowledge", title="健身房位置与开放时间", body="健身房在八楼，07:00 至 22:00 开放。")
    post(client, "knowledge", title="餐厅位置与开放时间", body="餐厅在二楼，06:30 至 20:00 开放。")
    q = dict(question="那几点关门呢？", context_id=item["id"])
    assert "22:00" in post(client,"ask",**q)["answer"]
    assert not post(client,"ask",question="那能带小孩吗？",context_id=item["id"])["grounded"]
    review(client, item, "archive")
    assert not post(client,"ask",**q)["grounded"]
