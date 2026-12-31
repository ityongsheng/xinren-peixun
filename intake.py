"""Reviewed text intake, shared with the opt-in original document endpoint."""
from typing import Literal
import re
import unicodedata

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from core import db, manager
import knowledge

router = APIRouter(prefix='/api')


class Source(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1, max_length=60000)
    job: str = Field(default='', max_length=40)
    filename: str = Field(default='', max_length=255)
    source: Literal['manual','upload'] = 'upload'
    partial: bool = False


class Batch(BaseModel):
    entries: list[Source] = Field(min_length=1, max_length=50)


def norm(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))


def save_entries(c, entries, u):
    """Validate jobs and deduplicate within the caller's transaction."""
    knowledge._lock(c)
    org = u['org_id']
    jobs = {row[0] for row in c.execute('SELECT job FROM jobs WHERE org_id=?',(org,))}
    existing = {(r['job'],norm(r['body'])):(r['id'],r['title']) for r in c.execute(
        "SELECT id,job,body,title FROM knowledge WHERE status IN ('active','pending') AND org_id=?", (org,))}
    items = []
    for doc in entries:
        if doc.job and doc.job not in jobs:
            raise HTTPException(422,'请先添加相应岗位，或选择全部岗位')
        key = doc.job,norm(doc.body)
        if key in existing:
            number,title = existing[key]
            items.append(dict(status='duplicate', title=doc.title,id=number,reason='正文与《'+title+'》相同'))
            continue
        name = doc.filename.replace('\\','/').split('/')[-1]
        result = knowledge._insert(c,u,doc.title,doc.body,doc.job,doc.source,force_review=doc.partial,filename=name)
        if doc.partial:
            result['reason'] = '部分内容未能完整提取，核对原件后再通过。'+result['reason']
            c.execute("UPDATE knowledge SET reason=? WHERE id=?",(result['reason'],result['id']))
        items.append({k:result[k] for k in ['id','title','status','reason','topics','conflicts','category']})
        existing[key] = (result['id'],result['title'])
    return items


@router.post('/intake')
def commit(x: Batch, u=Depends(manager)):
    with db() as c:
        return {'items':save_entries(c,x.entries,u)}
