
let reader=null,folderMode=false,fileKind='',showCovers=false
const fileType=x=>({PPTX:'课件',PDF:'PDF',DOCX:'文档',XLSX:'表格',CSV:'表格'})[extLabel(x)]||'文字'
const extLabel=x=>x.original?x.original.filename.split('.').at(-1).toUpperCase():'文字'
const bytesLabel=n=>n<1024?n+' B':n<1048576?Math.ceil(n/1024)+' KB':(n/1048576).toFixed(1)+' MB'
const fileGlyph=x=>`<span class="fileGlyph" data-ext="${e(extLabel(x))}">${ic('file')}<b>${e(extLabel(x))}</b></span>`
const openedPage=s=>Number(String(s||'').match(/(?:幻灯片\s*|第\s*)(\d+)(?:\s*页|(?<=\d)(?=\s*·|\s*$))/)?.[1])||1
function fileRows(){
 const pending=folderTab==='pending'
 const docs=cache.docs.filter(x=>(!fileKind||fileType(x)===fileKind)&&(!folderTab||x.status===folderTab||folderTab==='old'&&!['active','pending'].includes(x.status))&&(!browseCategory||x.topics?.includes(browseCategory)||browseCategory==='原件'&&x.original)&&[x.title,x.body,x.job,x.original?.filename].join(' ').toLowerCase().includes(browseQuery.toLowerCase()))
 if(showCovers&&docs.length){
   requestAnimationFrame(paintCovers)
   return `<div class="covers">${docs.map(x=>`<article class="cover"><button class="coverLink" data-act="source" data-v="${x.id}"><span class="coverFace" data-doc="${x.id}">${fileGlyph(x)}</span>
    <strong>${e(x.title)}</strong><small>${e(extLabel(x))}　·　<span data-pages="${x.id}"></span>${bytesLabel(x.original.size)}</small></button>
    <div class="coverActions">${btn('看原件','source',x.id,'ghost slim','book')}${btn('提问','askDoc',x.id,'quiet slim','ask')}</div></article>`).join('')}</div>`
 }
 return rows(docs,'没有符合条件的资料。',x=>`<article class="fileRow">
 <button type="button" class="docLink" data-act="source" data-v="${x.id}">${fileGlyph(x)}<span><strong>${e(x.title)}</strong><small>${e(x.job||'全员')} · ${x.original?bytesLabel(x.original.size)+' · ':''}v${x.version}　${e(x.original?fileType(x):(x.topics||[x.category]).slice(0,2).join(' / '))}</small></span></button>
 <div class="fileActions">${folderMode?pill(status[x.status],x.status==='pending'?'gold':x.status==='active'?'':'gray'):''}
 ${btn(x.original?'看原件':'阅读','source',x.id,'ghost slim')}
 ${folderMode?btn(x.status==='pending'?'审核':'管理','rule',x.id,x.status==='pending'?'slim':'quiet slim'):btn('提问','askDoc',x.id,'quiet slim','ask')}</div></article>`)
}
async function library(ops,v){
 folderMode=ops
 cache.docs=ops?await req('knowledge'):await topics()
 cache.rules=cache.docs
 let docs=cache.docs
 showCovers=!ops&&docs.length>0&&docs.length<=9&&docs.every(x=>x.original&&['PDF','PPTX','DOCX','XLSX'].includes(extLabel(x)))
 browseQuery=browseCategory=fileKind='';folderTab=v||''
 let tags=[...new Set(docs.flatMap(x=>x.topics||[x.category]).filter(Boolean))]
 let count=docs.filter(x=>x.status==='pending').length
 const kinds=[...new Set(docs.map(fileType))]
 const meaningful=tags.filter(t=>docs.length===1||!docs.every(x=>x.topics?.includes(t)))
 const tagFilter=meaningful.length>5?`<select class="topicDropdown" aria-label="主题" id="selectTopic">${opts([['','全部主题'],...meaningful.map(t=>[t,t])])}</select>`:''
 const filters=tagFilter||(meaningful.length||docs.some(x=>x.original)?railFilters([['','全部主题'],...(docs.some(x=>x.original)?[['原件','有原件']]:[]),...meaningful.map(t=>[t,t])],'category',''):'')
 return head('资料库',localStudy?'酒店内训素材 · 课件中的案例仅供学习':'',ops?btn('上传资料','go','import','','upload')+btn('更多','moreIn','','ghost','down'):localStudy?btn('开始学习','go','journey','','journey'):'')+
 (ops?railFilters([['','全部 '+docs.length],['pending','待审核 '+count],['active','已生效'],['old','历史版本']],'fileTab',folderTab):'')+
 (docs.length?`<section class="box stack library">
 <div class="between"><label class="finder">${ic('search')}<input id="topicSearch" type="search" placeholder="搜索标题、文件名或正文" aria-label="搜索资料"></label><small>${docs.length} 份资料　·　${docs.filter(x=>x.original).length} 份原件</small></div>
 <div class="between"><div class="chips">${kinds.length>1&&docs.some(x=>x.original)?railFilters([['','全部'],...kinds.map(t=>[t+'',t+' '+docs.filter(x=>fileType(x)===t).length])],'kind',''):''}</div>${localStudy?'':`<div class="chips">${filters}</div>`}</div>
 <div id="topicRows">${fileRows()}</div></section>`:empty('资料库为空',ops?'import':'',ops?'上传资料':''))+
 (ops&&docs.some(x=>x.status==='active')?`<div class="endcap">${go('去培训计划','build')}</div>`:'')
}
views.folder=v=>library(true,v)
views.book=()=>library(false,'')
actions.moreIn=()=>popup('添加资料',`<div class="stack">${line(ic('add'),'手动填写','', 'newrule','manual')}${line(ic('mic'),'访谈师傅','','go','interview')}${line(ic('book'),'补充模板','','templates','')}</div>`)
actions.kind=(v,b)=>{fileKind=v;setTab(b);$('#topicRows').innerHTML=fileRows()}
document.addEventListener('change',ev=>{if(ev.target.id==='selectTopic'){browseCategory=ev.target.value;$('#topicRows').innerHTML=fileRows()}})
actions.fileTab=(v,b)=>{folderTab=v;setTab(b);$('#topicRows').innerHTML=fileRows()}
actions.category=(v,b)=>{browseCategory=v;setTab(b);$('#topicRows').innerHTML=fileRows()}
document.addEventListener('input',ev=>{
 if(ev.target.id==='topicSearch'){browseQuery=ev.target.value.trim();$('#topicRows').innerHTML=fileRows()}
 if(ev.target.id==='findText')showText(ev.target.value.trim())
})
function releaseReader(){

 reader=null;dlg.classList.remove('reading')
}
dlg.addEventListener('close',()=>{if(!dlg.open)releaseReader()})
const fileUrl=(x,query='')=>'/api/originals/'+x.id+query
async function binaryRead(x,query){
 let r=await fetch(fileUrl(x,query),{cache:'no-store',headers:{'X-Studio-Account':String(u.id)}})
 if(!r.ok)throw Error((await r.json().catch(()=>({}))).detail||'请重新打开资料')
 return r
}
function showText(search=''){
 const body=reader.text??reader.x.body
 let target=$('#readerText')
 if(!search){target.textContent=body;$('#hitCount').textContent='';return}
 const chunks=body.split(search)
 $('#hitCount').textContent=chunks.length-1+' 处'
 target.innerHTML=chunks.map(e).join(''+'<mark>'+e(search)+'</mark>')
 target.querySelector('mark')?.scrollIntoView({block:'center'})
}
async function loadSheet(n){
 let r=reader
 let preview=$('#preview')
 if(!r||!preview)return
 let seq=++r.seq
 preview.innerHTML='<div class="waitSheet">正在打开文件…</div>'
 try{
  let resp=await binaryRead(r.x,'/preview?page='+n)
  let blob=await resp.blob()
  if(reader!==r||r.seq!==seq||!dlg.open)return
  let count=Number(resp.headers.get('X-Pages'))

  const dataURL=await new Promise((resolve,reject)=>{let f=new FileReader();f.onload=()=>resolve(f.result);f.onerror=()=>reject(Error('图片解码失败'));f.readAsDataURL(blob)})
  if(reader!==r||r.seq!==seq||!dlg.open)return
  r.page=n;r.total=count
  preview.innerHTML=`<img class="paperImg" src="${dataURL}" alt="${e(r.x.title)} 第 ${n} 页">`
  const pageText=r.x.body.split(/【(?:幻灯片\s*|第\s*)(\d+)(?:\s*页)?】/g)
  let at=pageText.findIndex((t,i)=>i%2===1&&Number(t)===n)
  if(at>0&&pageText[at+1]?.trim()&&['PDF','PPTX'].includes(extLabel(r.x)))preview.insertAdjacentHTML('beforeend',`<section class="phoneExcerpt"><b>第 ${n} 页 · 文字</b><div class="wrap">${e(pageText[at+1].trim())}</div></section>`)
  preview.scrollTop=preview.scrollLeft=0
  $('#pager').innerHTML=`<button type="button" data-act="turnPage" data-v="-1" aria-label="上一页" ${n===1?'disabled':''}>${ic('prev')}</button><span>第 <input type="number" id="pageNo" aria-label="页码" value="${n}" min="1" max="${count}"> / ${count} 页</span><button type="button" data-act="turnPage" aria-label="下一页" data-v="1" ${n===count?'disabled':''}>${ic('next')}</button>${btn(preview.classList.contains('large')?'适应':'放大','zoom','','quiet slim')}`
 }catch(err){if(reader===r&&r.seq===seq)preview.innerHTML=`<section class="empty"><p>${e(err.message)}</p>${btn('查看文字','readTab','text','ghost slim')}</section>`}
}
function paperTab(v){
 let r=reader
 ++r.seq;r.tab=v
 let x=r.x,isLayout=x.original&&['DOCX','PPTX','XLSX','PDF'].includes(extLabel(x))
 let mode=v==='raw'&&isLayout
 $('#readerNav').innerHTML=railFilters([...(x.original?[['raw','原件']]:[]),['text','文字版']],'readTab',v)+
 (mode?'<div id="pager" class="pageBar"></div>':'<div class="inlineSearch"><input type="search" id="findText" aria-label="查找正文" placeholder="在文中查找"><small id="hitCount"></small></div>')
 $('#paper').innerHTML=mode?'<div id="preview"></div>':'<article id="readerText"></article>'
 if(mode){loadSheet(r.page);return}
 r.text=null
 if(v==='raw'){
  let seq=r.seq
  binaryRead(x,'?download=1').then(resp=>resp.arrayBuffer()).then(bytes=>{
   if(reader!==r||r.seq!==seq)return
   try{r.text=new TextDecoder('utf-8',{fatal:true}).decode(bytes)}catch{r.text=new TextDecoder('gb18030').decode(bytes)}
   showText()
  }).catch(err=>{if(reader===r&&r.seq===seq)$('#readerText').textContent=err.message})
 }else showText()
}
function showReader(x,loc=''){
 popup(x.title,`<section class="readbody"><div class="subbar"><small>${e(x.original?.filename||'仅保存了文字')}　·　v${x.version}</small>
 <div class="row">${x.original?btn('下载原件','downloadDoc','','quiet slim','download'):''}${x.status==='active'?btn('问这份资料','askInside','','slim','ask'):''}</div></div>
 <div class="booksplit"><div class="pageCol"><div id="readerNav"></div><div id="paper"></div></div>
 <aside id="readingChat" hidden></aside></div></section>`)
 dlg.classList.add('reading')
 reader={x,page:['PDF','PPTX'].includes(extLabel(x))?openedPage(loc):1,seq:0,messages:[]}
 paperTab(x.original?'raw':'text')
}
actions.source=async v=>{
 let [id,...loc]=String(v).split('|')
 let x=(await req('knowledge')).find(d=>d.id==id)
 if(!x)throw Error('资料已更新，请重新打开。')
 const locator=loc.join('|')
 showReader(x,locator)
 if(locator&&!['PPTX','PDF'].includes(extLabel(x))){
  const ref=questions.flatMap(q=>q.r.citations||[]).concat(cache.unit?.sources||[]).find(c=>
    c.id===x.id&&c.version===x.version&&c.locator===locator&&c.quote)
  if(ref)revealText(ref.quote)
 }
}
actions.turnPage=v=>{let n=reader.page+Number(v);if(n>=1&&n<=reader.total)loadSheet(n)}
actions.readTab=v=>paperTab(v)
actions.zoom=(v,b)=>{let large=$('#preview').classList.toggle('large');b.textContent=large?'适应':'放大'}
document.addEventListener('change',ev=>{if(ev.target.id==='pageNo'&&reader){
 let n=Number(ev.target.value)
 if(Number.isInteger(n)&&n>0&&n<=reader.total)loadSheet(n);else ev.target.value=reader.page
}})
document.addEventListener('keydown',ev=>{
 if(!reader||!$('#preview')||/INPUT|TEXTAREA/.test(ev.target.tagName))return
 if(['ArrowLeft','ArrowRight'].includes(ev.key)){ev.preventDefault();actions.turnPage(ev.key==='ArrowLeft'?-1:1)}
})
actions.downloadDoc=async()=>{
 let x=reader.x
 let response=await binaryRead(x,'?download=1'),blob=await response.blob()
 let url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=x.original.filename
 document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)
}
actions.askDoc=async id=>{await actions.source(id);actions.askInside()}
actions.askInside=()=>{
 let pane=$('#readingChat')
 pane.hidden=!pane.hidden
 if(pane.hidden||pane.innerHTML)return
 pane.innerHTML=`<div class="between"><strong>只问这份资料</strong>${btn('收起','askInside','','quiet slim')}</div>${caution()}<div class="docFeed" id="docFeed">${reader.tab==='raw'&&['PPTX','PDF'].includes(extLabel(reader.x))?btn('这一页讲了什么？','askPage','','ghost slim','file'):''}</div><form data-form="askFile" class="stack"><textarea name="text" maxlength="600" required rows="2" placeholder="输入问题"></textarea>${submit('提问')}</form>`
 pane.querySelector('textarea').focus()
}
actions.askPage=()=>{
 const f=$('form[data-form=askFile]')
 f.elements.text.value='第'+reader.page+'页讲了什么？'
 return forms.askFile(f,{text:f.elements.text.value})
}
function revealText(quote){
 if(innerWidth<=890)$('#readingChat').hidden=true
 paperTab('text')
 if(quote&&reader.x.body.includes(quote)){
  $('#findText').value=quote
  showText(quote)
 }
}
actions.goExcerpt=v=>{
 const [i,j]=v.split('|')
 revealText(reader.messages[i].response.citations[j].quote)
}
forms.askFile=async(f,d)=>{
 const r=reader,x=r.x,text=d.text.trim()
 if(!text)throw Error('请输入问题')
 let response=await req('ask',{smart:true,question:text,context_ids:[x.id],limit_to_context:true,context_refs:r.messages.at(-1)?.response.citations.slice(0,6).map(c=>({id:c.id,locator:c.locator||''}))||[],record_gap:false})
 if(r!==reader)return
 r.messages.push({text,response})
 let feed=$('#docFeed')
 feed.innerHTML=r.messages.map(({text:q,response:a},i)=>bubble('learner',q,'我')+
  answerBubble(q,a.citations.length===1&&!a.partial?a.citations[0].quote:a.answer,aiNames[a.provider]||'资料检索')+
  a.citations.map((c,j)=>['PPTX','PDF'].includes(extLabel(x))?
   btn('查看 '+(c.locator||'来源'),'goPage',openedPage(c.locator),'ghost slim','file'):
   btn('定位 '+(c.locator||'原文'),'goExcerpt',i+'|'+j,'ghost slim','search')).join('')).join('')
 f.reset();feed.scrollTop=feed.scrollHeight
}
actions.goPage=v=>{reader.page=+v;paperTab('raw');if(innerWidth<=890)$('#readingChat').hidden=true}


async function paintCovers(){
 for(let el of document.querySelectorAll('.coverFace[data-doc]')){
   if(!el.isConnected)return
   let x=cache.docs.find(x=>x.id==el.dataset.doc)
   if(!x||!x.original)continue
   try{
    const resp=await binaryRead(x,'/preview?page=1')
    const bitmap=await resp.blob()
    if(!el.isConnected)return
    let file=new FileReader()
    file.onload=()=>{
     if(!el.isConnected)return
     el.innerHTML=`<img src="${file.result}" alt="" class="${extLabel(x)==='PPTX'?'slideThumb':''}">`
     el.closest('button').querySelector('[data-pages]').textContent=resp.headers.get('X-Pages')+' 页　·　'
    }
    file.readAsDataURL(bitmap)
   }catch{/* Preserve the file icon and download option when preview is unavailable. */}
 }
}
