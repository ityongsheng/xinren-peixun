const methods={read:'重点阅读',talk:'对话理解',practice:'实操演练',lookup:'按需查阅'}
const aiNames={qwen:'本机 AI',deepseek:'DeepSeek',rules:'本机规则',local:'资料检索'}
const methodLabel=m=>pill(methods[m],'m-'+m)
const topics=()=>req('knowledge').then(rows=>rows.filter(x=>x.status==='active'))
const unitRow=(x,i)=>line(String(i+1).padStart(2,'0'),x.title,x.goal,'unit',x.id,x.done?pill('已完成'):methodLabel(x.method))
const progress=items=>{
 let done=items.filter(x=>x.done).length
 return `<div class="between"><small>学习进度</small><b>${done} / ${items.length}</b></div><div class="bar"><i style="width:${100*done/(items.length||1)}%"></i></div>`
}
const sourcesList=x=>x.sources.map((s,i)=>`<details class="quote"><summary>${e(s.title)} · v${e(s.version)}　${e(s.locator||'')}</summary><div class="wrap">${e(s.quote)}</div>${btn('阅读资料','source',s.id+'|'+(s.locator||''),'ghost slim')}</details>`).join('')
const stepsUI=x=>`<ul class="points">${x.steps.map(t=>`<li>${e(t)}</li>`).join('')}</ul>`
const practiceCaution=()=>u.cloud_scope==='all'?'<div class="notice">企业允许 DeepSeek 处理获准情境的主题、角色和回应类型。</div>':''
const caution=()=>u.cloud_scope==='all'?'<div class="notice">企业已开启 DeepSeek 互动。相关资料均获授权时，问题或作答文字可能发送至 DeepSeek。请勿输入个人或保密信息。</div>':''
views.unit=async id=>{
 const c=await req('course'),items=c.live?.units||[],pos=items.findIndex(x=>x.id==id),x=items[pos]
 if(!x)return head('这项任务已更新','请回学习路线查看新内容。',go('返回学习路线','journey'))
 cache.unit=x
 let next=items.slice(pos+1).find(y=>!y.done)||items.find(y=>!y.done&&y.id!==x.id)
 let navigation=x.done?`<div class="row">${next?btn('下一项 · '+next.title,'unit',next.id,'','arrow'):go('完成本轮学习','journey')}</div>`:''
 let response=x.method==='talk'?`<div class="answerBox"><b>AI 师傅</b><p>${e(x.question)}</p></div>
 <form class="stack" data-form="learn" data-id="${x.id}"><label>用自己的话回答<textarea name="text" rows="4" maxlength="2000" required placeholder="试着说出你的判断和理由…">${e(writing[x.id]||'')}</textarea></label><div class="between">${mic()}${submit(x.tries?'再说一次':'请 AI 点评')}</div></form>`:
 x.method==='practice'?`<div><small>对练角色 · ${e(x.role)}</small><p>${e(x.question)}</p>${btn(x.done?'再次演练':'进入模拟任务','unitPlay',x.id,'','train')}</div>`:
 `${x.done?'':btn(x.method==='lookup'?'我知道去哪里查了':'我已阅读','mark',x.id)}`
 return head(x.title,`第 ${pos+1} / ${items.length} 项 · ${methods[x.method]} · ${x.job||'全员'}`,go('学习路线','journey'))+
 `<div class="split"><section class="box stack"><b>${e(x.goal)}</b>${x.sources?.length?btn('打开资料'+(x.sources[0].locator?' · '+x.sources[0].locator.split(' · ')[0]:''),'source',x.sources[0].id+'|'+x.sources[0].locator,'ghost slim','file'):''}${stepsUI(x)}
 ${x.method==='talk'?caution():x.method==='practice'?practiceCaution():''}${response}
 ${x.feedback?`<div class="${x.done?'source':'notice'}"><b>${x.done?'已完成':'再想一想'}</b><div class="wrap">${e(x.feedback)}</div></div>`:''}
 ${navigation}</section><div class="stack">${box('随堂提问',`<div class="row">${btn('换个说法讲解','explain',x.id,'ghost slim')}${btn('举个例子','example',x.id,'ghost slim')}${btn('我有疑问','askUnit',x.id,'','ask')}</div><div id="explain" aria-live="polite"></div>`)}${box('依据和原文',sourcesList(x))}</div></div>`
}
const compileOrigin=plan=>[...new Set(plan?.providers||[plan?.provider||'rules'])].map(k=>aiNames[k]||'本机规则').join(' + ')
function planItems(plan){
 return plan.units.map((x,i)=>`<details class="syllabus" ${i===0?'open':''}><summary><span>${methodLabel(x.method)}　${e(x.title)}</span><small>${e(x.job||'全员')} · ${x.sources.length} 段依据</small></summary><p>${e(x.goal)}</p>${stepsUI(x)}
 ${['talk','practice'].includes(x.method)?`<div class="source">${e(x.method==='talk'?'教练提问':x.role)}　${e(x.question)}</div>`:''}
 ${x.suggested_job&&!x.job?`<small>建议关注岗位 · ${e(x.suggested_job)}，当前对全员开放</small>`:''}
 ${sourcesList(x)}</details>`).join('')
}
const gapBox=gaps=>gaps.length?box('学员提问',gaps.map(g=>`<article class="history"><b>${e(g.question)}</b><p class="sub">${e(g.job)} · ${g.count} 次</p><div class="row">${btn('补充依据','fillGap',g.id,'ghost slim')}${btn('已处理','resolve',g.id,'ghost slim')}</div></article>`).join('')):''
function pointOptions(x){
 const options=x.all_steps||x.steps
 return `<details class="pointOptions"><summary>学习要点 · <span>${x.steps.length} / ${options.length}</span></summary>
 <small class="onlyPractice">只填写需要模拟的操作，全部留空时使用勾选的原文。</small>
 ${options.map((point,k)=>{
  const active=x.steps.indexOf(point)
  const label=x.actions?.find(a=>a.evidence_index===active)?.label||''
  return `<div class="pointRow"><label class="check"><input type="checkbox" ${active>=0?'checked':''}><span>${e(point)}</span></label>
  <input class="onlyPractice actionLabel" maxlength="80" aria-label="要点 ${k+1} 的操作名称" placeholder="操作名称（选填）" value="${e(label)}"></div>`
 }).join('')}</details>`
}
function editHtml(){
 return draftEdit.units.map((x,i)=>`<details class="box editUnit" data-id="${x.id}" data-method="${x.method}" ${(x.open??!i)?'open':''}>
 <summary><span>${String(i+1).padStart(2,'0')}　${e(x.title)}</span> <span class="methodPill">${methodLabel(x.method)}</span></summary>
 <div class="stack"><div class="between"><b>${e(x.job||'全员')}</b><div class="row">${i?btn('上移','up',i,'ghost slim'):''}${i+1<draftEdit.units.length?btn('下移','down',i,'ghost slim'):''}${draftEdit.units.length>1?btn('本期停用','removeUnit',i,'warn slim'):''}</div></div>
 <div class="grid">${inp('单元名称','title','','text',x.title,'maxlength="120"')}<label>学习方式<select name="method">${opts(Object.entries(methods),x.method)}</select></label></div>
 ${inp('完成目标','goal','','text',x.goal,'maxlength="500"')}
 <div class="grid dialogueFields"><label>模拟角色<input name="role" value="${e(x.role)}" maxlength="60"></label><label>教练提问或情境开场<input name="question" value="${e(x.question)}" maxlength="500"></label></div>
 ${pointOptions(x)}${sourcesList(x)}</div></details>`).join('')
}
document.addEventListener('change',ev=>{
 const unit=ev.target.closest('.editUnit')
 if(!unit)return
 if(ev.target.name==='method'){
  unit.dataset.method=ev.target.value
  unit.querySelector('.methodPill').innerHTML=methodLabel(ev.target.value)
 }
 if(ev.target.name==='title')unit.querySelector('summary span').textContent=String([...document.querySelectorAll('.editUnit')].indexOf(unit)+1).padStart(2,'0')+'　'+ev.target.value
 if(ev.target.type==='checkbox'){
  const n=unit.querySelectorAll('.pointRow input:checked').length
  if(n===0){ev.target.checked=true;toast('请至少保留一个学习要点');return}
  unit.querySelector('.pointOptions summary span').textContent=n+' / '+unit.querySelectorAll('.pointRow').length
 }
})
views.editor=async()=>head('编辑学习路线','',go('取消编辑','build'))+
 `<form data-form="editor" class="stack">${inp('课程名称','courseTitle','','text',draftEdit.title,'maxlength="120"')}<div id="unitEditor" class="stack">${editHtml()}</div><div class="editorFoot row">${submit('保存草稿')}${go('取消','build')}</div></form>`
