"""Offline layout preview checks.

Run `python tests/test_preview.py` to require real conversion of all four file
types. Standard pytest explicitly skips individual render checks if LibreOffice
or Poppler is not installed. Access and fallback checks run on all machines.
"""
from collections import OrderedDict
from contextlib import ExitStack
import io
import os
from pathlib import Path
import sys

import pytest

if __name__ == "__main__":
    os.environ["STUDIO_REQUIRE_PREVIEW_TESTS"] = "1"
    raise SystemExit(pytest.main([__file__, "-q", "-p", "no:cacheprovider", "--tb=short"]))

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
PASSWORD = "preview-local-only"


@pytest.fixture
def browser(tmp_path, monkeypatch):
    path = tmp_path / "preview.db"
    monkeypatch.setenv("STUDIO_DB", str(path))
    monkeypatch.setenv("STUDIO_OFFLINE_RULES", "1")
    import app
    import core
    import preview
    import providers
    monkeypatch.setattr(core, "DB", path)
    monkeypatch.setattr(app, "voice_dir", lambda: None)
    monkeypatch.setattr(providers, "_key", lambda: pytest.fail("No credentials in local preview tests"))
    monkeypatch.setattr(providers.httpx, "post", lambda *a, **kw: pytest.fail("External model call"))
    monkeypatch.setattr(preview, "_pdf_cache", OrderedDict())
    with ExitStack() as stack:
        def open_browser(name=None):
            client = stack.enter_context(TestClient(app.app))
            if name:
                post(client, "register", org="合成预览环境" + name, username=name, name="负责人", password=PASSWORD)
            return client
        yield open_browser


def post(c, route, **data):
    result = c.post("/api/" + route, json=data)
    assert result.status_code == 200, result.text
    return result.json()


def learner(mgr, client, job="新员工", username="reader"):
    post(mgr, "jobs", job=job, modes=["chat", "flow"])
    uid = post(mgr, "members", username=username, name="学员", job=job, password=PASSWORD)["id"]
    post(client, "login", username=username, password=PASSWORD)
    return uid


def synthetic(ext):
    stream = io.BytesIO()
    labels = ["CHECK THE SOURCE", "FOLLOW UP WITH THE TEAM"]
    if ext == "pdf":
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
        doc = PdfWriter()
        for label in labels:
            page = doc.add_blank_page(width=520, height=300)
            font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                     NameObject("/Subtype"): NameObject("/Type1"),
                                     NameObject("/BaseFont"): NameObject("/Helvetica")})
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
            text = DecodedStreamObject()
            text.set_data(f"BT /F1 22 Tf 30 180 Td ({label}) Tj ET".encode("ascii"))
            page[NameObject("/Contents")] = doc._add_object(text)
        doc.write(stream)
    elif ext == "docx":
        from docx import Document
        doc = Document()
        doc.add_heading(labels[0], 1)
        doc.add_page_break()
        doc.add_heading(labels[1], 1)
        doc.save(stream)
    elif ext == "xlsx":
        from openpyxl import Workbook
        doc = Workbook()
        for sheet, label in zip((doc.active, doc.create_sheet("Second")), labels):
            sheet.column_dimensions["A"].width = 48
            sheet["A1"] = label
        doc.save(stream)
    elif ext == "pptx":
        from pptx import Presentation
        doc = Presentation()
        for label in labels:
            doc.slides.add_slide(doc.slide_layouts[0]).shapes.title.text = label
        doc.save(stream)
    else:
        raise ValueError(ext)
    return stream.getvalue()


def share(c, ext, raw, *, job="", approve=True):
    files = {"file": (f"Test.{ext}", raw, "application/octet-stream")}
    parsed = c.post("/api/knowledge/parse", files=files)
    assert parsed.status_code == 200, parsed.text
    response = c.post("/api/originals", files=files,
                      data=dict(title="试点材料", body=parsed.json()["body"], job=job, partial="true"))
    assert response.status_code == 200, response.text
    item = response.json()
    assert item["status"] == "pending"
    if approve:
        post(c, f"knowledge/{item['id']}/review", action="approve")
    return item["id"]


def page(c, rid, number=1, code=200):
    response = c.get(f"/api/originals/{rid}/preview", params={"page": number})
    assert response.status_code == code, (response.status_code, response.content[:200])
    if code != 200:
        assert "x-pages" not in response.headers and response.headers["content-type"].startswith("application/json")
    return response


