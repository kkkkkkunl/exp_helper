/* A reply belongs to its original project even after the panel is replaced. */
const assistantDrafts=new Map()
const assistantKey=()=>JSON.stringify([doc?.project||scope,doc?.experiment||''])
function closeAssistant(){
 const pane=$('#assistant')
 if(!pane)return
 if($('#prompt'))assistantDrafts.set(pane.dataset.key,$('#prompt').value)
 pane.remove()
 document.body.classList.remove('paired')
 if(pane.previousFocus?.isConnected)pane.previousFocus.focus({preventScroll:true})
}
function syncAssistant(){
 const pane=$('#assistant')
 if(pane&&pane.dataset.key!==assistantKey()){closeAssistant();openAssistant()}
}
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&!modal.open)closeAssistant()
})
async function openAssistant(){
 if(offline||modal.open)return
 if($('#assistant'))return closeAssistant()
 const context={project:doc?.project||scope,eid:doc?.experiment||''}
 const project=db.projects.find(x=>x.id===context.project)
 const label=project?[project.name,context.eid||'项目'].join(' · '):'全局'
 const pane=document.createElement('section')
 pane.id='assistant';pane.dataset.key=assistantKey()
 pane.previousFocus=document.activeElement
 pane.innerHTML='<div id="grip" role="separator" aria-label="调整助手大小"></div><div class="line"><h2>AI 助手</h2><button aria-label="关闭助手">关闭</button></div>'
 pane.querySelector('button').onclick=closeAssistant
 const root=document.createElement('div')
 pane.append(root);document.body.append(pane);document.body.classList.add('paired')
 const grip=$('#grip')
 grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId)
 grip.onpointermove=e=>{
  if(!grip.hasPointerCapture(e.pointerId))return
  const wide=innerWidth>1000
  document.body.style.setProperty(wide?'--chatWidth':'--chatHeight',(wide?innerWidth-e.clientX:innerHeight-e.clientY)+'px')
 }
 let state={}, busy=false, packet, receipt, preferences, requestId
 const panel=()=>$('#planPanel')
 function display(html){
  panel().innerHTML=html
  $('#chatLog').hidden=true
  panel().scrollIntoView({block:'nearest'})
 }
 root.oninput=e=>{
  if(e.target.id==='prompt'){requestId=null;return}
  if(!panel()?.contains(e.target)||['merge','inventory'].includes(e.target.name))return
  for(const el of panel().querySelectorAll('[data-chat^="decide:"]')){
   el.disabled=!['修改后再预览','取消'].includes(el.textContent)
  }
 }
 const button=(label,action,style='')=>`<button type="button" class="${style}" data-chat="${action}">${label}</button>`
 const field=name=>root.querySelector('[name="'+name+'"]')
 function draw(panel='',draft=''){
  const s=state
  const history=s.history.map(m=>`<div class="bubble ${m.role==='user'?'mine':''}"><small>${m.role==='user'?'我':'助手'}</small><div>${esc(m.content)}</div></div>`).join('')
  root.innerHTML=`<div class="line wrap"><span>${tag(label)}　${esc(s.title)}</span>${button('会话与设置','settings','ghost')}</div>
  <div id="chatSettings" class="form"></div>
  <div id="chatLog" role="log">${history||empty(s.model?'输入消息，继续当前会话':'模型未启用，可在「会话与设置」中选择或添加模型')}</div>
  <div id="planPanel"></div>
  <p role="status" class="message">${esc(s.notice||(!s.model?'模型未启用':''))}</p>
  <div class="row"><textarea id="prompt" rows="2" class="grow" placeholder="输入消息，Ctrl + Enter 发送">${esc(draft)}</textarea>${button('发送','send','primary')}</div>`
  const settings=$('#chatSettings')
  if(panel==='settings'){
   settings.innerHTML=`<div class="row">${select('model','当前模型',[['','关闭模型'],...s.models],s.model)}${button('切换模型','model')}${button('新增模型','profile')}${button('测试连接','test')}</div>
   <div class="row">${select('session','历史会话',s.sessions,s.session)}${button('切换','select')}${input('title','会话名称',s.title)}${button('新建','create')}${s.session?button('重命名','rename')+button('删除','remove'):''}</div>
   <div class="row">${select('mode','执行方式',['确认','自主'],s.mode)}${button('应用方式','mode')}${project?button('建议偏好','preferences'):''}${input('path','文本附件完整路径')}${button('添加附件','attach')}</div>
   ${s.files.map((f,i)=>'<div>'+esc(f)+button('移除','detach:'+i)+'</div>').join('')}
   <div>允许远端使用　${s.permissions.map(([,v,on],i)=>button(esc(v)+(on?' · 允许':' · 仅本地'),'policy:'+i,on?'primary':'')).join(' ')}</div>`
  }
  if(panel==='profile')settings.innerHTML=input('url','服务根地址','http://127.0.0.1:11434/v1')+input('name','模型名称')+input('token','密钥（可留空）','','password','autocomplete="off"')+select('location','运行位置',['本地','远端'])+button('保存并启用','configure','primary')
  if(panel==='remove')settings.innerHTML='删除当前会话和附件引用'+button('确认删除','delete')
  $('#chatLog').scrollTop=$('#chatLog').scrollHeight

 }
 async function run(action,index){
  if(busy||!root.isConnected)return
  const draft=$('#prompt')?.value??assistantDrafts.get(pane.dataset.key)??''
  if(['profile','remove','settings'].includes(action))return draw(action==='settings'&&$('#chatSettings').childElementCount?'':action,draft)
  let a={}
  if(action==='send'){
   if(!draft.trim())return
   requestId??=crypto.randomUUID()
   a.text=draft
   a.request_id=requestId
  }else if(action==='decide'){
   a.proposal=packet.proposal
   a.decision=index
   if(index==='修改后再预览')a.changes=planChanges(packet,field)
   if(index!=='只排期')a.inventory=!!field('inventory')?.checked
   a.merge=!!field('merge')?.checked
  }else if(action==='identify'){
   a={proposal:packet.proposal,decision:'修改后再预览',changes:packet.view.candidates[index]}
   action='decide'
  }else if(action==='recover'){
   a.id=index===undefined?receipt.action_id:packet.view.pending[index]
  }else if(action==='replace'){
   a.request={kind:'change',eid:receipt.eid,plan:packet?.request?.plan,replaces:receipt.action_id}
   action='preview'
  }else if(action==='preferences'){
   if(index!==undefined)a.revoke=Object.keys(preferences)[index]
  }else if(action==='showEvent'){
   const event=Object.values(db.projects.find(p=>p.id===context.project).events).find(x=>x.id===receipt.result.id)
   if(!event)throw Error('日程已变化，请刷新')
   return display('<b>'+esc(event.title)+'</b><p>'+esc(timing(event))+'</p>'+pretty(event))
  }else if(action==='configure')a={url:field('url').value,model:field('name').value,token:field('token').value,local:field('location').value==='本地'}
  else if(action==='model'||action==='select')a.key=field(action==='model'?'model':'session').value
  else if(action==='mode')a.value=field('mode').value
  else if(action==='policy'){const [key,,on]=state.permissions[index];a={key,allow:!on}}
  else if(action==='attach')a.path=field('path').value
  else if(action==='detach')a.index=Number(index)
  else if(action==='create'||action==='rename')a.title=field('title').value
  busy=true
  if($('#prompt'))$('#prompt').disabled=true
  if(panel())panel().inert=true
  try{
   const response=await api('chat',{...context,session:state.session,action,...a})
   if(!root.isConnected)return
   if(response.proposal){
    packet=response
    display(planMarkup(packet,button,project))
    return
   }
   if(response.preferences){
    preferences=response.preferences
    display('<b>建议偏好</b>'+Object.values(preferences).map((v,i)=>'<p>'+esc(v.owner+' · '+v.work+' · '+basis(v.basis))+button('撤销','preferences:'+i)+'</p>').join(''))
    return
   }
   if(response.receipt){
    receipt=response.receipt
    if(['merge_required','no_facts'].includes(receipt.status)){
     fail(receipt.status==='merge_required'?'请先核对外部合并内容':'没有可单独保存的事实')
     return
    }
    display(receiptMarkup(receipt,button))
    if(receipt.status!=='cancelled'){
     requestId=null
     $('#prompt').value=''
     db=await api('list')
     if(root.isConnected&&!doc)render()
    }
    return
   }
   requestId=null
   state=response
   draw(['show','send','select','create','delete'].includes(action)?'':'settings',['send','select','create','delete'].includes(action)?'':draft)
  }catch(e){if(root.isConnected)fail(e)}
  finally{busy=false;if(root.isConnected&&$('#prompt')){$('#prompt').disabled=false;panel().inert=false}}
 }
 root.onclick=e=>{const key=e.target.closest('[data-chat]')?.dataset.chat;if(key)run(...key.split(':')).catch(fail)}
 root.onkeydown=e=>{if(e.target.id==='prompt'&&e.key==='Enter'&&e.ctrlKey){e.preventDefault();run('send').catch(fail)}}
 await run('show')
}
