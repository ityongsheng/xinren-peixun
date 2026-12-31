'use strict';
const $=s=>document.querySelector(s), app=$('#app'), dlg=$('#dialog')
const e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const paths={home:'M3 10 12 3l9 7v11h-7v-7h-4v7H3z',ask:'M3 4h18v13H9l-6 4zM7 9h10m-10 4h6',train:'M4 8v8m4-12v16m4-13v10m4-14v18m4-12v6',book:'M12 6Q8 3 3 5v14q5-2 9 1 4-3 9-1V5q-5-2-9 1v14',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6v6l4 2',folder:'M2 5h8l2 3h10v12H2zM2 11h20',team:'M2 21v-3q6-8 12 0v3m-2-14a4 4 0 1 1-8 0 4 4 0 0 1 8 0zm5-3q6 4 0 7m0 4q5 0 5 6',settings:'M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zm6 10h4v4h-4z',arrow:'M4 12h16m-6-6 6 6-6 6',back:'M20 12H4m6-6-6 6 6 6',food:'M4 3v6q3 6 6 0V3M7 3v18m12 0V3q-5 4-4 10h4',hotel:'M2 20V6m0 11h20v3m-1-3v-7h-9v7M9 11a2 2 0 1 1-4 0 2 2 0 0 1 4 0',retail:'M9 4q3 6 6 0l6 3-2 5-3-1v10H8V11l-3 1-2-5z',general:'M3 16v-5a9 9 0 0 1 18 0v6q0 4-8 4M3 11h4v6H3zm14 0h4v6h-4z',mic:'M9 5a3 3 0 1 1 6 0v7a3 3 0 1 1-6 0zM5 11a7 7 0 1 0 14 0m-7 7v4',x:'M5 5l14 14M19 5 5 19',add:'M4 12h16m-8-8v16',upload:'M3 16v5h18v-5M12 16V3m-6 6 6-6 6 6',voice:'M3 10h4l6-5v14l-6-5H3zm14-2q4 4 0 8m3-11q6 7 0 14'}
function ic(n){return `<svg aria-hidden="true" class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="${paths[n]||paths.arrow}"/></svg>`}
let u,packs=[],page='home',last='',cache={},questions=[],dialogue=null,attempt=null,loading=false,timer,media,autoSpeak=false
const mgr=()=>u?.role==='manager',btn=(label,act,v='',cls='',icon='')=>`<button type="button" class="btn ${cls}" data-act="${act}" data-v="${e(v)}">${icon?ic(icon):''}${e(label)}</button>`
const pill=(s,c='')=>`<span class="pill ${c}">${e(s)}</span>`, date=s=>new Date(s).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}), brand=`<div class="brand"><img alt="" src="/mark.svg">上手 <small>企业培训</small></div>`
const status={active:'已生效',pending:'待审核',archived:'已下架',superseded:'已替换',rejected:'已驳回'},sources={upload:'上传文件',manual:'手动整理',interview:'带教访谈',template:'行业模板'}
const modes={flow:'完整处理',chat:'对话陪练'},go=(s,t)=>btn(s,'go',t,'ghost slim','arrow')
function opts(a,v){return a.map(x=>{let [k,l]=Array.isArray(x)?x:[x,x];return `<option value="${e(k)}" ${k===v?'selected':''}>${e(l)}</option>`}).join('')}
const jobs=(v='',all=true)=>`<label>适用岗位<select name="job">${opts([...(all?[['','全部岗位']]:[]),...u.jobs.map(x=>x.job)],v)}</select></label>`
const inp=(l,n,ph='',type='text',v='',more='')=>`<label>${l}<input type="${type}" name="${n}" required placeholder="${e(ph)}" value="${e(v)}" ${more}></label>`
const submit=s=>`<div class="error" role="alert"></div><button class="btn">${s}</button>`
const head=(title,desc='',right='')=>`<div class="between heading"><div><h1>${e(title)}</h1><div class="sub">${e(desc)}</div></div><div class="row">${right}</div></div>`
function toast(t){let n=$('#notification');clearTimeout(timer);n.textContent=t;timer=setTimeout(()=>n.textContent='',3600)}
function popup(title,content){releaseReader();dlg.innerHTML=`<div class="between"><h2>${e(title)}</h2><button aria-label="关闭" data-act="close">${ic('x')}</button></div>${content}`; if(!dlg.open) dlg.showModal();dlg.scrollTop=0}
async function req(path,data){let files=data instanceof FormData,headers=u?{'X-Studio-Account':String(u.id),'X-Studio-Cloud-Scope':u.cloud_scope||'local','X-Studio-Policy':u.policy_version||'0'}:{}
 if(!files&&data!==undefined)headers['content-type']='application/json'
 let r=await fetch('/api/'+path,data===undefined?{headers}:{method:'POST',headers,body:files?data:JSON.stringify(data)});let res=await r.json().catch(()=>({detail:'服务器未能处理，请稍后重试'}));if(!r.ok){if(r.status===412){alert(res.detail);throw Error(res.detail)}if(r.status===401&&u&&path!=='login'){u=null;pickedFiles=[];batch=[];batchResult=unitBack=draftEdit=dialogue=attempt=null;writing={};questions=[];cache={};dlg.close();welcome()}throw Error(res.detail||'请稍后重试')}return res}
