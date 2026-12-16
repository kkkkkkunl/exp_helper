let releaseRows=[],autoUpdates=true,updateEpoch=0
const releaseCall=(action,args={})=>api('updates',{action,...args})
function updateSettings(){
 return `<div class="card"><h2>版本更新</h2><div class="row wrap"><label><input id="autoUpdates" type="checkbox" ${autoUpdates?'checked':''} onchange="setAutoUpdates(this)"> 启动时检查更新</label>${db.macOS?B('检查 Skill 更新','upgrade:check')+'<small>软件更新请使用对应芯片的 Mac 应用包。</small>':B('检查更新','upgrade:check')+B('检查本地更新包','upgrade:local')+B('打开上一个程序目录','upgrade:previous')}</div></div>`
}
async function setAutoUpdates(el){
 try{await releaseCall('auto',{value:el.checked});autoUpdates=el.checked;if(!autoUpdates)updateEpoch++}
 catch(e){el.checked=autoUpdates;fail(e)}
}
async function startUpdates(){
 try{
  autoUpdates=await releaseCall('prefs')
  if($('#autoUpdates'))$('#autoUpdates').checked=autoUpdates
  if(autoUpdates)await checkUpdates(false)
 }catch{}
}
async function checkUpdates(manual){
 const epoch=++updateEpoch
 let items
 try{items=await releaseCall('check',{manual})}
 catch(e){if(manual)fail(e);return}
 if(!items.length){if(manual)toast(db.macOS?'未发现可用的 Skill 更新':'已是最新版本');return}
 function show(){
  if(epoch!==updateEpoch)return
  if(modal.open||document.hidden||(!manual&&doc)||writing||document.activeElement.matches('input,select,textarea,[contenteditable=true]'))return setTimeout(show,750)
  releaseRows=items
  drawUpdates()
 }
 show()
}
function drawUpdates(){
 const column=software=>releaseRows.map((r,i)=>{
  if(!!(r.key==='desktop')!==software||r.hidden)return ''
  const child=r.key.startsWith('skill-')&&r.token&&!r.done
  return `<section class="card" style="overflow-wrap:anywhere"><b>${child?`<input type="checkbox" class="childUpdate" data-i="${i}" ${r.selected?'checked':''}>`:''}${esc(r.label)} · ${esc(r.members?.join(' / ')||r.key)}</b>
  <p>${esc(r.current||'未知')} → ${esc(r.version||'待核验')}</p><small>${esc(r.location)}</small>
  <p>${esc(r.summary||'')} · ${esc(r.status||r.error||'兼容')}</p>
  ${r.token&&!r.done?B(r.status?'重试':'同意更新','upgrade:apply:'+i,'','primary')+B('稍后提醒','upgrade:later:'+i)+B('跳过此版本','upgrade:skip:'+i):''}</section>`
 }).join('')
 pop('版本更新',`<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px"><div><h3>软件</h3>${db.macOS?'请使用对应芯片的 Mac 应用包更新。':column(true)||'暂无软件更新'}</div><div><h3>Skill</h3>${B('全选子 Skill','upgrade:all')+B('清空选择','upgrade:none')}<p id="selection"></p><button type="button" class="primary" data-act="upgrade:batch" disabled>更新所选子 Skill</button>${column(false)||'暂无 Skill 更新'}</div></div>`,true)
 for(const el of modal.querySelectorAll('.childUpdate'))el.onchange=()=>{releaseRows[el.dataset.i].selected=el.checked;selectedUpdates()}
 selectedUpdates()
}
function selectedUpdates(){
 const list=releaseRows.filter(r=>r.selected&&!r.hidden&&!r.done&&r.token&&r.key.startsWith('skill-'))
 $('#selection').textContent='已选 '+list.length+' 项 '+list.map(r=>r.label+' / '+r.members[0]+' → '+r.version).join('、')
 modal.querySelector('[data-act="upgrade:batch"]').disabled=!list.length
 return list
}
async function updateAction(action,index,button){
 if(action==='check')return checkUpdates(true)
 if(action==='local'||action==='previous'){
  const result=await releaseCall(action)
  if(result?.key){releaseRows=[result];drawUpdates()}
  else if(result?.path)toast(result.path)
  return
 }
 const row=releaseRows[index]
 if(action==='later'||action==='skip'){
  if(action==='skip'&&!row.local)await releaseCall('skip',{token:row.token})
  row.hidden=true
  return releaseRows.every(r=>r.hidden)?close():drawUpdates()
 }
 if(action==='all'||action==='none'){
  for(const el of modal.querySelectorAll('.childUpdate'))releaseRows[el.dataset.i].selected=el.checked=action==='all'
  return selectedUpdates()
 }
 const chosen=action==='batch'?selectedUpdates():[row]
 if(!chosen.length)return
 for(const el of modal.querySelectorAll('button,input'))el.disabled=true
 try{
  const results=await releaseCall('install',{tokens:chosen.map(r=>r.token)})
  chosen.forEach((r,i)=>Object.assign(r,results[i],{selected:false}))
 }finally{if(button.isConnected&&modal.open)drawUpdates()}
}
