run(async()=>{
 const ticket=localStudy?new URLSearchParams(location.hash.slice(1)).get('study'):null
 if(ticket)history.replaceState(null,'','/?study=hotel')
 if(localStudy){
   if(ticket)try{await req('study/unlock',{ticket})}catch(err){toast('链接已使用或过期')}
   try{await enter('book')}catch(err){if(!u)welcome();else throw err}
   return
 }
 packs=await req('packs')
 try{await enter()}catch(err){if(!u)welcome();else throw err}
})
function notifyAuth(){try{localStorage.setItem('studioAuthChange',String(Date.now()))}catch(e){}}
window.addEventListener('storage',ev=>{if(ev.key==='studioAuthChange')location.reload()})
window.addEventListener('pageshow',ev=>{if(ev.persisted)location.reload()})