async function run(fn,what='正在处理…'){
 if(loading)return;loading=true;document.body.classList.add('working');let busy=$('#busy'),buttons=[...document.querySelectorAll('button:not(:disabled)')];buttons.forEach(b=>b.disabled=true)
 let delay=setTimeout(()=>{busy.textContent=what;busy.hidden=false;if(dlg.open){let hint=document.createElement('div');hint.className='notice loading';hint.textContent=what;dlg.append(hint)}},400)
 try{await fn()}catch(err){let spot=dlg.open?dlg.querySelector('.error'):null;if(spot){spot.textContent=err.message;spot.scrollIntoView({block:'nearest'})}else if(dlg.open){let p=document.createElement('p');p.className='error';p.textContent=err.message;dlg.append(p)}else toast(err.message)}
 finally{buttons.forEach(b=>b.disabled=false);clearTimeout(delay);busy.hidden=true;dlg.querySelector('.loading')?.remove();loading=false;document.body.classList.remove('working')}
}
async function navigate(k,v){
 if(!u)return welcome()
 toast('')
 chooseArea(k)
 if(page==='import'&&k!=='import')savePreview()
 window.speechSynthesis?.cancel();if(media)stopAudio(true);dlg.close();page=k;last=v
 let html=await views[k](v)
 shell(html);window.scrollTo(0,0)
 if(['practice','ask','interview'].includes(k))scrollChat()
}
async function enter(next='home'){
 u=await req('me');cache={};questions=[];attempt=dialogue=unitBack=null;batch=[];batchResult=null;writing={}
 if(pickedFiles.length&&mgr())return processFiles()
 if(pickedFiles.length){pickedFiles=[];toast('当前是学员账号。请负责人上传资料。')}
 await navigate(localStudy?'book':mgr()?next:'journey')
}
const rows=(arr,empty,render)=>arr.length?arr.map(render).join(''):`<div class="sub gap">${e(empty)}</div>`
const line=(n,title,sub,act,val,badge='')=>`<button class="line" data-act="${act}" data-v="${e(val)}"><span class="number">${n}</span><div><strong>${e(title)}</strong><small>${e(sub)}</small></div>${badge}${ic('next')}</button>`
const metric=(v,title)=>`<div class="box"><div class="metric">${e(v)}</div><small>${e(title)}</small></div>`
const box=(title,content,right='')=>`<section class="box"><div class="between"><h2>${e(title)}</h2>${right}</div>${content}</section>`
function hist(r){return line(ic(r.mode==='flow'?'folder':'ask'),r.title,`${r.name} · ${modes[r.mode]} · ${date(r.updated)}`,'session',r.id,pill(r.status==='done'?r.score+' 分':r.stale?'已更新':'继续',r.status==='done'?'':'gold'))}
const views={}
function mic(){return u.voice?btn('点击录音','mic','','ghost slim','mic'):''}
function composer(kind,text,send){return `<form class="stack" data-form="${kind}">${kind==='ask'?'<div id="follow">'+follow()+'</div>':''}<textarea name="text" rows="2" placeholder="${text}" maxlength="${kind==='ask'?600:kind==='reply'?1000:2500}"></textarea><div class="between"><div class="row">${mic()}<small>${u.voice?'转写后可编辑':'可用系统听写'}</small></div><div class="row">${kind==='reply'&&attempt?.turns?btn('替换上一句','replace','','ghost slim'):''}<button class="btn">${send} ${ic('next')}</button></div></div></form>`}
const bubble=(who,txt,meta='')=>`<div class="talk ${who}"><small>${meta}</small>${e(txt)}</div>`
views.train=async()=>{
 const [s,history]=await Promise.all([req('scenarios'),req('practice')])
 if(localStudy)s.scenarios=s.scenarios.filter(x=>x.kind==='unit')
 cache.sc=s
 const resume=history.items.find(r=>r.owner&&!r.stale&&r.status==='active'&&s.scenarios.some(x=>x.id===r.scenario_id))
 const tabs=[['unit','课程任务'],['rule','资料练习'],['pack','扩展情境']].flatMap(([key,label])=>{
   const n=s.scenarios.filter(x=>x.kind===key).length
   return n?[[key,label+' '+n]]:[]
 })
 const first=tabs[0]?.[0]
 let focus=''
 if(s.scenarios.length===1&&first==='unit'){
  const scenario=s.scenarios[0],plan=(await req('course')).live
  const unit=plan?.units.find(x=>'unit:'+x.id===scenario.id)
  if(unit){
   const ref=unit.sources[0]
   focus=`<section class="drillIntro">
    <div class="briefing"><div class="row">${pill('实操演练','m-practice')}<small>${e(unit.job||'全员')}</small></div>
    <h2>${e(unit.title)}</h2><p>${e(unit.goal)}</p>
    <div class="opening"><b>${e(unit.role)}</b><p>${e(unit.question)}</p></div>
    ${ref?btn('看原文 · '+ref.locator.split(' · ')[0],'source',ref.id+'|'+ref.locator,'ghost slim','file'):''}</div>
    <div class="box stack"><h2>${resume?'重新开始':'准备练习'}</h2>${drillForm(scenario)}</div>
   </section>`
  }
 }
 return head('练习室','',go('练习记录','clock'))+
 (resume?`<section class="lead"><div><small>上次练到　·　已回答 ${resume.turns} 轮</small><h2>${e(resume.title)}</h2>${btn('继续练习','session',resume.id,'light','arrow')}</div></section>`:'')+
 (focus||(first?`<section class="box stack">${tabs.length>1?railFilters(tabs,'filter',first):'<h2>'+tabs[0][1]+'</h2>'}<div id="cases">${cases(first)}</div></section>`:empty('还没有可用的练习','book','去资料库')))
}
function cases(kind){
 return cache.sc.scenarios.filter(x=>x.kind===kind).map((x,i)=>line(String(i+1).padStart(2,'0'),x.title,
   '对练角色 · '+(x.partner||'协作同事')+(x.job?'　/　'+x.job:''),'choose',x.id,pill('开始练习','m-practice'))).join('')
}
function choose(id){
 let x=cache.sc.scenarios.find(y=>y.id===id)
 if(!x)throw Error("资料或练习已更新，请刷新学习路线")
 popup(x.title,drillForm(x))
}
function drillForm(x){
 return `<form data-form="start" class="stack"><input type="hidden" name="scenario_id" value="${e(x.id)}">
 <label>练习方式<select name="mode">${opts(['flow','chat'].filter(m=>cache.sc.modes.includes(m)).map(m=>[m,m==='flow'?'对话与操作':'只练对话']))}</select></label>
 <label>情境难度<select name="difficulty"><option value="normal">日常沟通</option><option value="hard">加压追问</option></select></label>
 <label class="check"><input type="checkbox" name="speak" ${autoSpeak?'checked':''}>朗读对方发言</label>
 <div class="drillNotice">${x.kind==='pack'?'剧情为扩展示例，具体规定以本企业生效资料为准。':'仅模拟，不执行实际操作。'}${localStudy?'':'负责人可见练习记录。'}</div>${practiceCaution()}${submit('开始对练')}</form>`
}
function scrollChat(){let n=$('.feed');if(n)n.scrollTop=n.scrollHeight}
function transcript(a){return a.messages.map(m=>bubble(m.role,m.text,m.role==='customer'?e(a.partner||'对方'):m.role==='learner'?e(a.name):'模拟操作')).join('')}
views.practice=async id=>{
 let a=attempt=typeof id==='object'?id:await req('practice/'+id),r=a.report,live=!r&&!a.stale&&a.owner
 let unit=a.scenario_id?.startsWith('unit:')?a.scenario_id.split(':')[1]:null
 let back=go(a.owner?'回练习室':'回团队带教',a.owner?'train':'team')
 let read=btn('朗读对方','say','','ghost slim','voice')
 return `${head(a.title,`${a.job?a.job+' · ':''}${modes[a.mode]} · ${a.difficulty==='hard'?'加压追问':'日常沟通'} · 已回答 ${a.turns} 轮`,back)}
 ${a.stale?`<div class="notice">${e(a.hint||r?.summary)} 当前对话保留作历史记录，请选择新情境继续。</div>`:''}
 <div class="split"><div class="stack">
 ${r?`<section class="box stack"><div class="between"><h2>教练复盘</h2>${pill(r.score+' 分 · 练习参考','gold')}</div><strong>${e(r.summary)}</strong>
 ${r.checks.map(c=>`<div>${pill(c.ok?'已做到':'再试试',c.ok?'':'gold')} <b>${e(c.label)}</b><div class="sub">${e(c.detail)}</div></div>`).join('')}
 ${r.improve?.length?`<div class="notice">${r.improve.map(e).join('<br>')}</div>`:''}
 ${r.example?`<div class="source"><b>换一种说法</b><p>${e(r.example.split('\n\n企业依据（演练复核用）')[0])}</p></div>`:''}<small>按对话和模拟动作自动检查，不能代替师傅的现场验收。</small>
 <div class="row">${a.owner&&!a.stale?btn('再练一次','retry',a.id,'ghost','train'):''}${a.owner&&!a.stale&&unit?btn("记录完成，回学习路线","finishUnit",unit):""}${back}</div></section>`:''}
 <div class="box stack"><div class="between"><div class="row">${pill((a.partner||'对方')+' · '+a.mood,'gold')}<small>${a.provider==='deepseek'?'DeepSeek':a.engine==='ai'?'本机 AI':'情境脚本'}</small></div>${read}</div>
 <div class="feed stack">${transcript(a)}</div>${live?practiceCaution()+composer('reply','请以你的工作身份直接回复…','发送'):''}</div></div>
 <div class="stack">${live&&a.actions.length?box('处理现场',`<p class="sub">模拟操作</p><div class="stack drillActions">${a.actions.map((x,i)=>x.done?`<div class="source">✓ ${e(x.label)}</div>`:btn((i+1)+'　'+x.label,'do',x.id,'ghost')).join('')}</div>`):''}
 ${live?`<section class="box stack"><h3>练习助手</h3><details><summary>我卡住了，给个提示</summary><p>${e(a.hint)}</p></details>${a.turns?btn('结束并看复盘','finish'):'<small>至少回答一次后可以查看复盘。</small>'}</section>`:''}
 ${a.sources.length?`<details class="box"><summary>查看依据 · ${a.sources.length} 处</summary><div class="stack gap">${a.sources.map(cite).join('')}</div></details>`:''}</div></div>`
}
async function showPractice(a){await navigate('practice',a); if(autoSpeak&&a.status==='active'&&a.messages.at(-1).role==='customer')speak(a.messages.at(-1).text)}
function speak(text){if(window.speechSynthesis?.speaking){speechSynthesis.cancel();return}if(!window.speechSynthesis)return toast('当前浏览器不支持朗读');speechSynthesis.cancel();let msg=new SpeechSynthesisUtterance(text);msg.lang='zh-CN';let voice=speechSynthesis.getVoices().find(v=>v.localService&&/^zh[-_]CN/i.test(v.lang));if(!voice)return toast('当前浏览器没有本机中文朗读声音，可使用文字模式');msg.voice=voice;msg.onerror=()=>{};speechSynthesis.speak(msg)}
views.clock=async()=>{let h=(await req('practice')).items;return head('练习记录','最近 100 次',go('开始练习','train'))+box('我的练习',rows(h,'暂无练习记录。',hist))}
views.lesson=async id=>{
 let x=(await req('lessons')).find(x=>x.id==id),q=await req('lessons/'+id)
 return head(x.title,`${x.job||'全员'} · 第 ${x.version} 版 · ${sources[x.source]||x.source}`,go('返回知识库','book'))+`<div class="split"><section class="box"><div class="wrap">${e(x.body)}</div></section>
 <div class="box stack"><h2>按原文填空</h2><p>${e(q.prompt)}</p>${q.choices.map((t,i)=>btn(t,'answer',i,'ghost')).join('')}<div id="result" aria-live="polite"></div>${btn('把这条资料变成练习','studytrain',id,'','train')}</div></div>`
}


