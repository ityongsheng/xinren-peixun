"""Opt-in, billable live check with bundled fictional texts only."""
import os,sys,tempfile,secrets
from pathlib import Path
from fastapi.testclient import TestClient
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
if __name__ != "__main__" or "--live" not in sys.argv:
    raise SystemExit('Add --live to use the configured DeepSeek API with the synthetic examples.')
os.environ.pop("STUDIO_OFFLINE_RULES",None)
with tempfile.TemporaryDirectory(prefix="studio-deepseek-") as folder:
    os.environ['STUDIO_DB']=str(Path(folder)/'example.db')
    import app,core
    core.MODEL=Path(folder)/'no-local-model'
    with TestClient(app.app) as c:
        def post(route,**data):
            r=c.post('/api/'+route,json=data)
            assert r.status_code==200,(route,r.status_code,r.text[:260])
            return r.json()
        def get(route):return c.get('/api/'+route).json()
        post('register',org="示例企业",name="模拟用户",username="isolated",password=secrets.token_urlsafe())
        samples=[]
        for name,text in [
            ('交付指引','由项目负责人确认最终版本，交付专员核对版本号后再发给客户。'),
            ('资料分级表','工作草稿限内部使用。对外交付使用受控链接，禁止直接发附件。'),
            ('外发记录模板','交付记录应填写项目、版本号、接收人、发送时间及回执状态。')]:
            r=c.post('/api/knowledge/parse',files={'file':(name+'.txt',text.encode())})
            assert r.status_code==200
            samples.append(r.json())
        entries=post('intake',entries=samples)['items']
        for row in entries:
            if row['status']=='pending':post('knowledge/%s/review'%row['id'],action='approve')
        active=[row['id'] for row in get('ai')['sources']]
        assert len(active)==3
        post('ai',scope='all',consent=True,allowed=active,quota=8)
        path=post('course/generate',focus='学会独立交付工作文件，核实规则并记录结果')
        print('PLAN',path['engine'],[(x['title'],x['method'],x.get('provider'),len(x['sources'])) for x in path['units']])
        print('API',get('ai')['usage'],get('ai')['last'])
        post('course/%s/publish'%path['id'],rev=path['rev'])
        q=post('ask',smart=True,question='外发文件由谁确认最终版本，如何分享，发完要登记什么？')
        print('ANSWER',q['answer'],q['mode'],[r['title'] for r in q['citations']])
        g=post('ask',smart=True,question='项目负责人请假时，谁能代审？')
        print('GAP',g['answer'],g.get('gap_id'))
        assert not g['grounded']
        for item in path['units']:
            if item['method']=='talk':
                x=post('units/%s/learn'%item['id'],text='不能先发草稿，要由项目负责人确认最终版本，核对版本号后发受控链接，登记接收人、版本和回执状态。')
                print('COACH',x)
                break
        for item in path['units']:
            if item['method']=='practice':
                x=post('practice/start',scenario_id='unit:'+str(item['id']),mode='flow',difficulty='hard')
                print('PRACTICE',x.get('provider'),x['messages'][0])
                break
        a=get('ai')
        print('USAGE',a['usage'])
        assert a['usage']['calls']>=2 and not a['usage']['errors']
        assert path['engine']!='local' and q['grounded'] and len({r['id'] for r in q['citations']})==3
