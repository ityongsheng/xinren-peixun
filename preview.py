"""Read-only layout previews, rendered locally from an authorised file version."""
import io
import os
from collections import OrderedDict
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from core import current
from originals import authorized_original

router=APIRouter(prefix="/api")
_render=threading.Lock()
_pdf_cache=OrderedDict()
_MAX_CACHE=40*1024*1024


def binary(name):
    deps=Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies"
    choices=[shutil.which(name),Path("/opt/homebrew/bin")/name,Path("/usr/local/bin")/name,
             deps/"bin/override"/name,deps/"native/poppler/poppler/bin"/name]
    if name=="soffice":
        choices.append(Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"))
    for item in choices:
        if item and Path(item).is_file() and os.access(item,os.X_OK):
            return str(item)
    raise HTTPException(503,"这台电脑缺少预览工具，请下载原件。")


def run(args,folder,seconds=18):
    # Do not inherit cloud credentials or the user's Office profile.
    env={k:v for k,v in os.environ.items() if k in ("LANG","LC_CTYPE","PATH","SYSTEMROOT")}
    env.update(HOME=folder,TMPDIR=folder,SAL_USE_VCLPLUGIN="svp")
    if Path("/System/Library/Fonts").exists():
        fonts=Path(folder)/"fonts.conf"
        fonts.write_text('<fontconfig><dir>/System/Library/Fonts</dir><cachedir prefix="xdg">fontconfig</cachedir>'
                         '<alias><family>Microsoft YaHei</family><prefer><family>Hiragino Sans GB</family></prefer></alias></fontconfig>')
        env['FONTCONFIG_FILE']=str(fonts)
    return subprocess.run(args,cwd=folder,timeout=seconds,check=True,env=env,
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout


def local_office(raw):
    with ZipFile(io.BytesIO(raw)) as package:
        for item in package.infolist():
            if item.is_dir():
                continue
            path=item.filename.lower()
            if any(x in path for x in ("vbaproject","/embeddings/","/externallinks/","/activex/","/connections.xml")):
                return False
            if path.endswith(".rels") and re.search(rb"""TargetMode\s*=\s*["']External""",package.read(item),re.I):
                from xml.etree.ElementTree import fromstring
                if any(n.get("TargetMode","").lower()=="external" and not n.get("Type","").endswith("/hyperlink")
                       for n in fromstring(package.read(item))):
                    return False
            if path.endswith(".xml") and re.search(rb'\b(?:DDEAUTO|WEBSERVICE|INCLUDEPICTURE|INCLUDETEXT|RTD\(|FILTERXML\()',package.read(item),re.I):
                return False
    return True


def render_pdf(file, folder):
    ext=Path(file["filename"]).suffix.lower()
    if ext==".pdf":
        return file["content"]
    if ext not in {".docx",".xlsx",".pptx"}:
        raise HTTPException(422,"请打开文字版或下载原件。")
    key=file["org_id"],file["knowledge_id"],file["sha256"]
    if key in _pdf_cache:
        _pdf_cache.move_to_end(key)
        return _pdf_cache[key]
    if not local_office(file["content"]):
        raise HTTPException(422,"文件含外部内容或嵌入对象，无法预览。可查看文字版。")
    source=Path(folder)/("document"+ext)
    if ext==".pptx":
        # Normalise non-standard XML prefixes in the transient rendering copy.
        from pptx import Presentation
        Presentation(io.BytesIO(file["content"])).save(str(source))
    else:
        source.write_bytes(file["content"])
    profile=Path(folder)/"profile"
    (profile/"user").mkdir(parents=True)
    (profile/"user/registrymodifications.xcu").write_text(
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
        '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
        '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item></oor:items>')
    run([binary("soffice"),"-env:UserInstallation="+profile.as_uri(),"--headless","--norestore",
         "--nodefault","--nofirststartwizard","--convert-to","pdf","--outdir",folder,str(source)],folder,40)
    output=source.with_suffix(".pdf")
    if not output.is_file() or output.stat().st_size>_MAX_CACHE:
        raise HTTPException(422,"文件排版预览不可用，请下载原件。")
    pdf=output.read_bytes()
    _pdf_cache[key]=pdf
    while sum(map(len,_pdf_cache.values()))>_MAX_CACHE or len(_pdf_cache)>6:
        _pdf_cache.popitem(last=False)
    return pdf


@router.get("/originals/{knowledge_id}/preview")
def show_page(knowledge_id:int,page:int=Query(1,ge=1,le=2000),u=Depends(current)):
    with _render:
        file=authorized_original(knowledge_id,u)
        try:
            with tempfile.TemporaryDirectory(prefix="studio-layout-") as folder:
                path=Path(folder)/"preview.pdf"
                path.write_bytes(render_pdf(file,folder))
                info=run([binary("pdfinfo"),str(path)],folder)
                count=int(re.search(rb"(?m)^Pages:\s+(\d+)",info).group(1))
                if page>count or count>2000:
                    raise HTTPException(422,"超出可预览范围，请下载原件。")
                image=run([binary("pdftocairo"),"-png","-singlefile","-scale-to","1680",
                           "-f",str(page),"-l",str(page),str(path),"-"],folder)
                if not image.startswith(b"\x89PNG"):
                    raise ValueError()
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(422,"本机无法显示这一页，可切换到文字版或下载原件。") from None
        latest=authorized_original(knowledge_id,u)
        if latest["sha256"]!=file["sha256"]:
            raise HTTPException(409,"文件版本已更新，请重新打开。")
        return Response(image,media_type="image/png",headers={"X-Pages":str(count),"Cache-Control":"private, no-store"})
