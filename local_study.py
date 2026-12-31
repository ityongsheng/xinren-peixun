"""Dedicated Mac study launcher. Run as a separate process, never mount on the main app."""
from contextlib import closing, contextmanager
import fcntl
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB = DATA / "hotel-local.db"
LINK = DATA / ".hotel-study-link"
GUARD = DATA / ".hotel-study-lock"
INSTANCE = DATA / ".hotel-study-instance"
HOST, PORT = "127.0.0.1", 8797
ORIGIN = f"http://{HOST}:{PORT}"
COOKIE = "studio_study"
TICKET_TTL = 180
SESSION_TTL = 8 * 3600
# Only the pre-provisioned reader can enter. There is no HTTP ticket issuer.
READER = 1
READ_ACTION = re.compile(
    r"/api/(?:logout|ask|voice|lessons/\d+|units/\d+/(?:learn|explain)|"
    r"practice/(?:start|\d+/(?:turn|finish)))"
)


def isolate():
    os.umask(0o077)
    os.environ.update(STUDIO_DB=str(DB), STUDIO_COOKIE_NAME=COOKIE,
                      STUDIO_WEB=str(ROOT / "web"), STUDIO_CLOUD_ORGS="none",
                      STUDIO_GLOBAL_DAILY_CALLS="0", HF_HUB_OFFLINE="1",
                      TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    os.environ.pop("DEEPSEEK_API_KEY", None)


def reader_present(c):
    return bool(c.execute("""SELECT 1 FROM members m JOIN orgs o ON o.id=m.org_id
           WHERE m.id=? AND m.enabled=1 AND m.role='manager'""", (READER,)).fetchone())


def prepared():
    if DATA.is_symlink() or DB.is_symlink() or not DB.is_file():
        return False
    # Never open, initialise or migrate the main studio database.
    if (DATA / "studio.db").exists() and DB.samefile(DATA / "studio.db"):
        return False
    try:
        with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True, timeout=2)) as c:
            return reader_present(c)
    except sqlite3.Error:
        return False


