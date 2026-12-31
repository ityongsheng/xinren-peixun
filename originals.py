"""Opt-in, immutable originals bound to one authorised knowledge version."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
import re
from urllib.parse import quote
import zipfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from core import current, db, manager
import intake
import knowledge

router = APIRouter(prefix="/api")
_MIME = {
    ".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/plain", ".csv": "text/csv",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
_OFFICE = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml", ".pptx": "ppt/presentation.xml"}
_META = ("filename", "size", "mime", "sha256")


def init(c):
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS knowledge_org_version ON knowledge(org_id,id)")
    c.execute("""CREATE TABLE IF NOT EXISTS originals (
        org_id INTEGER NOT NULL, knowledge_id INTEGER NOT NULL, filename TEXT NOT NULL,
        size INTEGER NOT NULL CHECK(size>0 AND size=length(content)), mime TEXT NOT NULL,
        content BLOB NOT NULL, sha256 TEXT NOT NULL CHECK(length(sha256)=64),
        PRIMARY KEY(org_id,knowledge_id),
        FOREIGN KEY(org_id,knowledge_id) REFERENCES knowledge(org_id,id))""")


def _reject():
    raise HTTPException(422, "原件类型与内容不符或包含不适合共享的内容，请另存为普通文档或仅导入正文。")


def _filename(value):
    name = (value or "").replace("\\", "/").split("/")[-1]
    ext = Path(name).suffix.lower()
    # Never trust multipart media types, client paths or direction overrides.
    if (not name.isprintable() or len(name) > 255 or ext not in _MIME
            or name != name.strip() or ":" in name or name.startswith(".")):
        _reject()
    return name, ext


def _check_pdf(raw):
    """Inspect the parsed graph so compressed or escaped action names are visible."""
    from pypdf import PdfReader
    from pypdf.generic import IndirectObject
    if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF"):
        _reject()
    doc = PdfReader(io.BytesIO(raw))
    seen, stack = set(), [doc.trailer]
    blocked = {"/JS", "/JavaScript", "/EmbeddedFiles", "/RichMediaContent", "/AA", "/XFA", "/EF"}
    while stack:
        value = stack.pop()
        if isinstance(value, IndirectObject):
            key = value.idnum, value.generation
            if key in seen:
                continue
            if len(seen) >= 50000:
                _reject()
            seen.add(key)
            value = value.get_object()
        if isinstance(value, dict):
            if blocked.intersection(value.keys()) or str(value.get("/S", "")) in (
                    "/JavaScript", "/Launch", "/SubmitForm", "/ImportData", "/GoToR"):
                _reject()
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)


def _check_office(raw, ext):
    # knowledge.parse_document already checked expansion limits, macros, XML
    # entities and encryption. Recheck the package family before sharing bytes.
    if not raw.startswith(b"PK\x03\x04"):
        _reject()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        if (_OFFICE[ext] not in names or "[Content_Types].xml" not in names
                or len(set(names)) != len(names)):
            _reject()
        for member in archive.infolist():
            key = member.filename
            if ".." in key.split("/") or "\\" in key or key.startswith("/"):
                _reject()
            # Some Office writers create empty scaffolding directories even
            # when the document has no embedded objects or ActiveX controls.
            if member.is_dir() and not member.file_size:
                continue
            lower = key.lower()
            if ("/embeddings/" in lower or "/activex/" in lower
                    or lower.endswith((".exe", ".bat", ".cmd", ".js", ".vbs", ".dll", ".ps1"))):
                _reject()
        types = archive.read("[Content_Types].xml").lower().replace(b"\x00", b"")
        if b"macroenabled" in types or b"vbaproject" in types:
            _reject()


def _verify(raw, ext, warnings):
    try:
        if ext == ".pdf":
            _check_pdf(raw)
        elif ext in _OFFICE:
            if any("隐藏" in warning for warning in warnings):
                raise HTTPException(422, "原件有隐藏内容，请先移除隐藏页或仅导入可见正文。")
            _check_office(raw, ext)
        else:
            text = knowledge._plain(raw).lstrip()
            if re.match(r"(?:%PDF-|PK\x03\x04|<!doctype\s+html|<(?:html|svg|script|iframe)\b|#!\s*/)", text, re.I):
                _reject()
    except HTTPException:
        raise
    except Exception:
        _reject()


def _match_existing(c, u, doc, duplicate):
    """Only attach to a single exact match, never to a fuzzy deduplication hit."""
    rows = c.execute("""SELECT k.* FROM knowledge k WHERE k.org_id=? AND k.job=?
        AND k.status IN ('active','pending') AND k.title=? AND k.body=?""",
        (u["org_id"], doc.job, doc.title, doc.body)).fetchall()
    if len(rows) != 1 or (rows[0]["filename"] and rows[0]["filename"] != doc.filename) or c.execute(
            "SELECT 1 FROM originals WHERE org_id=? AND knowledge_id=?",
            (u["org_id"], rows[0]["id"])).fetchone():
        return duplicate
    row = knowledge._public(dict(rows[0]), knowledge._available(c, u))
    return {key: row[key] for key in ("id", "title", "status", "reason", "topics", "conflicts", "category")}


@router.post("/originals")
def share(file: UploadFile = File(...), title: str = Form(..., min_length=1, max_length=150),
          body: str = Form(...), job: str = Form("", max_length=40), partial: bool = Form(False),
          u=Depends(manager)):
    filename, ext = _filename(file.filename)
    # Re-use the same server parser and its limits. A caller cannot turn edited
    # or redacted text into an authorisation to distribute the full original.
    parsed = knowledge.parse_document(file, u)
    text = parsed["body"].strip()
    # Browsers encode each multipart text field with CRLF line endings.
    if body.strip() not in (text, re.sub(r"\r\n|\r|\n", "\r\n", text)):
        raise HTTPException(422, "正文与原件不一致。修改或脱敏后请仅导入正文，或重新上传对应的原件。")
    file.file.seek(0)
    raw = file.file.read(knowledge.MAX_FILE + 1)
    warnings = parsed.get("warnings", [])
    _verify(raw, ext, warnings)
    doc = intake.Source(title=knowledge._required(title, "标题", 150), body=text, job=job.strip(),
                        filename=filename, source="upload", partial=bool(warnings or partial))
    info = dict(filename=filename, size=len(raw), mime=_MIME[ext], sha256=hashlib.sha256(raw).hexdigest())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        account = c.execute("""SELECT o.review FROM orgs o JOIN members m ON m.org_id=o.id
            WHERE m.id=? AND o.id=? AND m.role='manager' AND m.enabled=1""",
            (u["id"], u["org_id"])).fetchone()
        if not account:
            raise HTTPException(403, "当前账号不能共享原件。")
        item = intake.save_entries(c, [doc], dict(u, review=account["review"]))[0]
        if item["status"] == "duplicate":
            item = _match_existing(c, u, doc, item)
            if item["status"] == "duplicate":
                return dict(item, original_added=False)
        c.execute("""INSERT INTO originals(org_id,knowledge_id,filename,size,mime,content,sha256)
            VALUES(?,?,?,?,?,?,?)""",
            (u["org_id"], item["id"], filename, len(raw), _MIME[ext], raw, info["sha256"]))
        return dict(item, original=info, original_added=True)


_ACCESS = """
    FROM originals o JOIN knowledge k ON k.org_id=o.org_id AND k.id=o.knowledge_id
    JOIN members m ON m.org_id=o.org_id
    WHERE o.org_id=? AND m.id=? AND m.enabled=1 AND m.role=? AND m.job=?
    AND (m.role='manager' OR (m.role='learner' AND k.status='active' AND (k.job='' OR k.job=m.job)))
