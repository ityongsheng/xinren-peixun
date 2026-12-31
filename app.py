from __future__ import annotations
from pathlib import Path
from contextlib import asynccontextmanager
import hashlib,hmac,os,re,secrets,time,json,sqlite3,subprocess,tempfile,shutil,threading
from urllib.parse import urlparse
from fastapi import FastAPI, Request, Response, HTTPException, Depends, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel,Field,ConfigDict
from typing import Literal
from core import BASE,COOKIE,db,pack,current,manager,model_ready,password_hash
import knowledge, practice, providers, training, intake, originals, preview

@asynccontextmanager
async def boot(app):
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript("""
        CREATE TABLE IF NOT EXISTS orgs(id INTEGER PRIMARY KEY,name TEXT,industry TEXT,review TEXT DEFAULT 'smart',ai INTEGER DEFAULT 1,demo INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS members(id INTEGER PRIMARY KEY,org_id INT,name TEXT,username TEXT UNIQUE,secret TEXT,job TEXT,role TEXT,enabled INT DEFAULT 1);
        CREATE TABLE IF NOT EXISTS sessions(sid TEXT PRIMARY KEY,uid INT,expires REAL);
        CREATE TABLE IF NOT EXISTS jobs(org_id INT,job TEXT,modes TEXT,PRIMARY KEY(org_id,job));
        CREATE TABLE IF NOT EXISTS lessons(org_id INT,uid INT,rule INT,done INT DEFAULT 0,tries INT DEFAULT 0,mastered INT DEFAULT 0,PRIMARY KEY(uid,rule));
        CREATE TABLE IF NOT EXISTS checks(org_id INT,uid INT,comment TEXT,ts REAL,coach TEXT);
        """)
        knowledge.init(c)
        originals.init(c)
        practice.init(c)
        providers.init(c)
        training.init(c)
    yield