@contextmanager
def ticket_lock():
    fd = os.open(GUARD, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def write_private(path, value):
    # Replace the whole file under the lock. A half-written URL is never visible.
    with tempfile.NamedTemporaryFile(mode="w", dir=DATA, prefix=".study-", delete=False) as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(value)
    os.replace(f.name, path)


def mint():
    with ticket_lock():
        link = ORIGIN + "/#study=" + secrets.token_urlsafe(32)
        write_private(LINK, link)
        return link


def consume(ticket):
    if not isinstance(ticket, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", ticket):
        return False
    with ticket_lock():
        try:
            fd = os.open(LINK, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as f:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    return False
                if not 0 <= time.time() - info.st_mtime <= TICKET_TTL:
                    LINK.unlink(missing_ok=True)
                    return False
                value = f.read(256)
        except OSError:
            return False
        if not hmac.compare_digest(value, (ORIGIN + "/#study=" + ticket).encode()):
            return False
        LINK.unlink()
        return True


def study_service(instance_id):
    # This factory is invoked only by our isolated subprocess.
    isolate()
    import core
    if core.DB != DB or core.COOKIE != COOKIE:
        raise RuntimeError("请单独启动酒店资料阅读服务。")
    import app
    import providers
    from fastapi.responses import JSONResponse
    from starlette.concurrency import run_in_threadpool

    # Prevent cloud access even if the prepared DB carries a stray cloud policy
    # or a key exists elsewhere on the machine. The optional local model still works.
    providers.policy = lambda c, org: {"scope": "local", "allowed": [], "quota": 0}
    providers.available = lambda: False
    providers.generate = lambda *args, **kwargs: None
    providers.org_enabled = lambda org: False
    sessions = {}

    def error(status, message):
        return JSONResponse({"detail": message}, status_code=status)

    def unlock(ticket):
        if not consume(ticket):
            return error(401, "入口已过期或已使用。请在本机重新打开酒店资料。")
        key = secrets.token_urlsafe(32)
        digest = hashlib.sha256(key.encode()).hexdigest()
        expires = time.time() + SESSION_TTL
        with core.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if not reader_present(c):
                return error(403, "本机资料账号未启用。")
            c.execute("DELETE FROM sessions WHERE uid=? AND expires<=?", (READER, time.time()))
            c.execute("INSERT INTO sessions(sid,uid,expires) VALUES(?,?,?)", (digest, READER, expires))
        sessions[digest] = expires
        reply = JSONResponse({"ok": True})
        reply.set_cookie(COOKIE, key, httponly=True, samesite="strict", max_age=SESSION_TTL)
        return reply

    async def handle(request, call_next):
        if (not request.client or request.client.host != HOST
                or request.headers.get("host") != f"{HOST}:{PORT}"):
            return error(403, "此入口仅限当前电脑。")
        path = request.scope["path"].rstrip("/") or "/"
        if request.headers.get("origin", ORIGIN) != ORIGIN:
            return error(403, "请从本机阅读页面访问。")
        if path.startswith("/api/") and request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
            return error(403, "请从同一个本机阅读页面访问。")
        if request.method == "GET" and path == "/api/study/state":
            return JSONResponse({"ready": True}, headers={"X-Study-Instance": instance_id})
        if request.method == "POST" and path == "/api/study/unlock":
            if request.headers.get("content-type", "").partition(";")[0].lower().strip() != "application/json":
                return error(415, "请使用本机启动入口。")
            length = request.headers.get("content-length", "")
            if not re.fullmatch(r"[0-9]{1,4}", length) or not 0 < int(length) <= 1024:
                return error(400, "入口信息无效。")
            try:
                body = await request.json()
            except (UnicodeError, ValueError):
                return error(400, "入口信息无效。")
            ticket = body.get("ticket") if isinstance(body, dict) else None
            return await run_in_threadpool(unlock, ticket)
        if request.method not in {"GET", "HEAD"} and (
                request.method != "POST" or not READ_ACTION.fullmatch(path)):
            return error(403, "独立阅读空间不开放此操作。")
        if path.startswith("/api/") and path not in {"/api/health", "/api/packs"}:
            key = request.cookies.get(COOKIE, "")
            digest = hashlib.sha256(key.encode()).hexdigest()
            # Cookies inherited from an imported database are never sufficient.
            if sessions.get(digest, 0) <= time.time():
                sessions.pop(digest, None)
                return error(401, "请通过本机酒店资料入口进入。")
            if path == "/api/logout" and request.method == "POST":
                sessions.pop(digest, None)
        return await call_next(request)

    @app.app.middleware("http")
    async def local_only(request, call_next):
        response = await handle(request, call_next)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return app.app


def ready():
    """Only reuse an instance belonging to this installation, not an arbitrary listener."""
    conn = http.client.HTTPConnection(HOST, PORT, timeout=1)
    try:
        conn.request("GET", "/api/study/state")
        response = conn.getresponse()
        return (response.status == 200 and INSTANCE.is_file() and not INSTANCE.is_symlink()
                and INSTANCE.read_text() == response.getheader("X-Study-Instance")
                and json.loads(response.read(256)) == {"ready": True})
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        conn.close()


def serve():
    import uvicorn
    import socket
    # Bind before writing the instance marker so a second launcher cannot
    # invalidate the running server by racing it on startup.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, PORT))
        sock.listen()
        marker = secrets.token_hex(24)
        application = study_service(marker)
        write_private(INSTANCE, marker)
        config = uvicorn.Config(application, host=HOST, port=PORT, proxy_headers=False,
                                access_log=False, log_level="warning", ws="none")
        uvicorn.Server(config).run(sockets=[sock])


def launch():
    if not ready():
        proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve"],
                                cwd=ROOT, start_new_session=True, close_fds=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            if ready():
                break
            if proc.poll() is not None:
                break
            time.sleep(0.12)
        if not ready():
            raise SystemExit("阅读服务未启动，请检查本机端口 8797 和项目运行环境。")
    link = mint()
    if os.environ.get("STUDIO_HEADLESS") == "1":
        print("酒店资料阅读服务已就绪。一次性入口已写入 data/.hotel-study-link，3 分钟内有效。")
    elif subprocess.run(["/usr/bin/open", link], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        raise SystemExit("无法打开本机页面，请重新双击启动命令。")
    else:
        print("已打开酒店资料。入口仅在这台电脑上使用，结束后请退出登录。")


if __name__ == "__main__":
    isolate()
    if not prepared():
        raise SystemExit("独立酒店资料库尚未准备好，已停止。请先确认资料库和本机资料账号已就绪。")
    if sys.argv[1:] == ["--serve"]:
        serve()
    elif not sys.argv[1:]:
        launch()
    else:
        raise SystemExit("请从“打开酒店资料.command”启动。")