let folderTab='',folderSearch=''
function tableRows(){return rows(cache.rules.filter(x=>(!folderTab||folderTab===x.status||folderTab==='old'&&!['active','pending'].includes(x.status))&&[x.title,x.body,x.job].join('').includes(folderSearch)),'没有匹配的条目。',x=>line(ic(x.status==='pending'?'clock':'book'),x.title,`${x.job||'全员'} · ${sources[x.source]||x.source} · v${x.version} · ${date(x.updated_at)}`,'rule',x.id,pill(status[x.status],x.status==='pending'?'gold':x.status==='active'?'':'gray')))}
function editRule(x={},source='manual',editing=false){
 let upload=source==='upload'
 popup(editing?'修订资料':source==='interview'?'确认访谈草稿':upload?'上传资料':'添加资料',`<form data-form="save" class="stack" data-id="${editing?x.id:''}">
 ${upload&&!x.filename?`<label>选择文件<input type="file" id="file" accept=".txt,.md,.pdf,.csv,.docx,.pptx,.xlsx" required></label><small>单文件 10 MB 以内。支持 TXT、Markdown、CSV、PDF、Word、PowerPoint 和 Excel。扫描件需先做文字识别。只保存整理后的文字。</small>`:''}
 <input name="source" type="hidden" value="${e(source)}"><input name="filename" type="hidden" value="${e(x.filename||'')}">${inp('资料标题','title','例如 项目交接规范','text',x.title||'','maxlength="150"')}${jobs(x.job||'')}
 <label>正文<textarea name="body" required rows="7" maxlength="60000" placeholder="写下要解决的任务、关键步骤和需要请示的情况。">${e(x.body)}</textarea></label>
 <small>${u.review==='all'||source==='interview'?'本次内容会先进入待审核列表。':'一般资料可直接生效，敏感条款、访谈和疑似冲突需审核。'}请先去除顾客个人信息。</small>${submit(editing?'保存新版本':'保存资料')}</form>`)
}
async function openRule(id,readonly=false){
 let data=readonly?await req('knowledge'):cache.rules, x=data.find(x=>x.id==id)
 if(!x)throw Error('资料已更新，请刷新')
 if(readonly)return showReader(x)

 let pending=x.status==='pending',active=x.status==='active',control=mgr()&&!readonly&&(active||pending)
 popup(x.title,`<div class="stack"><div class="row">${pill(status[x.status]||'已生效',pending?'gold':'')}${pill(x.job||'全员','gray')}<small>v${x.version} · ${e(x.filename||sources[x.source]||x.source)}</small></div>
 ${x.original?btn("查看原件","source",x.id,"ghost slim","file"):""}<div class="wrap scroll">${e(x.body)}</div>${!readonly&&x.reason?`<div class="source">${e(x.reason)} ${e(x.note)}</div>`:''}
 ${control?`<form class="stack" data-form="review" data-id="${x.id}">
 ${(x.conflicts||[]).map(y=>`<div class="notice"><b>与《${e(y.title)}》第 ${y.version} 版内容重叠</b><details><summary>对照旧版</summary><div class="wrap">${e(data.find(z=>z.id===y.id)?.body)}</div></details>
 <label>处理方式<select name="resolve" data-id="${y.id}"><option value="">请选择</option><option value="both">分别保留，填写核实理由</option><option value="replace">替换旧版</option></select></label></div>`).join('')}
 <textarea name="note" maxlength="600" placeholder="审核意见或变更原因（选填）"></textarea><div class="error"></div>
 <div class="row">${pending?`<button class="btn" value="approve">通过并生效</button><button class="btn warn" value="reject">驳回</button>`:`<button class="btn warn" value="archive">下架此版</button>`}${btn('修订','edit',x.id,'ghost')}</div></form>`:''}</div>`)
}
views.interview=async()=>{
 const p=await req('pack')
 let d=dialogue
 if(!d)return head('访谈老板或师傅','',go('回到资料库','folder'))+`<div class="split">
 <form class="box stack" data-form="interviewStart">${jobs(u.job)}${inp('今天想整理什么？','topic','例如 项目紧急交接时如何复核','text','','maxlength="130"')}${submit('开始访谈')}</form>${box('可选话题',`<div class="stack gap">${p.questions.map(t=>`<button class="tag" data-act="topic" data-v="${e(t)}">${e(t)}</button>`).join('')}</div>`)}</div>`
 return head(d.topic,`${d.job||'全员'} · 已记录 ${d.turns.length} 条回答。单次最多 8 轮。`,btn('重新访谈','restart','','ghost slim'))+`<div class="split"><div class="box stack"><div class="feed stack">${d.turns.map(t=>bubble('customer',t.question,'访谈助手')+bubble('learner',t.answer,'师傅')).join('')}${d.question?bubble('customer',d.question,d.mode==='ai'?'本地 AI 追问':'流程追问'):''}</div>${d.question?composer('interview','讲讲遇到这样的事，你通常是怎么做的…','记录回答'):'<p>访谈结束，可以整理并保存草稿了。</p>'}</div>
 <div class="box stack"><h2>岗位流程草稿</h2>${d.body?`<div class="wrap scroll">${e(d.body)}</div>`:'<small>回答后会在这里整理要点。</small>'}${d.turns.length?btn('检查草稿并保存','draft'):""}<small>保存前可删改文字。审核通过后，新人才能使用。</small></div></div>`
}
views.team=async (v='members')=>{
 let [a,team,notes,learned]=await Promise.all([req('progress'),req('members'),req('feedback'),req('course/team')]);cache.members=team
 let staff=team.filter(x=>x.role==='learner')
 const roster=staff.length?box('学习进度',staff.map(x=>{
  let m=a.members.find(m=>m.id===x.id),t=learned.items.find(y=>y.id===x.id)
  return `<article class="history"><div class="between"><div><strong>${e(x.name)}　</strong>${pill(x.enabled?x.job:'已停用',x.enabled?'':'gold')}</div>
   <small>课程 ${t?.done||0}/${t?.total||0}　·　完成练习 ${m?.finished||0} 次</small></div>
   ${m?.weak?.length?`<p>建议复练　${e(m.weak.slice(0,2).map(r=>r.label).join('、'))}</p>`:''}
   <div class="between"><small>${e(x.username)}</small><div class="row">${btn('写评语','feedback',x.id,'quiet slim')}${btn(x.enabled?'停用':'恢复','toggle',x.id,'ghost slim')}</div></div></article>`
 }).join('')):empty('还没有学员')
 const records=box('最近练习',rows(a.items,'暂无练习。',hist))+(a.weak.length?box('容易遗漏',rows(a.weak,'',x=>`<div class="between gap">${e(x.label)} ${pill(x.count+' 次','gold')}</div>`)):'')
 const memo=box('带教留言',rows(notes,'暂无评语。',n=>`<p class="gap"><b>${e(team.find(t=>t.id===n.uid)?.name)}</b>　<small>${date(n.ts*1000)}</small><br>${e(n.comment)}</p>`))
 return head('学员','',btn('添加学员','member','','','add'))+railFilters([['members','学员 '+staff.length],['history','练习记录'],['notes','评语']],'teamTab',v)+(v==='history'?records:v==='notes'?memo:roster)
}

