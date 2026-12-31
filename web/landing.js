let pickedFiles=[],batch=[],batchResult=null,unitBack=null,writing={},pendingFocus='',draftEdit,courseView='live'
const accept='.txt,.md,.pdf,.csv,.docx,.pptx,.xlsx'
const fileInput=()=>`<input id="batchFile" type="file" accept="${accept}" multiple hidden>`
const sampleLabel='用示例资料体验'
function account(mode){
 let reg=mode==='register',add=mode==='member'
 popup(add?'创建学员账号':reg?'创建企业空间':'登录上手',`<form data-form="${mode}" class="stack">
 ${pickedFiles.length?`<div class="source">已选 ${pickedFiles.length} 份文件，${e(pickedFiles[0].name)}${pickedFiles.length>1?' 等':''}。登录或创建空间后在本机解析。</div>`:''}
 ${reg?inp('企业名称','org','公司或团队名称'):''}${add?jobs(u.job,false):''}
 ${reg||add?inp(add?'学员姓名':'负责人姓名','name','用于显示'):''}
 ${inp('登录名','username','至少 3 位','text','','minlength="3" autocomplete="username"')}${inp('密码','password','至少 8 位','password','',`minlength="8" autocomplete="${mode==='login'?'current':'new'}-password"`)}
 ${reg?'<small>稍后可以添加岗位、学员及资料审核规则。</small>':''}${add?'<small>用独立账号登录，学员只能查看全员和自己岗位的生效资料。</small>':''}
 ${submit(add?'创建学员':reg?'创建并继续':'登录') }${!add?btn(reg?'已有账号，去登录':'创建新企业',reg?'login':'register','','ghost'):''}</form>`)
}
const reviewSelect=v=>`<label>资料审核<select name="review">${opts([['smart','分级审核 · 关键内容需确认'],['all','全部由负责人审核']],v)}</select></label>`

const localStudy=location.port==='8797'
let area='manage'
const localCover=()=>`<div class="gate">${brand}<h2>酒店培训资料</h2><p>在这台 Mac 上双击「打开酒店资料.command」。</p></div>`
function welcome(){
 dlg.close()
 if(localStudy){app.innerHTML=localCover();return}
 app.innerHTML=`<main class="entry">
 <header>${brand}<div class="row">${btn('登录','login','','ghost')}${btn('创建企业','register')}</div></header>
 <section class="introCard">
 <div class="letter"><small>企业培训　 /　上手</small><h1>新人第一课，<br>从公司资料开始。</h1><div class="flowwords">原件阅读　 /　随时提问　 /　岗位演练</div>
 <button class="sampleBtn" data-act="demo" data-v="universal">${ic('play')} 用示例资料体验 ${ic('arrow')}</button></div>
 <section class="dropZone">${fileInput()}<button id="drop" data-act="browse"><img src="/folder.svg" alt=""><h2>上传企业知识库</h2><p>点击选择文件，或拖到这里</p><span>PDF · DOCX · PPTX · XLSX · TXT · MD · CSV</span></button><small>${ic('shield')} 本机解析　·　云端调用需授权</small></section>
 </section>
 </main>`
}
Object.assign(paths,{
 journey:'M6 4a2 2 0 1 1-4 0 2 2 0 0 1 4 0zm0 0h9a4 4 0 0 1 0 8H9a4 4 0 0 0 0 8h9m4 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0z',
 build:'M5 4h14v17L12 17l-7 4zM9 8h6M9 11h4',play:'M9 5l11 7-11 7z',exit:'M9 3H4v18h5M10 12h12m-5-5 5 5-5 5',swap:'M3 7h17l-4-4M21 17H4l4 4',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',shield:'M12 2l8 3v7q0 6-8 10-8-4-8-10V5zM8 11l3 3 5-5',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0zm-2 5 6 6',more:'M5 12h.1M12 12h.1M19 12h.1',
 back:'M20 12H4l7-7M4 12l7 7',done:'m5 13 4 4L19 6',next:'m9 6 6 6-6 6',prev:'m15 6-6 6 6 6',down:'m6 9 6 6 6-6',file:'M5 3h9l5 5v13H5zM14 3v5h5M9 12h6M9 16h4',
 train:'M4 3h12a2 2 0 0 1 2 2v8H9l-5 4V3zm6 14h6l4 4V9'
})
const managerPages={home:'工作台',folder:'资料库',build:'培训计划',team:'学员'}
const personPages={journey:'我的学习',book:'资料库',ask:'问 AI',train:'练习室'}
const subPages={practice:'train',lesson:'book',unit:'journey',interview:'folder',import:'folder',editor:'build',clock:'train',gaps:'build'}
const chooseArea=k=>{
 const p=subPages[k]||k
 if(!mgr()||localStudy||personPages[p])area='learn'
 else if(managerPages[p]||p==='settings')area='manage'
}
const rail=(tabs,key)=>Object.entries(tabs).map(([k,n])=>`<button data-act="go" data-v="${k}" class="railLink ${key===k?'active':''}" ${key===k?'aria-current="page"':''}>${ic(k)}<span>${n}</span></button>`).join('')
function shell(html){
 chooseArea(page)
 let key=subPages[page]||page,ops=area==='manage',tabs=ops?managerPages:personPages
 let cloud=u.cloud_scope==='all'?'DeepSeek · 按授权范围':u.cloud_scope==='course'?'DeepSeek · 仅建课':u.ai?'本机 AI':'本机检索'
 let mode=mgr()&&!localStudy?`<div class="switcher"><button class="${ops?'sel':''}" data-act="go" data-v="home">管理</button><button class="${!ops?'sel':''}" data-act="go" data-v="journey">学习</button></div>`:''
 app.innerHTML=`<div class="desk"> <aside class="rail">${brand}${mode}
 <nav aria-label="${ops?'培训管理':'新人学习'}">${rail(tabs,key)}</nav>
 <div class="railFoot">${ops?rail({settings:'设置'},key):''}<small><i></i>${e(cloud)}</small></div></aside>
 <main class="surface"><header class="bar">
 <div class="org"><span class="orgGlyph">${e(u.org_name.slice(0,1))}</span><strong>${e(u.org_name)}</strong>${u.demo?pill('示例','gold'):localStudy?pill('仅本机','gray'):''}</div>
 <div class="phoneMode">${mode}</div>
 <button class="account" data-act="profile"><span class="avatar">${e(u.name.slice(0,1))}</span><span>${e(u.name)}</span>${ic('down')}</button></header>
 <div id="view" class="stack" data-page="${page}">${html}</div></main></div>`
}
actions.profile=()=>popup(u.name,`<section class="stack"><small>${e(u.org_name)}　·　${e(mgr()?'负责人':u.job)}</small>${mgr()&&!localStudy?go('企业设置','settings'):''}${btn('退出登录','logout','','warn','exit')}</section>`)