"""


def _identity(u):
    return u["org_id"], u["id"], u["role"], u["job"]


def metadata(c, u):
    """Retrieve only authorised metadata without reading binary document columns."""
    rows = c.execute("SELECT o.knowledge_id,o.filename,o.size,o.mime,o.sha256 " + _ACCESS, _identity(u))
    return {row["knowledge_id"]: {key: row[key] for key in _META} for row in rows}


def authorized_original(knowledge_id, u):
    if not 0 < knowledge_id < 2**63:
        raise HTTPException(404, "找不到可查看的原件。")
    with db() as c:
        row = c.execute("SELECT o.*,k.title,k.version,k.job,k.status " + _ACCESS +
                        " AND o.knowledge_id=?", (*_identity(u), knowledge_id)).fetchone()
    if not row:
        raise HTTPException(404, "找不到可查看的原件。")
    _, ext = _filename(row["filename"])
    if (row["mime"] != _MIME[ext] or len(row["content"]) != row["size"]
            or hashlib.sha256(row["content"]).hexdigest() != row["sha256"]):
        raise HTTPException(409, "原件校验失败，请联系企业负责人核对备份。")
    return dict(row)


@router.get("/originals/{knowledge_id}")
def fetch(knowledge_id: int, download: bool = False, u=Depends(current)):
    item = authorized_original(knowledge_id, u)
    raw, mime, name = item["content"], item["mime"], item["filename"]
    style = "inline" if not download and mime in ("application/pdf", "text/plain") else "attachment"
    headers = {
        "Cache-Control": "private, no-store",
        "Content-Disposition": f"{style}; filename*=UTF-8''{quote(name, safe='')}",
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin",
        "Referrer-Policy": "no-referrer",
    }
    if mime.startswith("text/"):
        try:
            raw.decode("utf-8-sig")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "gb18030"
        mime += "; charset=" + encoding
    headers["Content-Type"] = mime
    return Response(content=raw, headers=headers)
