"""End-to-end on an isolated test server only (STUDIO_DB in a temporary directory)."""
from pathlib import Path
import os,tempfile,time,secrets
from playwright.sync_api import sync_playwright,expect

out=Path(os.getenv("STUDIO_SHOTS",tempfile.mkdtemp()))
out.mkdir(exist_ok=True,parents=True)
web="http://127.0.0.1:18796/"
files=sorted((Path(__file__).resolve().parents[1]/'docs/通用企业示例').glob('*.txt'))
assert len(files)==3
with sync_playwright() as browser:
    exe=Path.home()/'Library/Caches/ms-playwright/webkit-2370/pw_run.sh'
    br=browser.webkit.launch(headless=True,**({'executable_path':str(exe)} if exe.exists() else {}))
    for width in [1360,390]:
        a=br.new_page(viewport=dict(width=width,height=890),locale='zh-CN')
        a.set_default_timeout(6500)
        errors=[]
        a.on('pageerror',lambda e:errors.append(str(e)))
        a.on('dialog',lambda d:d.accept())
        a.on('response',lambda r:print(r.status,r.url) if r.status>=400 and not r.url.endswith('/api/me') else None)
        def see(text):a.get_by_text(text,exact=False).first.wait_for(state='visible')
        def wait():a.locator('body:not(.working)').wait_for()
        def click(act,v=None):
            wait()
            if act=='logout' or (act=='go' and v=='settings'):
                click('profile')
                if v=='settings':
                    a.locator('dialog [data-v=settings]').click();wait();return
            if act=='go':
                key={'team':'home','build':'home','folder':'home','book':'journey','ask':'journey','train':'journey'}.get(v)
                if key and not a.locator('[data-act=go][data-v="'+str(v)+'"]:visible').count():
                    a.locator('.switcher:visible [data-v="'+key+'"]').first.click();wait()
            b=a.locator('[data-act="'+act+'"]'+('[data-v="'+str(v)+'"]' if v is not None else '')).first
            if act=='go': b=a.locator('[data-act=go][data-v="'+str(v)+'"]:visible').first; b.evaluate("e=>e.scrollIntoView({inline:'center',block:'nearest'})")
            b.click();wait()
        def fill(name,text):a.locator('[name="'+name+'"]').first.fill(text)
        def form(kind):
            a.locator('form[data-form="'+kind+'"] button:not([type=button])').first.click();wait()
        def go(v):click('go',v)
        def shot(name):
            wait()
            a.screenshot(path=str(out/f'{width}-{name}.png'),full_page=True)
            assert a.evaluate("document.documentElement.scrollWidth<=innerWidth+2"),name
            assert not errors,errors
        def user(name,pw):
            fill('username',name);fill('password',pw)
        def complete_plan():
            see("学习路线");see("重点阅读");see("对话理解");see("实操演练");see('按需查阅')
            shot("route")
            click('unit');click('explain');see('辅助讲解')
            click('example');see('虚构情境');click('mark');click('unit')
            see('用自己的话回答');fill('text','先核对版本号')
            click('askUnit')
            fill('text','外发文件由谁确认最终版本，如何分享，发完要登记什么？')
            form('ask');see('受控链接');see('回执状态');shot("ask")
            assert a.locator('#qfeed .source').count()==3
            click('source')
            expect(a.locator('#readerText mark').first).to_be_visible()
            click('close')
            fill('text','项目负责人请假时，谁能代审？');form("ask");see("代审人")
            click('unit');expect(a.locator('[name=text]')).to_have_value('先核对版本号')
            fill('text','工作草稿限内部使用，不能发附件。由项目负责人确认最终版本，交付专员核对版本号后再发给客户。对外交付使用受控链接，禁止直接发附件。交付记录应填写项目、版本号、接收人、发送时间及回执状态。')
            form('learn');shot('coach')
            go('journey')
            a.locator('.line').filter(has_text='实操演练').first.click();wait()
            click('unitPlay')
            a.select_option('select[name=difficulty]','hard')
            form('start');see('处理现场');see('核对文件范围');shot('play')
            go('train');see('继续练习');click('filter','rule')
            expect(a.locator('.tabs .on').first).to_contain_text('资料练习')
            shot('practice-library')
            click('filter','unit')
            assert a.locator('#cases .line').count()==1
            click('session');see('核对文件范围')
            a.locator('summary').filter(has_text='查看依据').click()
            click('source');click('close')
            click('do');fill('text','请告诉我目前确认的版本号，我会先请项目负责人确认，核对后用受控链接发给客户，并记录回执状态。');form('reply')
            click('finish');see('教练复盘');click('finishUnit');see('3 / 4');shot('progress')
        try:
            a.goto(web);see('上传企业知识库');shot("start")
            click('demo','universal');see('确认发布');shot('draft')
            click('editPlan');click('down');click('up')
            a.locator('.editUnit[open]>summary').first.click()
            drill=a.locator('.editUnit').nth(2)
            drill.locator(':scope > summary').click()
            drill.locator('[name=method]').select_option('read')
            expect(drill.locator('[name=role]')).not_to_be_visible()
            drill.locator('[name=method]').select_option('practice')
            drill.locator('.pointOptions summary').click()
            drill.locator('.pointRow input[type=checkbox]').last.uncheck()
            drill.locator('.actionLabel').first.fill('核对文件范围')
            drill.locator('.actionLabel').nth(1).fill('确认交付资料')
            shot('editor')
            form('editor')
            click('editPlan')
            drill.locator(':scope > summary').click()
            drill.locator('.pointOptions summary').click()
            expect(drill.locator('.actionLabel').first).to_have_value('核对文件范围')
            expect(drill.locator('.pointRow input[type=checkbox]').last).not_to_be_checked()
            form('editor')
            click('publish');click('publishNow')
            complete_plan()
            go('book');see('交付指引');click('category','信息与保密');see('资料分级表')
            click('source');click('close')
            go('build');go('gaps');see('学员提问');click('resolve')
            click('logout')
            see('上传企业知识库')
            login='e2e'+str(time.time_ns())
            pw=secrets.token_urlsafe()
            with a.expect_file_chooser() as chooser:
                a.locator('#drop').click()
            chooser.value.set_files([str(f) for f in files]);see('创建企业空间')
            assert a.locator('select[name=industry]').count()==0
            fill('name','林老师');fill('org','协作空间');user(login,pw);form('register')
            see('检查提取结果');shot('intake')
            title=a.locator('.importRow input[name=title]').first
            before=title.input_value()
            title.fill('预览已经校对')
            go('settings');go('folder');go('import')
            expect(title).to_have_value('预览已经校对')
            title.fill(before)
            for box in a.locator('[name=checkdoc]').all():box.check()
            a.locator('[name=share]').first.check()
            form('intake')
            see('确认发布');click('publish');click('publishNow')
            go('settings');see('DeepSeek');shot('settings')
            click('settingsTab','jobs');click('job');fill('job','质检员');form('job')
            go('team');click('member');fill('name','小青');user(login+'staff',pw);form('member');see('小青')
            click('logout');click('login');user(login+'staff',pw);form('login');see('我的学习')
            assert not a.locator('[data-v=team]').count()
            shot('staff')
            go('book');click('source');click('close')
            a.locator('button').filter(has_text='看原件').first.click();wait()
            with a.expect_download() as down: click('downloadDoc')
            name=down.value.suggested_filename
            assert down.value.path().read_bytes()==next(f.read_bytes() for f in files if f.name==name)
            click('readTab','text');click('askInside');fill('text','请问由谁确认最终版本？');form('askFile')
            a.locator('#docFeed .customer').wait_for()
            shot('reader');click('close');go('journey')
            click('unit');click('mark');go('journey');see('1 / 4')
            click('logout');click('login');user(login,pw);form('login');go('team');see('课程 1/4')
            shot('team')
            go('folder');click('moreIn');click('templates');click('templatePack','hotel');click('adopt');see('待审核')
            click('moreIn');click('go','interview');click('topic');form('interviewStart');fill('text','先查看交接记录，核对负责人姓名。');form('interview');click('draft');form('save')
            see('待审核')
            assert not errors,errors
            print("PASS",width)
        except Exception:
            print(errors,a.locator("body").inner_text()[-950:])
            a.screenshot(path=str(out/'fail.png'),full_page=True)
            raise
        finally:a.close()
    br.close()
