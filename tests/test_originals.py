"""Round trips, lifecycle and access checks for synthetic source documents."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
import hashlib
import io
from pathlib import Path
import sqlite3
import sys
from urllib.parse import quote

from fastapi.testclient import TestClient
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
PASSWORD = "original-local-test"
BODY = "项目资料保存在蓝色资料柜。"
NAME = "试点资料.txt"


@pytest.fixture
def browser(tmp_path, monkeypatch):
    path = tmp_path / "only-synthetic.db"
    monkeypatch.setenv("STUDIO_DB", str(path))
    monkeypatch.setenv("STUDIO_OFFLINE_RULES", "1")
    import app
    import core
    import providers
    monkeypatch.setattr(core, "DB", path)
    monkeypatch.setattr(app, "voice_dir", lambda: None)
    monkeypatch.setattr(providers, "_key", lambda: pytest.fail("No credentials in original uploads"))
    monkeypatch.setattr(providers.httpx, "post", lambda *a, **kw: pytest.fail("Unexpected external call"))
    with ExitStack() as clients:
        def new(name=None, review="smart"):
            c = clients.enter_context(TestClient(app.app))
            if name:
                post(c, "register", org="虚构企业" + name, name="带教师傅",
                     username=name, password=PASSWORD, review=review)
            return c
        yield new


def post(c, path, **body):
    result = c.post("/api/" + path, json=body)
    assert result.status_code == 200, result.text
    return result.json()


def share(c, *, name=NAME, raw=None, title="试点资料", body=BODY, job="", partial=False, status=200):
    response = c.post("/api/originals", files={"file": (name, BODY.encode() if raw is None else raw,
                                                       "application/octet-stream")},
                      data=dict(title=title, body=body, job=job, partial=str(partial).lower()))
    assert response.status_code == status, (name, response.text)
    return response.json()


def parse(c, name, raw):
    response = c.post("/api/knowledge/parse", files={"file": (name, raw, "application/octet-stream")})
    assert response.status_code == 200, response.text
    return response.json()


def get(c, rid, code=200, *, suffix=""):
    result = c.get(f"/api/originals/{rid}{suffix}")
    assert result.status_code == code, (result.status_code, result.content[:250])
    return result


def documents(c):
    result = c.get("/api/knowledge")
    assert result.status_code == 200
    return {row["id"]: row for row in result.json()}


def invite(mgr, learner, username="learner", job="新员工"):
    post(mgr, "jobs", job=job, modes=["chat", "flow"])
    uid = post(mgr, "members", name="学员", username=username, password=PASSWORD, job=job)["id"]
    post(learner, "login", username=username, password=PASSWORD)
    return uid


def test_opt_in_original_is_unchanged_and_backed_up(browser, tmp_path):
    import core
    from backup import backup
    mgr, staff = browser("pilot"), browser()
    invite(mgr, staff)
    raw = ("\ufeff  " + BODY + "\n第二行与第一行同属一个文件。\n").encode()
    parsed = parse(mgr, NAME, raw)
    assert documents(mgr) == {}
    # Browser multipart serialisation uses CRLF for text, while the file uses LF.
    item = share(mgr, raw=raw, body=parsed["body"].replace("\n", "\r\n"))
    rid = item["id"]
    digest = hashlib.sha256(raw).hexdigest()
    assert item["original_added"] and item["status"] == "active"
    assert item["original"] == {"filename": NAME, "mime": "text/plain", "size": len(raw), "sha256": digest}
    assert documents(staff)[rid]["original"] == item["original"]
    assert "content" not in item["original"]
    response = get(staff, rid)
    assert response.content == raw and response.headers["content-type"].startswith("text/plain")
    assert response.headers["content-disposition"].startswith("inline;")
    assert quote(NAME) in response.headers["content-disposition"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in response.headers["cache-control"]
    download = get(mgr, rid, suffix="?download=1")
    assert download.content == raw and download.headers["content-disposition"].startswith("attachment;")
    path = backup(core.DB, tmp_path / "snapshot")
    with closing(sqlite3.connect(path)) as snap:
        assert not snap.execute("SELECT * FROM sessions").fetchall()
        assert snap.execute("SELECT content,sha256 FROM originals WHERE knowledge_id=?", (rid,)).fetchone() == (raw, digest)


def test_manager_history_and_active_job_only_for_learner(browser):
    mgr, staff, wrong, outsider, anon = browser("role_a", "all"), browser(), browser(), browser("role_b"), browser()
    user_id = invite(mgr, staff, username="reader_a", job="排版员")
    invite(mgr, wrong, username="reader_b", job="校对员")
    job = "排版员"
    share(anon, status=401)
    share(wrong, status=403)
    share(mgr, job="未知岗位", status=422)
    item = share(mgr, job=job)
    rid = item["id"]
    assert item["status"] == "pending" and get(mgr, rid).content == BODY.encode()
    assert "original" in documents(mgr)[rid]
    assert rid not in documents(staff)
    get(anon, rid, 401)
    get(staff, rid, 404)
    get(outsider, rid, 404)
    post(mgr, f"knowledge/{rid}/review", action="approve")
    assert get(staff, rid).content == BODY.encode()
    get(wrong, rid, 404)
    get(wrong, rid, 404, suffix="/preview")
    get(outsider, rid, 404)
    get(outsider, rid, 404, suffix="/preview")
    assert rid not in documents(wrong) and rid not in documents(outsider)
    new = post(mgr, f"knowledge/{rid}/edit", title=item["title"], body="新资料存放在南区。")
    assert new["status"] == "pending" and get(staff, rid).content == BODY.encode()
    assert "original" not in documents(mgr)[new["id"]]
    post(mgr, f"knowledge/{new['id']}/review", action="approve")
    get(staff, rid, 404)
    get(staff, new["id"], 404)
    assert "original" not in documents(staff)[new["id"]]
    assert get(mgr, rid).content == BODY.encode()
    item2 = share(mgr, title="新资料", raw="按工作区分组。".encode(), body="按工作区分组。")
    post(mgr, f"knowledge/{item2['id']}/review", action="approve")
    get(staff, item2["id"])
    post(mgr, f"members/{user_id}/toggle")
    get(staff, item2["id"], 401)
    post(mgr, f"knowledge/{item2['id']}/review", action="archive")
    get(wrong, item2["id"], 404)
    get(mgr, item2["id"])


def test_exact_backfill_never_overwrites_or_attaches_to_fuzzy_duplicate(browser):
    mgr = browser("backfill")
    rid = post(mgr, "intake", entries=[dict(title="试点资料", body=BODY, filename=NAME)])["items"][0]["id"]
    get(mgr, rid, 404)
    for bad in (dict(title="同正文不同标题"), dict(name="不同原件名.txt"),
                dict(body=BODY.replace("资料柜", "资料 柜"), raw=BODY.replace("资料柜", "资料 柜").encode())):
        blocked = share(mgr, **bad)
        assert blocked["status"] == "duplicate" and not blocked["original_added"]
        get(mgr, rid, 404)
    share(mgr, raw=(BODY + "这一行在预览里被删了。").encode(), status=422)
    get(mgr, rid, 404)
    added = share(mgr)
    assert added["id"] == rid and added["original_added"] and added["status"] == "active"
    second = share(mgr, raw=(BODY + "\r\n").encode())
    assert second["status"] == "duplicate" and not second["original_added"]
    assert get(mgr, rid).content == BODY.encode() and len(documents(mgr)) == 1


def test_duplicate_upload_race_writes_one_version_and_one_file(browser):
    import core
    mgr, other = browser("single_document"), browser()
    post(other, "login", username="single_document", password=PASSWORD)
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(share, (mgr, other)))
    assert {r["status"] for r in result} == {"active", "duplicate"}
    assert len({r["id"] for r in result}) == 1
    with core.db() as c:
        assert c.execute("SELECT count(*) FROM knowledge").fetchone()[0] == 1
        assert c.execute("SELECT count(*) FROM originals").fetchone()[0] == 1


def test_mismatch_disguise_bad_size_and_unknown_ids(browser):
    mgr = browser("mismatch")
    for name, raw in ((NAME, b""), ("file.bin", b"fake"), ("readme.pdf", b"plain text"),
                      ("invoice.docx", b"plain text"), ("claims.txt", b"<html>plain</html>"),
                      ("manual.md", b"%PDF-1.2 fake"), ("guide.txt", b"\x00\x01binary")):
        share(mgr, name=name, raw=raw, body="text", status=422)
    share(mgr, raw=b"x" * (10 * 1024 * 1024 + 1), status=413)
    share(mgr, body="项目资料保存在红色资料柜。", status=422)
    assert documents(mgr) == {}
    get(mgr, -1, 404)
    get(mgr, 2**65, 404)


def _pdf(with_actions=False):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    pdf = PdfWriter()
    page = pdf.add_blank_page(width=400, height=200)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    text = DecodedStreamObject()
    text.set_data(b"BT /F1 12 Tf 20 30 Td (Training manual) Tj ET")
    page[NameObject("/Contents")] = pdf._add_object(text)
    if with_actions:
        page[NameObject("/AA")] = DictionaryObject()
    stream = io.BytesIO()
    pdf.write(stream)
    return stream.getvalue()


def _office(name, hidden=False):
    from docx import Document
    from openpyxl import Workbook
    from pptx import Presentation
    stream = io.BytesIO()
    if name.endswith("docx"):
        doc = Document()
        doc.add_paragraph(BODY)
    elif name.endswith("pptx"):
        doc = Presentation()
        doc.slides.add_slide(doc.slide_layouts[0]).shapes.title.text = BODY
    else:
        doc = Workbook()
        doc.active["A1"] = BODY
        if hidden:
            doc.create_sheet("隐藏资料").sheet_state = "hidden"
    doc.save(stream)
    return stream.getvalue()


@pytest.mark.parametrize("name", ["guide.docx", "guide.pptx", "guide.xlsx", "guide.pdf", "guide.csv"])
def test_documents_reparsed_before_sharing_and_original_bits_kept(browser, name):
    mgr = browser("binary_guide")
    raw = _pdf() if name.endswith(".pdf") else b"location,department\r\nWest,Design\r\n" if name.endswith(".csv") else _office(name)
    parsed = parse(mgr, name, raw)
    item = share(mgr, name=name, raw=raw, body=parsed["body"], partial=False)
    if parsed["warnings"]:
        assert item["status"] == "pending"
    response = get(mgr, item["id"])
    assert response.content == raw
    style = "inline" if name.endswith(".pdf") else "attachment"
    assert response.headers["content-disposition"].startswith(style)
    assert response.headers["content-type"].split(";")[0] == item["original"]["mime"]


def test_unlisted_content_cannot_be_shared_as_a_clean_original(browser):
    mgr = browser("hidden")
    for name, raw in (("guide.xlsx", _office("guide.xlsx", hidden=True)), ("guide.pdf", _pdf(True))):
        parsed = parse(mgr, name, raw)
        share(mgr, name=name, raw=raw, body=parsed["body"], status=422)
    assert not documents(mgr)


def test_corruption_does_not_serve_different_contents(browser):
    import core
    mgr = browser("integrity")
    rid = share(mgr)["id"]
    with core.db() as c:
        c.execute("UPDATE originals SET content=zeroblob(size) WHERE knowledge_id=?", (rid,))
    get(mgr, rid, 409)


def test_pptx_empty_embedding_folder_is_safe_but_a_file_in_it_is_not(browser):
    from zipfile import ZipFile
    mgr = browser("ppt_directories")
    name = "empty-folders.pptx"
    buf = io.BytesIO(_office(name))
    with ZipFile(buf, mode="a") as z:
        z.writestr("ppt/embeddings/", b"")
    empty = buf.getvalue()
    preview = parse(mgr, name, empty)
    result = share(mgr, name=name, raw=empty, body=preview["body"])
    assert get(mgr, result["id"]).content == empty
    with ZipFile(buf, mode="a") as z:
        z.writestr("ppt/embeddings/embedded-file.bin", b"synthetic-embedded-object")
    share(mgr, name=name, raw=buf.getvalue(), body=preview["body"], status=422)
    assert get(mgr, result["id"]).content == empty