async function interviewNext(topic,job,turns){
 let r=await req('interview',{topic,job,turns});dialogue={topic,job,turns,...r}
 await navigate('interview');scrollChat()
}
async function doTurn(data){await showPractice(await req('practice/'+attempt.id+'/turn',data))}
async function voice(b){
 if(media)return stopAudio(false)
 let form=b.closest('form')
 if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)throw Error('浏览器不支持录音，请使用系统听写')
 let stream=await navigator.mediaDevices.getUserMedia({audio:true})
 let rec
 try{rec=new MediaRecorder(stream)}catch(err){stream.getTracks().forEach(t=>t.stop());throw err}
 const chunks=[],m={rec,stream,cancel:false};media=m
 b.textContent='停止录音 · 最长 90 秒';b.classList.add('recording')
 rec.ondataavailable=ev=>chunks.push(ev.data)
 rec.onstop=()=>{stopTracks(m);b.textContent='点击录音';b.classList.remove('recording');if(m.cancel||!form.isConnected)return
 let fd=new FormData();fd.set('file',new Blob(chunks,{type:rec.mimeType}),'voice.webm')
 run(async()=>{let r=await req('voice',fd);let t=form.elements.text;t.value+=r.text;t.focus()},'正在本机转写录音…')}
 try{rec.start();m.timeout=setTimeout(()=>stopAudio(false),89500)}catch(err){stopTracks(m);throw err}
}
function stopTracks(m){m.stream.getTracks().forEach(t=>t.stop());clearTimeout(m.timeout);if(media===m)media=null}
function stopAudio(cancel){if(!media)return;let m=media;m.cancel=cancel;if(m.rec.state==='recording')m.rec.stop();stopTracks(m)}
window.addEventListener('pagehide',()=>stopAudio(true))
const actions={
 teamTab:v=>navigate('team',v),
 close:()=>dlg.close(),register:()=>account('register'),login:()=>account('login'),member:()=>account('member'),
 demo:async v=>{pickedFiles=[];await req('demo/'+v,{});notifyAuth();await enter('build');await createPlan({})},
 logout:async()=>{if(u.demo&&!confirm('退出后这个体验空间无法通过账号找回，确认退出？'))return;stopAudio(true);window.speechSynthesis?.cancel();await req('logout',{});toast('');notifyAuth();questions=[];cache={};u=null;dialogue=attempt=unitBack=draftEdit=batchResult=null;batch=[];pickedFiles=[];writing={};welcome()},
 go:v=>{if(v==='ask'&&unitBack){unitBack=null;questions=[]};return navigate(v)},clear:()=>{questions=[];$('#follow').innerHTML='';$('#qfeed').innerHTML=drawQ()},mic:(v,b)=>voice(b),
 fill:v=>{let t=$('[name=text]');t.value=v;t.focus()},sayQ:i=>speak(questions[i].r.answer),say:()=>speak(attempt.messages.filter(m=>m.role==='customer').at(-1)?.text||''),
 source:v=>openRule(v,true),rule:v=>openRule(v),newrule:v=>editRule({},v),
 edit:v=>{let x=cache.rules.find(x=>x.id==v);editRule(x,x.source,true)},templates:()=>templates(),
 adopt:async v=>{await req('pack/'+v+'?industry='+encodeURIComponent(cache.tpl||u.industry),{});u=await req('me');await navigate('folder','pending');toast('已加入待审核，可先修改再通过')},
 tab:(v,b)=>{folderTab=v;setTab(b);$('#rules').innerHTML=tableRows()},
 filter:(v,b)=>{setTab(b);$('#cases').innerHTML=cases(v)},
 choose,lesson:id=>navigate('lesson',id),session:id=>navigate('practice',id),
 studytrain:async id=>{cache.sc=await req('scenarios');choose('rule:'+id)},
 answer:async i=>{let r=await req('lessons/'+last,{choice:+i});$('#result').innerHTML=`<div class="${r.ok?'source':'notice'}"><b>${r.ok?'答对了':'再看一眼原文，换个答案试试'}</b><br>${e(r.quote)}</div>`},
 do:v=>doTurn({action:v}),finish:async()=>showPractice(await req('practice/'+attempt.id+'/finish',{})),
 replace:async()=>{let text=$('[name=text]').value.trim();if(!text)throw Error('请先写下要重答的内容');if(confirm('替换上一次回答？之后的模拟动作需要重新执行。'))await doTurn({text,replace:true})},
 retry:async id=>showPractice(await req('practice/start',{retry_id:+id})),
 restart:async()=>{if(!dialogue.turns.length||confirm('重新开始会清空本次未保存的访谈，继续吗？')){dialogue=null;await navigate('interview')}},
 topic:v=>{$('[name=topic]').value=v;$('[name=topic]').focus()},draft:()=>editRule({job:dialogue.job,title:dialogue.title,body:dialogue.body},'interview'),
 job:v=>{let x=u.jobs.find(y=>y.job===v),active=x?.modes||['chat','flow'];popup(v?'设置练法':'添加岗位',`<form class="stack" data-form="job">${inp('岗位名称','job','例如 项目助理','text',v,v?'readonly':'maxlength="40"')}${Object.entries(modes).map(([k,l])=>`<label class="check"><input type="checkbox" name="modes" value="${k}" ${active.includes(k)?'checked':''}>${l}</label>`).join('')}${submit('保存岗位')}</form>`)},
 toggle:async id=>{if(confirm('确认更改此学员的登录状态？')){await req('members/'+id+'/toggle',{});await navigate('team')}},
 feedback:id=>popup('给 '+cache.members.find(m=>m.id==id).name+' 留言',`<form data-form="feedback" class="stack"><input type="hidden" name="uid" value="${id}"><label>现场观察与下一次练习建议<textarea required maxlength="600" name="comment"></textarea></label>${submit('保存给学员')}</form>`)
}
function setTab(b){b.parentNode.querySelectorAll('button').forEach(n=>n.classList.toggle('on',b===n))}
document.addEventListener('click',ev=>{
 const b=ev.target.closest('[data-act]');if(!b)return
 if(media&&b.dataset.act!=='mic'){stopAudio(true)}
 run(()=>actions[b.dataset.act](b.dataset.v,b),b.dataset.act==='demo'?'正在读取示例并生成学习路线…':['do','choose','retry','replace'].includes(b.dataset.act)?'正在准备练习…':'正在处理…')
})
document.addEventListener('input',ev=>{if(ev.target.id==='search'){folderSearch=ev.target.value;$('#rules').innerHTML=tableRows()}})
document.addEventListener('change',ev=>{
 let t=ev.target

 if(t.id==='file'&&t.files[0])run(async()=>{
    let fd=new FormData(),f=t.form;fd.set('file',t.files[0]);f.elements.body.value='';f.elements.filename.value=''
    let r=await req('knowledge/parse',fd); for(let k of ['body','title','filename']) f.elements[k].value=r[k];f.elements.body.focus()
 },'正在本机提取文字…')
})
document.addEventListener('submit',ev=>{
 ev.preventDefault()
 if(media){stopAudio(false);return}
 const f=ev.target,fd=new FormData(f),d=Object.fromEntries(fd),k=f.dataset.form,action=ev.submitter?.value
 run(async()=>{
  if(k==='login'||k==='register'){toast('');await req(k,d);notifyAuth();return enter(k==='register'?'import':'home')}
  if(forms[k])return forms[k](f,d,fd,action)
  if(k==='member'){await req('members',d);await navigate('team');toast('已创建学员账号')}
  if(k==='job'){d.modes=fd.getAll('modes');if(!d.modes.length)throw Error('请至少选择一种练法');await req('jobs',d);u=await req('me');await navigate('settings','jobs');toast('岗位已保存')}
  if(k==='settings'){if(!d.ai&&u.cloud_scope!=='local'&&!confirm('停用 AI 会同时撤销当前 DeepSeek 授权，再次启用时需重新选择资料。确定停用？'))return;await req('settings',{review:d.review,ai:!!d.ai});u=await req('me');await navigate('settings');toast('设置已生效')}
  if(k==='feedback'){await req('feedback',d);await navigate('team','notes');toast('留言已保存')}
  if(k==='save'){
    if(d.source==='upload'&&!d.filename&&!f.dataset.id)throw Error('文件未解析，请重新选择文件')
    let r=await req(f.dataset.id?'knowledge/'+f.dataset.id+'/edit':'knowledge',d)
    if(d.source==='interview')dialogue=null
    await navigate('folder',r.status);toast(r.status==='pending'?'已提交审核':'资料已生效，可在培训设计中更新课程')
  }
  if(k==='review'){
    let picks=[...f.querySelectorAll('[name=resolve]')],ids=picks.filter(x=>x.value==='replace').map(x=>Number(x.dataset.id)),keep=picks.filter(x=>x.value==='both').map(x=>Number(x.dataset.id))
    if(action==='approve'&&ids.length+keep.length!==picks.length)throw Error('请逐项选择处理方式')
    if((action==='archive'||ids.length&&action==='approve')&&!confirm('相应旧资料将退出问答和练习，历史版本保留。确定继续？'))return
    await req('knowledge/'+f.dataset.id+'/review',{action,note:d.note,resolve_ids:ids,keep_ids:keep});await navigate('folder',action==='approve'?'pending':'');toast('状态已更新，可在培训设计中重新编课')
  }
  if(k==='interviewStart')await interviewNext(d.topic,d.job,[])
  if(k==='start'){autoSpeak=!!d.speak;delete d.speak;await showPractice(await req('practice/start',d))}
  if('text' in d){
    let text=d.text.trim();if(!text)throw Error('请先输入文字或录音')
    if(k==='reply')await doTurn({text})
    if(k==='interview')await interviewNext(dialogue.topic,dialogue.job,[...dialogue.turns,{question:dialogue.question,answer:text}])
  }
 },['interview','interviewStart','reply','ask','start','learn'].includes(k)?'正在核对企业资料，首次加载模型需要一点时间…':k==='generate'||k==='intake'?'正在整理资料与培训顺序，生成草稿后可编辑…':'正在保存…')
})

const forms={}