def require_tools(ext):
    import preview
    names = ["pdfinfo", "pdftocairo"] + (["soffice"] if ext != "pdf" else [])
    missing = []
    for name in names:
        try:
            preview.binary(name)
        except HTTPException as exc:
            assert exc.status_code == 503
            missing.append(name)
    if missing:
        note = f"Cannot render {ext}: install {', '.join(missing)} and run python tests/test_preview.py"
        if os.getenv("STUDIO_REQUIRE_PREVIEW_TESTS") == "1":
            pytest.fail(note)
        pytest.skip(note)


@pytest.mark.parametrize("ext", ("pdf", "docx", "pptx", "xlsx"))
def test_two_real_pages_return_distinct_nonblank_pngs(browser, ext):
    import preview
    require_tools(ext)
    mgr, reader = browser("layout"), browser()
    learner(mgr, reader)
    raw = synthetic(ext)
    rid = share(mgr, ext, raw)
    images = []
    for number in (1, 2):
        response = page(reader, rid, number)
        assert response.headers["content-type"] == "image/png"
        assert response.headers["x-pages"] == "2"
        assert "no-store" in response.headers["cache-control"]
        with Image.open(io.BytesIO(response.content)) as image:
            assert image.format == "PNG" and max(image.size) == 1680
            gray = image.convert("L")
            lo, hi = gray.getextrema()
            assert hi - lo > 32, f"Page {number} was blank"
            images.append(gray.tobytes())
    assert images[0] != images[1]
    if ext != "pdf":
        assert len(preview._pdf_cache) == 1
    assert mgr.get(f"/api/originals/{rid}").content == raw
    page(reader, rid, 3, 422)
    post(mgr, f"knowledge/{rid}/review", action="archive")
    page(reader, rid, 1, 404)  # A cached PDF must not grant access.


def test_permissions_checked_before_processing_or_cache_hits(browser, monkeypatch):
    import preview
    mgr, other, reader, wrong, visitor = browser("org_a"), browser("org_b"), browser(), browser(), browser()
    learner(mgr, reader, "校对员")
    learner(mgr, wrong, "操作员", "other_reader")
    rid = share(mgr, "docx", synthetic("docx"), job="校对员", approve=False)
    monkeypatch.setattr(preview, "render_pdf", lambda *a: pytest.fail("Unauthorised rendering"))
    page(visitor, rid, code=401)
    page(other, rid, code=404)
    page(reader, rid, code=404)
    post(mgr, f"knowledge/{rid}/review", action="approve")
    page(other, rid, code=404)
    page(wrong, rid, code=404)
    page(reader, rid, number=0, code=422)
    page(reader, rid, number=2001, code=422)
    changed = post(mgr, f"knowledge/{rid}/edit", title="更新版", body="新版本改为另一条说明。")
    if changed["status"] == "pending":
        post(mgr, f"knowledge/{changed['id']}/review", action="approve")
    page(reader, rid, code=404)
    page(reader, changed["id"], code=404)


def test_access_revoked_during_render_drops_result(browser, monkeypatch):
    import preview
    mgr, reader = browser("revocation"), browser()
    learner(mgr, reader)
    rid = share(mgr, "pdf", synthetic("pdf"))
    monkeypatch.setattr(preview, "binary", lambda name: name)
    calls = []
    def revoke(args, folder, *rest, **kw):
        calls.append(args[0])
        if args[0] == "pdfinfo":
            return b"Pages: 2\n"
        post(mgr, f"knowledge/{rid}/review", action="archive")
        out = io.BytesIO()
        Image.new("RGB", (8, 8), "red").save(out, format="PNG")
        return out.getvalue()
    monkeypatch.setattr(preview, "run", revoke)
    page(reader, rid, code=404)
    assert calls == ["pdfinfo", "pdftocairo"]


def test_unavailable_renderer_and_bad_output_leave_download_intact(browser, monkeypatch):
    import preview
    mgr = browser("fallback")
    raw = synthetic("pdf")
    rid = share(mgr, "pdf", raw)
    def absent(name):
        raise HTTPException(503, "缺少本机工具")
    monkeypatch.setattr(preview, "binary", absent)
    page(mgr, rid, code=503)
    monkeypatch.setattr(preview, "binary", lambda name: name)
    monkeypatch.setattr(preview, "run", lambda args, *a: b"Pages: 2\n" if args[0] == "pdfinfo" else b"not an image")
    page(mgr, rid, code=422)
    assert mgr.get(f"/api/originals/{rid}?download=1").content == raw
