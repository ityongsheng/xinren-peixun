"""End-to-end local MLX check with a temporary database and synthetic data.
Run on Apple Silicon with .venv/bin/python tests/smoke_model.py [--voice].
"""
import os, subprocess, sys, tempfile, time
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory(prefix="studio-model-") as folder:
    os.environ["STUDIO_DB"] = str(Path(folder) / "demo.db")
    os.environ.pop("STUDIO_OFFLINE_RULES", None)
    os.environ["HF_HUB_OFFLINE"]="1"
    import app
    with TestClient(app.app) as c:
        print('health',c.get('/api/health').json())
        def post(path,**kwargs):
            r=c.post('/api/'+path,json=kwargs)
            assert r.status_code==200,r.text[:300]
            return r.json()
        post('demo/hotel')
        t=time.time()
        first=post('ask',question='健身房在哪里？')
        print('hotel',first)
        assert '八楼' in first['answer'] and first['mode']=='ai'
        ctx=first['citations'][0]['id']
        r=post('ask',question='那几点关门呢？',context_id=ctx)
        print('follow',r)
        assert '22:00' in r['answer']
        assert not post('ask',question='那能带小孩吗？',context_id=ctx)['grounded']
        q=post('interview',job='前台',topic='早餐临时打包',turns=[dict(question='第一步怎么做？',answer='先问客人住哪个房间，核对一下订房记录。')])
        print('interview',q)
        x=post('practice/start',scenario_id='rule:'+str(ctx),mode='flow',difficulty='hard')
        print('hotelplay',x['engine'],x['messages'][0])
        session='practice/'+str(x['id'])
        x=post(session+'/turn',text='您好，健身房在五楼，直接去吧。')
        print('bad',x['mood'],x['messages'][-1])
        result=post(session+'/finish')
        print('score',result['score'],result['report']['improve'])
        assert result['score']<=55
        old=post('knowledge/'+str(ctx)+'/edit',title='健身房位置',body='健身房在六楼，每天 07:00 至 21:00 开放。',job='')
        if old['status']=='pending':
            post('knowledge/'+str(old['id'])+'/review',action='approve')
        new=post('ask',question='健身房在哪里？')
        assert '六楼' in new['answer'] and '八楼' not in new['answer']
        assert c.get('/api/'+session).json()['stale']
        print('version',new)
        if "--voice" in sys.argv:
            sample=Path(folder) / "voice.aiff"
            subprocess.run(["say","-v","Tingting","-o",str(sample),"您好，欢迎入住青屿酒店，健身房在八楼。"],check=True)
            r=c.post('/api/voice',files={'file':('voice.aiff',sample.read_bytes())})
            print('voice', r.text)
            assert r.status_code == 200 and "健身房在八楼" in r.json()["text"]
        post('demo/food')
        x=post('practice/start',scenario_id='pack:late',mode='flow',difficulty='hard')
        assert x['engine']=='ai'
        print('customer',x['engine'],x['messages'][0])
        session='practice/'+str(x['id'])
        x=post(session+'/turn',text='对不起让您久等了，您说的是哪道菜？我先查一下点菜单。')
        print('askback',x['engine'],x['messages'][-1])
        for a in x['actions']:x=post(session+'/turn',action=a['id'])
        x=post(session+'/turn',text='查到了，是不辣的鸡丁，备注记错了。已联系后厨先暂停制作。我会请值班负责人核实退菜权限，确认后回来告诉您。')
        print('after',x['engine'],x['messages'][-1])
        r=post(session+'/finish')
        print('end',r['score'],r['report']['summary'],time.time()-t)
        assert r['score'] >= 70