app=FastAPI(lifespan=boot,docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1','testserver'])
app.include_router(knowledge.router)
app.include_router(practice.router)
app.include_router(providers.router)
app.include_router(training.router)
app.include_router(intake.router)
app.include_router(originals.router)
app.include_router(preview.router)

@app.middleware("http")
async def local_requests(req,call_next):
    if req.method not in ("GET","HEAD"):
        origin=req.headers.get("origin")
        if origin and (urlparse(origin).netloc!=req.headers.get("host") or not origin.startswith(("http://","https://"))):
            return JSONResponse({'detail':'请从本机网站提交'},403)
        if req.headers.get('sec-fetch-site')=='cross-site':
            return JSONResponse({'detail':'请从本机网站提交'},403)
        if int(req.headers.get('content-length') or 0)>14*1024*1024:
            return JSONResponse({'detail':'文件过大，请分段上传'},413)
    resp=await call_next(req)
    resp.headers['Cache-Control']='no-store'
    resp.headers['X-Frame-Options']='DENY'
    resp.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"
    return resp

@app.exception_handler(RequestValidationError)
async def invalid(req,exc):
    err=exc.errors()[0]
    msg={'string_too_short':'请填完整资料，账号至少 3 位，密码至少 8 位','string_too_long':'提交的文字太长，请缩短或分段提交','missing':'请填完整必填项'}.get(err['type'],'请核对输入的内容')
    return JSONResponse({'detail':msg},422)

class Form(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True)
class Login(Form):
    username:str=Field(min_length=3,max_length=60)
    password:str=Field(min_length=8,max_length=150)
class Person(Login):
    name:str=Field(min_length=1,max_length=40)
    job:str=Field(min_length=1,max_length=40)
class Register(Person):
    org:str=Field(min_length=1,max_length=60)
    industry:str='universal'
    job:str=Field(default='新员工',min_length=1,max_length=40)
    review:Literal['smart','all']='smart'
class Job(Form):
    job:str=Field(min_length=1,max_length=40)
    modes:list[Literal['chat','flow']]=Field(min_length=1,max_length=2)
class Prefs(Form):
    review:Literal['smart','all']
    ai:bool
class Feedback(Form):
    uid:int
    comment:str=Field(min_length=1,max_length=600)
class Answer(Form):
    choice:int=Field(ge=0,le=2)

def login(c,res,uid):
    key=secrets.token_urlsafe(32)
    c.execute('DELETE FROM sessions WHERE expires<?',(time.time(),))
    c.execute('INSERT INTO sessions VALUES(?,?,?)',(hashlib.sha256(key.encode()).hexdigest(),uid,time.time()+86400*14))
    res.set_cookie(COOKIE,key,httponly=True,samesite='strict',max_age=86400*14)
    return {'ok':True}

def create_person(c,org,x,role):
    try:
        return c.execute('INSERT INTO members(org_id,name,username,secret,job,role) VALUES(?,?,?,?,?,?)',
                         (org,x.name,x.username.casefold(),password_hash(x.password),x.job,role)).lastrowid
    except sqlite3.IntegrityError:raise HTTPException(409,'此登录名已使用，请换一个')

def register(x,res,demo=False):
    pkg=pack(x.industry)
    with db() as c:
        org=c.execute('INSERT INTO orgs(name,industry,review,demo) VALUES(?,?,?,?)',(x.org,x.industry,x.review,int(demo))).lastrowid
        for j in set(pkg['jobs']+[x.job]):c.execute('INSERT INTO jobs VALUES(?,?,?)',(org,j,'["chat","flow"]'))
        uid=create_person(c,org,x,'manager')
        if demo:
            u=dict(id=uid,name=x.name,org_id=org,org_name=x.org,industry=x.industry,role='manager',job=x.job,review=x.review,ai=False,modes=['chat','flow'])
            for r in pkg['rules'][:3]:knowledge.add_rule(c,u,r['title'],r['body'],r['job'],'示例店 · 岗位手册')
            if x.industry=='food':
                knowledge.add_rule(c,u,'催菜时如何查单','先向顾客致歉，核对桌号和点菜记录，联系后厨确认进度，再回桌告诉顾客并确认是否愿意等候。','服务员','示例店 · 服务流程')
            for title,body in {
                'universal':[('交付指引','由项目负责人确认最终版本，交付专员核对版本号后再发给客户。'),
                             ('资料分级表','工作草稿限内部使用。对外交付使用受控链接，禁止直接发附件。'),
                             ('外发记录模板','交付记录应填写项目、版本号、接收人、发送时间及回执状态。')],
                'food':[('营业时间与包间位置','午餐营业时间为 11:00 至 14:00，晚餐为 17:00 至 21:00。包间在二楼，电梯在前台左侧。'),('催菜和赠菜权限','核实漏单后，先问顾客是否愿意等待。赠菜和免单必须请值班经理批准。')],
                'hotel':[('健身房位置与开放时间','健身房在八楼，出电梯右转，每天 07:00 至 22:00 开放。住客使用房卡进入。'),('房费减免','前台只能记录申请，退房费需要值班经理核准。')],
                'retail':[('试衣间位置','试衣间在收银台后方，等候区有座位。'),('退换审批','先核对购买记录与商品状态，退款交店长确认。')],
                'general':[('服务中心在哪里','服务中心在一楼西侧大厅，营业时间为工作日 09:00 至 18:00。'),('补偿方式','客服记录诉求，补偿需值班经理批准。')]
            }[x.industry]:
                sample = knowledge.add_rule(c,u,title,body,'','企业示例' if x.industry=='universal' else '示例店 · 当班通知')
                if x.industry=='universal' and sample['status']=='pending':
                    c.execute("UPDATE knowledge SET status='active', note='虚构演示资料' WHERE id=? AND org_id=?",(sample['id'],org))
        return login(c,res,uid)

@app.get('/api/packs')
def packs():
    return [{k:x[k] for k in ('name','version','id','jobs')} for x in map(pack,['food','hotel','retail','general'])]
@app.post('/api/register')
def create(x:Register,res:Response):return register(x,res)
@app.post('/api/demo/{industry}')
def demo(industry:str,res:Response):
    pkg=pack(industry)
    return register(Register(org={'universal':'行远协作','food':'松间小馆','hotel':'青屿酒店','retail':'拾光衣坊','general':'南岸服务中心'}[industry]+(' · 体验空间' if industry=='universal' else ' · 体验店'),
        job=pkg['jobs'][0],industry=industry,username='demo-'+secrets.token_hex(10),password=secrets.token_hex(16),name='林老师'),res,True)
@app.post('/api/login')
def signin(x:Login,res:Response):
    with db() as c:
        row=c.execute('SELECT * FROM members WHERE username=? AND enabled=1',(x.username.casefold(),)).fetchone()
        if not row or not hmac.compare_digest(row['secret'],password_hash(x.password,row['secret'].split('.')[0])):raise HTTPException(401,'登录名或密码不正确')
        return login(c,res,row['id'])
@app.post('/api/logout')
def logout(req:Request,res:Response):
    with db() as c:c.execute('DELETE FROM sessions WHERE sid=?',(hashlib.sha256(req.cookies.get(COOKIE,'').encode()).hexdigest(),))
    res.delete_cookie(COOKIE)
    return {'ok':True}
@app.get('/api/me')
def me(u=Depends(current)):
    with db() as c:
        jobs=[dict(job=r['job'],modes=json.loads(r['modes'])) for r in c.execute('SELECT * FROM jobs WHERE org_id=? ORDER BY job',(u['org_id'],))]
    return {**{k:v for k,v in u.items() if k!='cloud_allowed'},'jobs':jobs,'model':model_ready(),'voice':bool(voice_dir()),'pack':pack(u['industry'])['name']}
@app.get('/api/pack')
def template(u=Depends(manager),industry:str=''):
    p=pack(industry or u['industry'])
    return {k:p[k] for k in ['rules','jobs','name','version','questions']}
@app.post('/api/settings')
def settings(x:Prefs,u=Depends(manager)):
    with db() as c:
        c.execute('UPDATE orgs SET review=?,ai=? WHERE id=?',(x.review,int(x.ai),u['org_id']))
        if not x.ai:
            c.execute("UPDATE ai_policy SET scope='local',allowed='[]',changed=? WHERE org_id=?",(time.time(),u['org_id']))
    return {'ok':True}
@app.post('/api/jobs')
def job(x:Job,u=Depends(manager)):
    with db() as c:c.execute('INSERT OR REPLACE INTO jobs VALUES(?,?,?)',(u['org_id'],x.job,json.dumps(sorted(set(x.modes)))))
    return {'ok':True}
@app.post('/api/members')
def invite(x:Person,u=Depends(manager)):
    with db() as c:
        if not c.execute("SELECT 1 FROM jobs WHERE org_id=? AND job=?",(u['org_id'],x.job)).fetchone():raise HTTPException(422,'请选择已配置的岗位')
        return {'id':create_person(c,u['org_id'],x,'learner')}
@app.get('/api/members')
def people(u=Depends(manager)):
    with db() as c:
        return [dict(r) for r in c.execute("""SELECT m.id,m.name,m.job,m.role,m.username,m.enabled,
        (SELECT count(*) FROM lessons l JOIN knowledge k ON k.id=l.rule
        WHERE l.uid=m.id AND l.org_id=m.org_id AND k.org_id=m.org_id AND k.status='active'
        AND (m.role='manager' OR k.job='' OR k.job=m.job) AND l.mastered=1) AS learned
        FROM members m WHERE org_id=? ORDER BY m.id""",(u['org_id'],))]
@app.post('/api/members/{uid}/toggle')
def toggle(uid:int,u=Depends(manager)):
    with db() as c:
        if not c.execute("UPDATE members SET enabled=1-enabled WHERE id=? AND org_id=? AND role='learner'",(uid,u['org_id'])).rowcount:raise HTTPException(404,'没有这个学员')
        c.execute('DELETE FROM sessions WHERE uid=?',(uid,))
    return {'ok':True}
@app.post('/api/feedback')
def coach(x:Feedback,u=Depends(manager)):
    with db() as c:
        if not c.execute("SELECT 1 FROM members WHERE id=? AND org_id=?",(x.uid,u['org_id'])).fetchone():raise HTTPException(404,'学员不存在')
        c.execute('INSERT INTO checks VALUES(?,?,?,?,?)',(u['org_id'],x.uid,x.comment,time.time(),u['name']))
    return {'ok':True}
@app.get('/api/feedback')
def notes(u=Depends(current)):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM checks WHERE org_id=? AND (uid=? OR ?='manager') ORDER BY ts DESC LIMIT 100",(u['org_id'],u['id'],u['role']))]


@app.post('/api/pack/{idx}')
def apply_template(idx:int,u=Depends(manager),industry:str=''):
    x=pack(industry or u['industry'])
    if not (0<=idx<len(x['rules'])):raise HTTPException(404,'没有对应模板')
    r=x['rules'][idx]
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM knowledge WHERE org_id=? AND title=? AND status IN ('pending','active')",(u['org_id'],r['title'])).fetchone():
            raise HTTPException(409,'已有该条目，请在资料库修订')
        if r['job']:
            c.execute('INSERT OR IGNORE INTO jobs VALUES(?,?,?)',(u['org_id'],r['job'],'["chat","flow"]'))
        return knowledge.add_rule(c,u,r['title'],r['body'],r['job'],'行业模板 v'+x['version'],force_review=True)

def lesson_data(c,u,rule):
    row=next((r for r in knowledge.active(c,u) if r['id']==rule),None)
    if not row:raise HTTPException(404,'这份资料已更新或不可见，请回到学习页')
    pieces=[s.strip(' #*-\t') for s in re.split('[。！？\n；]',row['body']) if len(s.strip())>=4]
    quote=next((s for s in pieces if len(s)>=10),row['body'])[:135]
    terms=re.findall(r'\d+[:：]\d+|\d+[元分钟层折天楼次]+|值班经理|负责人|收银员|店长|服务员|前台|顾客|[一二三四五六七八九十]+[楼层]|核对|核实|确认|请示|不能|需要|禁止|登记|出示|反馈|约定',quote)
    term=terms[0] if terms else quote[-min(5,max(1,len(quote)//3)):]
    distractors=[s for s in ['自行决定','无需核实','直接承诺','等待通知','顾客自行处理','当班负责人','立即办理','联系同事'] if s not in quote]
    if term[0].isdigit():
        distractors=[re.sub(r'\d+',lambda m:str(int(m[0])+n),term,count=1) for n in (1,2)] if len(term)<18 else distractors
    opts=[term]+distractors[:2]
    import random
    random.Random(str(rule)+str(u['id'])).shuffle(opts)
    return dict(prompt=quote.replace(term,'〔　〕',1),choices=opts),opts.index(term),quote
@app.get('/api/lessons')
def lessons(u=Depends(current)):
    with db() as c:
        history={r['rule']:dict(r) for r in c.execute("SELECT * FROM lessons WHERE uid=? AND org_id=?",(u['id'],u['org_id']))}
        return [{**r,'history':history.get(r['id'])} for r in knowledge.active(c,u)]
@app.get('/api/lessons/{rule}')
def quiz(rule:int,u=Depends(current)):
    with db() as c:return lesson_data(c,u,rule)[0]
@app.post('/api/lessons/{rule}')
def answer(rule:int,x:Answer,u=Depends(current)):
    with db() as c:
        _,correct,quote=lesson_data(c,u,rule)
        good=correct==x.choice
        c.execute("""INSERT INTO lessons VALUES(?,?,?,1,1,?) ON CONFLICT(uid,rule)
        DO UPDATE SET tries=tries+1,mastered=excluded.mastered""",(u['org_id'],u['id'],rule,int(good)))
        return {'ok':good,'quote':quote}
def voice_dir():
    cache=Path.home()/'.cache/huggingface/hub/models--mlx-community--whisper-small-mlx/snapshots'
    return next((p.parent for p in cache.glob('*/weights.npz') if p.is_file()),None) if Path('/usr/local/bin/python3').exists() and shutil.which('ffmpeg') else None
speech_lock=threading.Lock()
@app.post('/api/voice')
def transcribe(file:UploadFile,u=Depends(current)):
    directory=voice_dir()
    if not directory: raise HTTPException(503,'本机缺少语音模型，可用键盘听写')
    data=file.file.read(12582913)
    if not data or len(data)>12582912:raise HTTPException(422,'录音为空或超过 12 MB')
    if not speech_lock.acquire(blocking=False): raise HTTPException(409,'另一段录音正在转写，请稍后重试')
    try:
        with tempfile.TemporaryDirectory(prefix='onboard-voice-') as folder:
            out=Path(folder)/'sample.wav'
            subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-protocol_whitelist','pipe','-i','pipe:0','-t','90','-vn','-ar','16000','-ac','1',str(out)],input=data,capture_output=True,timeout=20,check=True)
            terms={'food':'催菜、漏单、口味、不辣、退菜、免单、赠菜','hotel':'健身房、房卡、礼宾、延迟退房','retail':'导购、吊牌、面料、试穿、退换货','general':'客服、预约、工单、交接'}
            prompt='普通话，简体中文。'+u['org_name'].split(' · ')[0]+'、'+terms.get(u['industry'],'交接、流程、确认、复核、项目、文件、负责人')+'。'
            code="import sys,mlx_whisper;print(mlx_whisper.transcribe(sys.argv[1],path_or_hf_repo=sys.argv[2],language='zh',initial_prompt=sys.argv[3],verbose=None)['text'])"
            p=subprocess.run(['/usr/local/bin/python3','-c',code,str(out),str(directory),prompt],capture_output=True,check=True,text=True,timeout=100,
                env={'PATH':os.environ['PATH'],'HOME':str(Path.home()),'HF_HUB_OFFLINE':'1','PYTHONUTF8':'1'})
            text=p.stdout.strip().splitlines()
            if not text:raise HTTPException(422,'没有听到内容，请重录或输入文字')
            return {'text':text[-1]}
    except (OSError,subprocess.SubprocessError):raise HTTPException(422,'录音识别失败，请重试或使用键盘听写')
    finally:speech_lock.release()
@app.get('/api/health')
def health():return {'service':'onboard-studio','version':'3.0','model':model_ready(),'voice':bool(voice_dir())}
app.mount('/',StaticFiles(directory=os.getenv('STUDIO_WEB',str(BASE/'web')),html=True),name='web')
