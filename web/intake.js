const region=()=>`${fileInput()}<button type="button" id="drop" class="picker" data-act="browse">${ic('upload')}<strong>点击选择或拖入一组文件</strong><small>单批最多 50 份，每份不超过 10 MiB 和 6 万字符。支持 PDF、DOCX、PPTX、XLSX、CSV、MD、TXT。</small></button>`
function savePreview(){
 document.querySelectorAll('.importRow[data-index]').forEach(el=>{
   let r=batch[el.dataset.index]
   if(!r||r.error)return
   r.enabled=el.querySelector('[name=include]').checked
   r.title=el.querySelector('[name=title]').value.trim()
   r.body=el.querySelector('[name=body]').value.trim()
   r.job=el.querySelector('[name=job]').value
   r.checked=el.querySelector('[name=checkdoc]').checked
   r.share=el.querySelector('[name=share]').checked&&r.body===r.originalText
 })
}
async function collect(files){
 if(!files.length)return
 if(batch.length+files.length>50)throw Error('每批最多 50 份，请分批导入')
 pickedFiles=Array.from(files)
 if(!u){account('register');return}
 await processFiles()
}
async function processFiles(){
 savePreview()
 dlg.close()
 batchResult=null
 let files=pickedFiles.slice()
 pickedFiles=[]
 for(let [i,file] of files.entries()){
    $('#busy').textContent='正在本机提取文字 · '+(i+1)+' / '+files.length
    try{
      if(file.size>10485760)throw Error('超过 10 MiB，请拆分文件')
      let fd=new FormData();fd.set('file',file)
      let doc=await req('knowledge/parse',fd)
      let repeat=batch.some(b=>b.body===doc.body)
      batch.push({...doc,file,originalText:doc.body,share:false,job:'',repeat,enabled:!repeat,checked:false})
    }catch(err){if(!u)throw err; batch.push({filename:file.name,error:err.message})}
 }
 await navigate('import')
}
document.addEventListener('change',ev=>{
 if(ev.target.matches('.importRow [name=body]')){
  let row=ev.target.closest('.importRow'),share=row.querySelector('[name=share]')
  share.disabled=ev.target.value.trim()!==batch[row.dataset.index].originalText
  if(share.disabled)share.checked=false
  row.querySelector('.redaction').hidden=!share.disabled
 }
 if(ev.target.id==='batchFile')run(()=>collect(ev.target.files),'正在本机解析文件…')
 if(ev.target.matches('.importRow [name=body],.importRow [name=title],.importRow [name=job]'))ev.target.closest('.importRow').querySelector('[name=checkdoc]').checked=false
})
for(let type of ['dragover','dragleave','drop'])document.addEventListener(type,ev=>{
 const drop=$('#drop')
 if(!drop||dlg.open)return
 ev.preventDefault();drop.classList.toggle('drag',type==='dragover')
 if(type==='drop')run(()=>collect(ev.dataTransfer.files),'正在本机解析文件…')
})
function reviewEntry(x,i){
 if(x.error)return `<div class="notice"><b>${e(x.filename)}</b>　${e(x.error)} ${btn('移出列表','omit',i,'ghost slim')}</div>`
 return `<section class="importRow" data-index="${i}">
 <div class="between"><label class="check"><input name="include" type="checkbox" ${x.enabled?'checked':''}>${e(x.filename)}</label><div class="row">${pill(x.body.length+' 字符','gray')}${x.repeat?pill('批中重复','gold'):''}${btn('移出列表','omit',i,'ghost slim')}</div></div>
 <div class="grid"><label>资料标题<input name="title" maxlength="150" value="${e(x.title)}"></label>${jobs(x.job)}</div>
 ${(x.warnings||[]).map(t=>`<div class="notice">${e(t)}</div>`).join('')}
 <label>核对正文<textarea name="body" maxlength="60000" rows="4">${e(x.body)}</textarea></label>
 <label class="check"><input type="checkbox" name="share" ${x.share?'checked':''} ${x.body!==x.originalText?'disabled':''}>学员可查看和下载完整原件</label>
 <small class="redaction" ${x.body===x.originalText?'hidden':''}>正文已修改，仅分享文字版。</small>
 <label class="check"><input type="checkbox" name="checkdoc" ${x.checked?'checked':''}>我已核对内容和岗位，确认生效</label>
 </section>`
}
views.import=async()=>{
 let items=batchResult?.items
 return head('上传资料','',go('返回资料库','folder'))+
 (items?box('本次导入',items.map(x=>`<div class="between history"><b>${e(x.title)}</b>${pill(status[x.status]||(x.status==='failed'?'未保存':'重复，已跳过'),x.status==='active'?'':'gold')}<small>${e(x.reason)}</small></div>`).join('')+`<div class="row gap">${btn('查看待审资料','pending','','ghost')}${go('培训计划','build')}</div>`):'')+
 (batch.length?fileInput():region())+(batch.length?`<form data-form="intake" class="box stack">
 <div class="between"><h2>检查提取结果 · ${batch.length} 份</h2>${btn('继续添加','browse','','ghost slim')}</div>
 <p class="sub">默认只保存文字。分享原件前，请核对图片、备注和个人信息。</p>
 ${batch.map(reviewEntry).join('')}
 <div class="between"><div><b>保存后生成学习路线</b><div class="sub">只使用生效资料。${u.demo?'体验空间只在本机处理。':u.cloud_scope==='local'?'默认在本机生成。选择 DeepSeek 后，需确认允许发送的资料。':'将按已授权范围编课。新资料需单独授权才能使用 DeepSeek。'}</div></div>${pill('不会自动发布')}</div>
 <div class="row">${submit('保存并编课')}${!u.demo?'<button class="btn ghost" value="cloud">用 DeepSeek 编课</button>':''}<button class="btn ghost" value="only">仅保存资料</button></div></form>`:
 `<div class="grid">${box('还没有文件？',line(ic('mic'),'访谈负责人或师傅','通过追问把口头经验整理成资料','go','interview'))}${box('也可以直接开始',line(ic('add'),'粘贴一段做法','写一条交接要求或工作规范','newrule','manual'))}</div>`)
}
forms.intake=async(f,d,fd,action)=>{
 savePreview()
 let docs=batch.filter(x=>x.enabled&&!x.error)
 if(!docs.length)throw Error('请至少勾选一份可用文件')
 if(docs.some(x=>!x.title||!x.body))throw Error('请补齐资料标题和正文')
 const result={items:[]},retry=[]
 for(let x of docs){
   try{
     const entry={title:x.title,body:x.body,job:x.job,filename:x.filename,partial:!!x.warnings?.length}
     if(x.share){
       const form=new FormData()
       for(const k of ['title','body','job','partial'])form.set(k,entry[k])
       form.set('file',x.file)
       result.items.push(await req('originals',form))
     }else result.items.push((await req('intake',{entries:[entry]})).items[0])
   }catch(err){
     if(!u)throw err
     result.items.push({status:'failed',title:x.title,reason:err.message});retry.push(x)
   }
 }
 batchResult=result
 for(let [i,x] of result.items.entries()){
  if(x.status==='pending'&&docs[i].checked&&!x.conflicts.length&&!x.reason.includes('模型指令')){
   try{Object.assign(x,await req('knowledge/'+x.id+'/review',{action:'approve',note:'导入时负责人逐份确认'}));x.reason='负责人已核对'}catch(err){x.reason=err.message}
  }
 }
 batch=retry
 await navigate('import')
 if(retry.length){toast('有文件未保存，请修改后重试');return}
 if(result.items.some(x=>x.status==='pending')){
    toast('有条目需审核。请先核实，再生成完整培训。');return
 }
 if(action!=='only'&&result.items.some(x=>x.status==='active')){
   if((await req('course')).draft&&!confirm('继续生成将替换原有培训草稿。已发布版本仍然保留。是否继续？'))return
   if(action==='cloud')return actions.deepPlan()
   await createPlan({})
 }
}
async function templates(){
 popup('选用补充模板',`<div class="stack"><p class="sub">这里的示例可以随时取用。它们不会改变企业的培训类型。</p><div class="row">${packs.map(x=>btn(x.name,'templatePack',x.id,'ghost slim')).join('')}</div><div id="extra"></div></div>`)
}
Object.assign(actions,{
 browse:()=>{$('#batchFile').value='';$('#batchFile').click()},
 pending:()=>navigate('folder','pending'),
 omit:i=>{savePreview();batch.splice(+i,1);return navigate('import')},
 templatePack:async v=>{
   let p=await req('pack?industry='+encodeURIComponent(v));cache.tpl=v
   $('#extra').innerHTML=p.rules.map((r,i)=>`<div class="history"><h3>${e(r.title)}</h3><p>${e(r.body)}</p>${btn('送入待审核','adopt',i,'ghost slim')}</div>`).join('')
 }
})
