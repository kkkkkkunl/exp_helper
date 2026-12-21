/* A reply belongs to its original project even after the panel is replaced. */
const assistantDrafts=new Map()
function splitMaterial(content){
 const method=[],layout=[]
 let table=false
 for(const line of content.split(/\r?\n/)){
  if(/^\s*#*\s*(实验方法|方法|操作步骤|流程|protocol|methods?)/i.test(line))table=false
  if(/^\s*#*\s*(记录表|实验记录表|数据表|记录模板|results? table)/i.test(line))table=true
  const group=table||/^\s*\||\S\s+\|\s+\S|.*,.*,/.test(line)?layout:method
  group.push(line)
 }
 return {method:method.join('\n').trim(),layout:layout.join('\n').trim()}
}
function templateMaterial(projectId,f){
 const parts=splitMaterial(f.content)
 const source='来源：'+f.name+' · SHA-256 '+f.digest
 const fields=Object.entries(parts).map(([key,text])=>
  '<label><input type="checkbox" name="keep'+key+'" '+(text?'checked':'')+'>保留'+(key==='method'?'方法':'记录表')+'</label><textarea rows="6" name="'+key+'">'+esc(text)+'</textarea>').join('')
 form('创建模板 · 同时保留时默认关联',input('name','模板名称',f.name)+'<small>'+esc(source)+'</small>'+fields,async d=>{
  if(!projectId||!window.openTemplateDraft)throw Error('请在已连接项目中打开模板中心')
  const draft={name:d.name,source}
  for(const k of ['method','layout'])if(d['keep'+k]){
   if(!d[k].trim())throw Error('请填写保留的模板内容')
   draft[k]=d[k].trim()
  }
  if(!draft.method&&!draft.layout)throw Error('至少保留一份草稿')
  close()
  await window.openTemplateDraft(projectId,draft)
 },'预览草稿',true)
}
function materialCard(f,i,project,button){
 const choices=[['','暂存 · 未指定实验'],...(project?.rows||[]).map(r=>[r.eid,r.eid+' · '+r.title])]
 const act=(title,key)=>button(title,key+':'+i)
 return '<details open><summary>'+esc(f.name+' · '+f.status)+'</summary><small>'+esc(f.reason||'SHA-256 '+f.digest)+'</small>'+
  (f.content?'<details><summary>仅阅读'+(f.truncated?' · 前十万字':'')+'</summary><pre style="white-space:pre-wrap">'+esc(f.content)+'</pre></details>':'')+
  (f.preview?act('仅预览','filePreview'):'')+
  (f.saved||f.pending?'<p>'+esc((f.saved?'已登记':'待恢复')+' · '+f.target+' · '+f.mode)+'</p>':
   '<div class="row">'+select('target'+i,'目标实验',choices,f.target)+select('transfer'+i,'保存方式',['移动','复制','引用'],f.mode)+act('应用目标与方式','fileTarget')+'</div>'+
   (f.upload?'<small>无法核验原路径。请选择复制并应用，保留源件。</small>':''))+
  '<p class="warn">'+esc(f.error)+'</p><div class="row">'+
  (f.content?act('整理记录','fileDraft')+act('创建模板','templateFile'):'')+
  (f.saved?'':act(f.pending?'恢复保存':'保存附件','fileSave'))+act('选择打开程序','choose')+act('打开所在文件夹','folder')+
  (f.pending?'':act('移除','detach'))+'</div></details>'
}
function recordMaterialDraft(context,response){
 if(!response.content)throw Error('无法提取内容')
 const target=response.target
 const citation='来源：'+response.name+' · SHA-256 '+response.digest
 form('整理记录 · '+context.project+' · '+target,'<small>'+esc(citation)+'</small><textarea rows="12" name="body">'+esc(response.content)+'</textarea>',async d=>{
  if(!d.body.trim())throw Error('请核对草稿内容')
  await openDoc('read',{project:context.project,eid:target})
  if(doc?.project!==context.project||doc.experiment!==target||doc.readonly||writing)throw Error('目标记录不可编辑')
  changed(doc.text+'\n\n'+d.body+'\n\n'+citation+'\n')
  renderDoc()
 },'加入编辑草稿',true)
}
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
  <div class="row"><textarea id="prompt" rows="2" class="grow" placeholder="输入消息，${db.macOS?'⌘':'Ctrl'} + Enter 发送">${esc(draft)}</textarea>${button('发送','send','primary')}</div>`
  const settings=$('#chatSettings')
  if(panel==='settings'){
   settings.innerHTML=`<div class="row">${select('model','当前模型',[['','关闭模型'],...s.models],s.model)}${button('切换模型','model')}${button('新增模型','profile')}${button('测试连接','test')}</div>
   <div class="row">${select('session','历史会话',s.sessions,s.session)}${button('切换','select')}${input('title','会话名称',s.title)}${button('新建','create')}${s.session?button('重命名','rename')+button('删除','remove'):''}</div>
   <div class="row">${select('mode','执行方式',['确认','自主'],s.mode)}${button('应用方式','mode')}${project?button('日历自动管理 · '+(s.automatic?'开':'关'),'automation'):''}${project?button('建议偏好','preferences'):''}${button('选择本机附件','attach')}也可拖入文件</div>
   ${(s.materials||[]).map((f,i)=>materialCard(f,i,project,button)).join('')}
   <div>允许远端使用　${s.permissions.map(([,v,on],i)=>button(esc(v)+(on?' · 允许':' · 仅本地'),'policy:'+i,on?'primary':'')).join(' ')}</div>`
  }
  if(panel==='profile')settings.innerHTML=input('url','服务根地址','http://127.0.0.1:11434/v1')+input('name','模型名称')+input('token','密钥（可留空）','','password','autocomplete="off"')+select('location','运行位置',['本地','远端'])+button('保存并启用','configure','primary')
  if(panel==='remove')settings.innerHTML='删除当前会话和附件引用'+button('确认删除','delete')
  $('#chatLog').scrollTop=$('#chatLog').scrollHeight

 }
 async function run(action,index,upload){
  if(busy||!root.isConnected)return
  const draft=$('#prompt')?.value??assistantDrafts.get(pane.dataset.key)??''
  if(['profile','remove','settings'].includes(action))return draw(action==='settings'&&$('#chatSettings').childElementCount?'':action,draft)
  let a={}
  if(action==='automation')a.value=!state.automatic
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
   const {eid,plan}=packet.view.candidates[index]
   a={proposal:packet.proposal,decision:'修改后再预览',changes:{eid,plan,candidates:null}}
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
  else if(action==='attach'&&upload)a=upload
  else if(['fileTarget','fileSave','fileDraft','filePreview','choose','folder','templateFile'].includes(action)){
   const f=state.materials[index]
   if(action==='templateFile')return templateMaterial(context.project,f)
   if(f.upload&&!f.saved&&['choose','folder'].includes(action))throw Error('无法定位源件，请先复制到实验或使用本机选择')
   a={id:f.id,target:field('target'+index)?.value??f.target,mode:field('transfer'+index)?.value??f.mode}
   if(['choose','folder'].includes(action)){a.operation=action;action='fileOpen'}
   if(action==='fileSave'){
    if(!a.target||a.target!==f.target||a.mode!==f.mode)throw Error('请先应用目标实验和保存方式')
    if(!confirm([project.name,context.project,a.target,a.mode,f.name].join(' · ')+'。确认保存附件？'))return
   }
  }
  else if(action==='detach')a.index=Number(index)
  else if(action==='create'||action==='rename')a.title=field('title').value
  busy=true
  if($('#prompt'))$('#prompt').disabled=true
  if(panel())panel().inert=true
  try{
   const response=await api('chat',{...context,session:state.session,action,...a})
   if(!root.isConnected)return
   if(action==='filePreview'){
    const url=URL.createObjectURL(new Blob([Uint8Array.from(atob(response.data),c=>c.charCodeAt(0))],{type:response.mime}))
    pop('本机预览',response.mime==='application/pdf'?'<iframe width="100%" height="500" src="'+url+'"></iframe>':'<img style="max-width:100%" src="'+url+'" alt="浏览器不支持时请选择打开程序">')
    modal.addEventListener('close',()=>URL.revokeObjectURL(url),{once:true})
    return
   }
   if(action==='fileDraft')return recordMaterialDraft(context,response)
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
   if(response.updated){db=await api('list');render()}
   state=response
   draw(['show','send','select','create','delete'].includes(action)?'':'settings',['send','select','create','delete'].includes(action)?'':draft)
  }catch(e){if(root.isConnected)fail(e)}
  finally{busy=false;if(root.isConnected&&$('#prompt')){$('#prompt').disabled=false;panel().inert=false}}
 }
 root.onclick=e=>{const key=e.target.closest('[data-chat]')?.dataset.chat;if(key)run(...key.split(':')).catch(fail)}
 root.onkeydown=e=>{if(e.target.id==='prompt'&&e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();run('send').catch(fail)}}
 pane.ondragover=e=>e.preventDefault()
 pane.ondrop=async e=>{
  e.preventDefault()
  for(const file of [...e.dataTransfer.files]){
   try{
    if(busy)throw Error('请等待当前操作完成后重试')
    if(file.size>10000000)throw Error('文件过大，请用本机选择')
    const bytes=new Uint8Array(await file.arrayBuffer())
    let raw=''
    for(let i=0;i<bytes.length;i+=32768)raw+=String.fromCharCode(...bytes.subarray(i,i+32768))
    await run('attach',null,{name:file.name,data:btoa(raw)})
   }catch(error){fail(error)}
  }
 }
 await run('show')
}
