let browseCategory='',browseQuery=''
const cite=(r,i)=>`<div class="source"><b>${r.quote?'['+(i+1)+'] ':''}${e(r.title)}</b> · v${e(r.version)} <small>${e(r.locator||sources[r.source]||r.source||'')}</small>
 ${r.quote?`<details><summary>展开这段依据</summary><div class="wrap">${e(r.quote)}</div></details>`:''}
 ${btn('查看来源','source',r.id+'|'+(r.locator||''),'ghost slim')}</div>`
function follow(){
 let x=questions.at(-1)?.r.citations||[]
 return x.length?`<label class="check"><input type="checkbox" name="context" checked>接着上次的依据问 · ${new Set(x.map(r=>r.id)).size} 份资料</label>`:unitBack?`<label class="check"><input type="checkbox" name="context" checked>结合正在学习的任务</label>`:''
}
// Highlight matching lines in-place, keeping the complete quoted context.
function answerBubble(question,text,meta){
 const lines=text.split('\n')
 if(lines.length<3)return bubble('customer',text,meta)
 const words=new Set([...question.matchAll(/(?=([\p{L}\p{N}]{2}))/gu)].map(m=>m[1]).filter(w=>!['什么','怎么','哪些','讲了','如何','一下','资料','可以'].includes(w)))
 const scores=lines.map(line=>[...words].filter(word=>line.includes(word)).length)
 const top=Math.max(...scores)
 const body=lines.map((s,i)=>top>=2&&scores[i]===top?`<mark>${e(s)}</mark>`:e(s)).join('\n')
 return `<div class="talk customer"><small>${e(meta)}</small>${body}</div>`
}
function drawQ(){
 return questions.map(({q,r},i)=>bubble('learner',q,'我')+answerBubble(q,r.answer,`AI 师傅 · ${aiNames[r.provider]||(r.mode==='ai'?'AI 选段':'资料检索')}${r.grounded?'':' · 缺少依据'}`)+(r.citations||[]).map(cite).join('')+(r.gap_id?'<small>已把缺少依据的问题交给负责人补充。</small>':'')+`<div>${btn('朗读','sayQ',i,'ghost slim','voice')}</div>`).join('')||bubble('customer',unitBack?'你正在学「'+unitBack.title+'」。哪一步让你拿不准？':'今天有什么想问的？','AI 师傅')
}
views.ask=async()=>{
 let data=await topics()
 let samples=u.demo&&u.industry==='universal'?['外发文件由谁确认最终版本，如何分享，发完要登记什么？','可以先把草稿给客户看吗？','项目负责人请假，谁能代审？']:data.slice(0,5).map(x=>x.title+'有哪些要求？')
 return head('问 AI 师傅','',(unitBack?btn('返回刚才的任务','unit',unitBack.id):'')+btn('清空对话','clear','','ghost slim'))+
 caution()+`<div class="split"><div class="box stack"><div class="feed stack" id="qfeed" aria-live="polite">${drawQ()}</div>${composer('ask','输入一个具体问题，可以接着追问…','提问')}${localStudy?'':'<label class="check"><input id="allowGap" type="checkbox" checked>把未解决的问题交给负责人</label>'}</div>
 <div class="stack">${box('可以试着问',`<div class="row gap">${samples.map(t=>btn(t,'fill',t,'ghost slim')).join('')||'<small>当前没有你能查阅的资料。</small>'}</div>`)}
 ${box('知识库',rows(data.slice(0,5),'请负责人先添加或审核资料。',r=>line(ic('book'),r.title,(r.job||'全员')+' · v'+r.version,'source',r.id)),go('查看全部','book'))}</div></div>`
}
forms.ask=async(f,d)=>{
 let text=d.text.trim();if(!text)throw Error('请输入问题')
 let context=d.context?[...new Set((questions.at(-1)?.r.citations?.length?questions.at(-1).r.citations:unitBack?.sources||[]).map(r=>r.id))]:[]
 let refs=d.context?(questions.at(-1)?.r.citations?.length?questions.at(-1).r.citations:unitBack?.sources||[]):[]
 let r=await req('ask',{smart:true,question:text,context_ids:context.slice(0,8),context_refs:refs.slice(0,8).map(c=>({id:c.id,locator:(c.locator||'').slice(0,500)})),record_gap:!!$('#allowGap')?.checked})
 questions.push({q:(d.context?'追问 · ':'')+text,r})
 $('#qfeed').innerHTML=drawQ();$('#follow').innerHTML=follow()
 f.elements.text.value='';scrollChat()
}
function policyForm(a,compact=false){
 let allowed=a.allowed
 if(u.demo)return '<div class="source">体验空间只使用本机处理。创建企业后，可以按资料版本配置 DeepSeek。</div>'
 return `<form data-form="policy" class="box stack" data-compact="${compact?'yes':'no'}">
 <div class="between"><h2>DeepSeek</h2>${pill(a.connected?'已配置密钥':'未配置密钥',a.connected?'':'gray')}</div>
 <div class="sub">${e(a.model)}　今日请求 ${a.usage.calls} / ${a.quota}　消耗 ${a.usage.tokens} tokens　失败 ${a.usage.errors} 次</div>
 <small>本机所有企业合计每日最多 ${a.server_limit} 次。${a.server_full?'今日已用完，将在本机处理。':''}${a.permitted?'':'当前企业未获服务端许可。'}</small>
 ${a.last.state&&a.last.state!=='ok'?`<div class="notice">上次请求 · ${e(a.last.state)}。服务不可用或达到限额时，使用本机模型或规则。</div>`:''}
 <label>使用范围<select name="scope">${opts([['local','仅本机处理'],['course','仅用 DeepSeek 建课'],['all','DeepSeek 建课和互动']],a.scope)}</select></label>
 <div class="stack" id="allowedScope" ${a.scope==='local'?'hidden':''}>
 <div class="notice">所选文件的标题、岗位、带教重点和相关文字会发送至 DeepSeek，分批建课可能覆盖全部所选内容。「建课和互动」还可发送问题、作答和相关情境。原文件与录音保留在本机。请先移除敏感信息。</div>
 <label>每日最多请求次数<input name="quota" type="number" required min="1" max="1000" value="${a.quota}"></label>
 <div class="between"><b>允许发送的资料版本</b>${btn('选中当前列表','allowAll','','ghost slim')}</div>
 <div class="scroll">${a.sources.map(s=>`<label class="check permission"><input name="allowed" type="checkbox" value="${s.id}" ${allowed.includes(s.id)?'checked':''}><span>${e(s.title)} · v${s.version}<br><small>${e(s.job||'全员')} · ${s.chars} 字符</small></span></label>`).join('')||'<small>请先保存并审核资料。</small>'}</div>
 <small>新材料与新版本不会自动进入授权范围。包含未授权来源的请求在本机完成。费用按实际用量计。</small>
 <label class="check"><input type="checkbox" name="consent">我已核实资料与对话的发送范围，同意按上述设置调用 DeepSeek</label></div>
 ${submit(compact?'保存设置并生成课程':'保存模型设置')}
 </form>`
}
views.settings=async (tab='model')=>{
 const a=await req('ai')
 const jobsBox=box('岗位与练法',u.jobs.map(x=>line(ic('team'),x.job,x.modes.map(m=>modes[m]).join(' · '),'job',x.job)).join(''),btn('新岗位','job','','ghost slim','add'))
 const review=`<form class="box stack" data-form="settings"><h2>资料审核</h2>${reviewSelect(u.review)}
 <label class="check"><input type="checkbox" name="ai" ${u.enabled_ai?'checked':''}>允许 AI 生成</label><small>${u.model?'本机 Qwen 已就绪。':'本机无语言模型。'}关闭后将撤销云端授权。</small>${submit('保存企业设置')}</form>`
 return head('企业设置','')+railFilters([['model','模型'],['jobs','岗位'],['review','审核与权限']],'settingsTab',tab)+
   `<div class="preference">${tab==='jobs'?jobsBox:tab==='review'?review:policyForm(a)}</div>`
}
actions.settingsTab=v=>navigate('settings',v)
document.addEventListener('change',ev=>{if(ev.target.name==='scope')$('#allowedScope').hidden=ev.target.value==='local'})
actions.allowAll=()=>document.querySelectorAll('[name=allowed]').forEach(el=>el.checked=true)
forms.policy=async(f,d,fd)=>{
 const data={scope:d.scope,quota:+d.quota||30,allowed:fd.getAll('allowed').map(Number),consent:!!d.consent}
 await req('ai',data);u=await req('me')
 if(f.dataset.compact==='yes'){dlg.close();if($('#view')&&page==='build')await navigate('build');return createPlan(f.courseOptions||{})}
 await navigate('settings');toast('已更新模型与资料授权')
}
actions.deepPlan=async()=>{
 const form=page==='build'?$('[data-form=generate]'):null
 if(form&&!form.reportValidity())return
 const options=form?Object.fromEntries(new FormData(form)):{}
 let a=await req('ai')
 popup('选择编课资料',policyForm({...a,scope:a.scope==='local'?'course':a.scope},true))
 const policy=dlg.querySelector('form');if(policy)policy.courseOptions=options
}