function readUnits(){
 let form=$('[data-form=editor]')
 draftEdit.title=form.elements.courseTitle.value.trim()
 form.querySelectorAll('.editUnit').forEach((s,i)=>{
  const x=draftEdit.units[i]
  s.querySelectorAll('input[name],select[name]').forEach(t=>x[t.name]=t.value.trim())
  x.open=s.open
  x.all_steps=x.all_steps||x.steps
  const selected=new Map()
  s.querySelectorAll('.pointRow').forEach((row,k)=>{
   if(row.querySelector('input').checked)selected.set(x.all_steps[k],row.querySelector('.actionLabel').value.trim())
  })
  // Preserve the published API's independent point and action order on a title-only edit.
  const same=selected.size===x.steps.length&&x.steps.every(t=>selected.has(t))
  if(!same)x.steps=[...selected.keys()]
  const order=same?(x.actions||[]).map(a=>a.evidence_index):[]
  x.actions=[]
  if(x.method==='practice')for(const evidence_index of new Set([...order,...x.steps.keys()])){
   const label=selected.get(x.steps[evidence_index])
   if(label)x.actions.push({label,evidence_index})
  }
 })
}
function rearrange(i,dir){
 readUnits()
 const list=draftEdit.units
 let item=list.splice(+i,1)[0]
 if(dir)list.splice(+i+dir,0,item)
 $('#unitEditor').innerHTML=editHtml()
 let fields=document.querySelectorAll('.editUnit')
 fields[Math.min(+i+dir,fields.length-1)]?.scrollIntoView({block:'center'})
}
forms.editor=async()=>{
 readUnits()
 let {id,rev,title,units}=draftEdit
 await req('course/'+id+'/edit',{rev,title,units:units.map(({id,title,goal,role,method,question,steps,actions})=>({id,title,goal,role,method,question,steps,actions}))})
 await navigate('build');toast('草稿已保存')
}
async function createPlan(data){
 if(cache.course?.draft&&page==='build'&&!confirm('重新生成将替换已有草稿。是否继续？'))return
 const view=$('#view')
 if(view)view.insertAdjacentHTML('afterbegin','<div class="notice compile" role="status">正在生成培训计划…</div>')
 try{
  const path=await req('course/generate',data)
  await navigate('build');toast('已生成 '+path.units.length+' 项学习任务，请检查后发布')
 }finally{$('.compile')?.remove()}
}
forms.generate=async(f,d)=>{dlg.close();return createPlan(d)}
forms.learn=async(f,d)=>{
 let uid=f.dataset.id
 writing[uid]=d.text
 let r=await req('units/'+uid+'/learn',{text:d.text})
 if(r.done)delete writing[uid]
 await navigate('unit',uid)
 toast(r.done?'已完成本次复述':'可以根据提示再答一次')
}
async function explain(uid,style){
 let r=await req('units/'+uid+'/explain',{style})
 $('#explain').innerHTML=`<div class="source gap"><small>${e(aiNames[r.provider]||'学习提示')} · ${style==='example'?'虚构情境':'辅助讲解'}，请以原文为准</small><div class="wrap gap">${e(r.text)}</div></div>`
}
Object.assign(actions,{
 generateNow:()=>createPlan({}),
 unit:id=>navigate('unit',id),explain:id=>explain(id,'plain'),example:id=>explain(id,'example'),
 askUnit:async id=>{if(unitBack?.id!==cache.unit.id)questions=[];unitBack=cache.unit;await navigate('ask')},
 editPlan:()=>{draftEdit=JSON.parse(JSON.stringify(cache.course.draft));return navigate('editor')},
 up:i=>rearrange(i,-1),down:i=>rearrange(i,1),removeUnit:i=>rearrange(i,0),
 publish:id=>popup('发布这份学习路线？',`<div class="stack"><p>共 ${cache.course.draft.units.length} 项任务。全员内容对企业内所有学员可见，岗位资料仅向相应岗位开放。发布后替换相应的在用课程。</p>${btn('发布并查看','publishNow',id)}${btn('再检查一下','close','','ghost')}</div>`),
 publishNow:async id=>{await req('course/'+id+'/publish',{rev:cache.course.draft.rev});await navigate('journey');toast('课程已发布')},
 mark:async id=>{await req('units/'+id+'/learn',{});await navigate('unit',id)},
 unitPlay:async id=>{cache.sc=await req('scenarios');choose('unit:'+id)},
 finishUnit:async id=>{await req('units/'+id+'/learn',{session_id:attempt.id});await navigate('journey');toast('已记录本次演练')},
 fillGap:id=>{let g=cache.gaps.find(x=>x.id==id);editRule({title:g.question.slice(0,130),job:g.job})},
 resolve:async id=>{await req('gaps/'+id+'/resolve',{});await navigate('gaps');toast('已标记处理')}
})
document.addEventListener('input',ev=>{
 if(ev.target.closest('[data-form=learn]')&&ev.target.name==='text')writing[ev.target.form.dataset.id]=ev.target.value
})

function dashboardStep(id,label,state,link,n,icon='next'){
 return `<button class="stage ${state==='now'?'now':''}" data-act="go" data-v="${link}"><span class="stepCount">${state==='done'?ic('done'):'0'+id}</span><span><b>${e(label)}</b><small>${e(n)}</small></span>${ic(icon)}</button>`
}
views.home=async()=>{
 const [files,c,m,g]=await Promise.all([req('knowledge'),req('course'),req('course/team'),req('gaps')])
 let n=files.filter(x=>x.status==='active').length,p=files.filter(x=>x.status==='pending').length,a=m.items.filter(x=>x.role!=='manager'&&x.id!==u.id),l=c.live,d=c.draft
 const next=p?['审核 '+p+' 份资料','查看待审核','pending']:!n?['上传第一份资料','上传资料','import']:d?['确认培训计划','查看草稿','build']:!l||l.stale_count?['用现有资料编课',l?'更新计划':'生成计划','build']:!a.length?['邀请新人学习','添加学员','team']:['查看学习进度','查看学员','team']
 const stage=(i,ok)=>ok?'done':i===(!n||p?1:!l||d?2:3)?'now':''
 return head('工作台','',n?btn('上传资料','go','import','','upload'):'')+
 `<section class="lead"><div><small>下一步</small><h2>${next[0]}</h2>${btn(next[1],next[2]==='pending'?'pending':'go',next[2],'light','arrow')}</div><img src="/folder.svg" alt=""></section>
 <section class="box sectionless">${dashboardStep(1,'准备资料',stage(1,n&&!p),'folder',n+' 份生效'+(p?' · '+p+' 份待审核':''))}${dashboardStep(2,'发布培训计划',stage(2,l&&!d),'build',d?'有草稿':l?l.units.length+' 项任务':'未发布')}${dashboardStep(3,'学员与进度',stage(3,a.length),'team',a.length+' 名学员')}</section>
 ${g.length?box('待补充',line(ic('ask'),'资料没回答的问题',g[0].question,'go','gaps',pill(g.length+' 条','gold'))):''}
 ${l?box('当前培训',line(ic('journey'),l.title,l.units.length+' 项任务','go','journey',pill('进入学习'))):''}`
}
views.journey=async()=>{
 const [c,notes]=await Promise.all([req('course'),req('feedback')])
 let items=c.live?.units||[],focus=items.find(x=>!x.done&&x.method!=='lookup')||items.find(x=>!x.done)
 const mine=notes.filter(x=>x.uid===u.id)
 cache.route=items
 return head('我的学习',c.live?.title||'')+(items.length?`
 <section class="lead learn"><div><small>${focus?methods[focus.method]+'　/　第 '+(items.indexOf(focus)+1)+' 项':'已完成'}</small><h2>${e(focus?.title||'学习计划已完成')}</h2>
 ${focus?btn(items.some(i=>i.done||i.tries)?'继续学习':'开始学习','unit',focus.id,'light','arrow'):btn('去练习','go','train','light','train')}</div>
 <div class="meter" style="--progress:${Math.round(100*items.filter(x=>x.done).length/items.length)}%"><strong>${items.filter(x=>x.done).length} <small>/ ${items.length}</small></strong><span>已完成</span></div></section>
 <section class="box stack"><div class="between"><h2>学习路线</h2>${railFilters([['all','全部'],['todo','待学'],['done','已完成']],'filterUnits','all')}</div>
 <div id="units">${listUnits('all')}</div></section>`:empty('还没有学习任务',localStudy?'book':'book','浏览资料'))+
 (mine.length?box('带教留言',mine.slice(0,4).map(x=>`<p>${e(x.comment)}</p><small>${e(x.coach)}</small>`).join('')):'')
}
const listUnits=filter=>cache.route.map((x,i)=>filter==='all'||(filter==='done')===!!x.done?line(x.done?ic('done'):String(i+1).padStart(2,'0'),x.title,x.job||'全员','unit',x.id,methodLabel(x.method)):'').join('')||'<small>没有对应的任务</small>'
actions.filterUnits=(v,b)=>{setTab(b);$('#units').innerHTML=listUnits(v)}
const railFilters=(items,act,key)=>`<div class="tabs">${items.map(([k,n])=>`<button type="button" class="${k===key?'on':''}" data-act="${act}" data-v="${e(k)}">${e(n)}</button>`).join('')}</div>`
const empty=(msg,to,label)=>`<section class="box empty"><img src="/folder.svg" alt=""><h2>${e(msg)}</h2>${to?btn(label,'go',to,'','arrow'):''}</section>`
views.build=async v=>{
 const [c,docs,gaps,config]=await Promise.all([req('course'),req('knowledge'),req('gaps'),req('ai')])
 let draft=c.draft,live=c.live,active=docs.filter(x=>x.status==='active'),pending=docs.filter(x=>x.status==='pending')
 cache.course=c;cache.gaps=gaps;cache.active=active;cache.policy=config
 let tab=(v==='live'&&live)?'live':draft?'draft':'live',p=c[tab],isDraft=tab==='draft'
 return head('培训计划','',active.length&&p?btn('重新编课','setupPlan','','ghost','build'):'')+
 `<div class="between">${railFilters([...(draft?[['draft','草稿']]:[]),...(live?[['live','已发布']]:[])],'planTab',tab)}
 ${btn('待补问题 · '+gaps.length,'go','gaps','ghost slim','ask')}</div>`+
 (pending.length?`<div class="notice between">${pending.length} 份资料待审核 ${btn('去审核','pending','','ghost slim')}</div>`:'')+
 (p?`<section class="box stack syllabusBox">
 <div class="between"><div><h2>${e(p.title)}</h2><small>${p.units.length} 项任务　·　${e(compileOrigin(p))}</small></div>
 <div class="row">${isDraft?btn('编辑与排序','editPlan','','ghost')+btn('确认发布','publish',p.id,'','arrow'):go('查看学习路线','journey')}</div></div>
 ${p.stale_count?`<div class="notice">${p.stale_count} 项任务依据已变化，请重新编课。</div>`:''}
 ${p.notes.length?`<details class="notes"><summary>编课记录</summary>${p.notes.map(n=>`<p>${e(n)}</p>`).join('')}</details>`:''}
 <div>${planItems(p)}</div></section>`:active.length?`<section class="box empty"><img src="/folder.svg" alt=""><h2>${active.length} 份资料可用</h2>${btn('生成培训计划','setupPlan','','','build')}</section>`:empty('先添加培训资料','import','上传资料'))
}
views.gaps=async()=>{
 let g=cache.gaps=await req('gaps')
 return head('待补问题','',go('返回计划','build'))+(gapBox(g)||empty('暂无待补问题'))
}
actions.planTab=v=>navigate('build',v)
actions.setupPlan=()=>{
 const config=cache.policy
 popup('生成培训计划',`<form data-form="generate" class="stack">${jobs()}<label>课程名<input name="title" maxlength="120" placeholder="新人学习路线"></label><label>带教重点<textarea name="focus" rows="3" maxlength="600" placeholder="希望新人独立完成什么工作？"></textarea></label>
 <small>${cache.active.length} 份生效资料 · ${u.cloud_scope==='local'?'本机处理':config.allowed.length+' 份已授权 DeepSeek，带教重点一并发送'}</small>${submit('生成草稿')}${!u.demo?btn('使用 DeepSeek 生成','deepPlan','','ghost'):''}</form>`)
}
