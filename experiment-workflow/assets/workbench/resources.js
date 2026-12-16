// Resource pages use stable internal keys, including after a display rename.
function sharedStock(){
 return db.catalog.stock.filter(s=>s.active).map(s=>({...s,p:db.projects.find(p=>p.id===s.owner),
  booking:s.projects?.includes(scope)?scope:s.owner}))
}
function resourceRail(){
 const {libraries,prefs}=db.catalog
 return '<hr><h5>资源库</h5>'+Object.values(libraries).map((l,i)=>({...l,order:i+1,...prefs[l.id]}))
 .filter(l=>!l.hidden).sort((a,b)=>a.order-b.order).map(l=>{
  const n=l.kind?l.kind+'库':'库/'+l.id
  const glyph=({'🧪':'vial','🧬':'dna','🔬':'y','🐾':'paw','📁':'folder'})[l.icon]
  const symbol=glyph?I(glyph):`<i aria-hidden="true">${esc(l.icon||'◇')}</i>`
  return `<button title="${esc(l.name)}" data-act="res:open:${esc(l.id)}" class="${page===n&&!doc?'active':''}">${symbol}<span>${esc(l.name)}</span></button>`
 }).join('')+'<button title="管理资源库" data-act="res:manage">'+I('layers')+'<span>管理资源库</span></button>'
}
function currentLibrary(){
 return Object.values(db.catalog.libraries).find(l=>page===(l.kind?l.kind+'库':'库/'+l.id))
}
function resTable(headings,body){
 return '<div class="tablewrap"><table><tr>'+headings.map(t=>'<th>'+esc(t)+'</th>').join('')+'</tr>'+
 body.map(cols=>'<tr>'+cols.map(t=>'<td>'+t+'</td>').join('')+'</tr>').join('')+'</table></div>'
}
function resName(key){
 return db.projects.find(p=>p.id===key)?.name||key
}
function resChoices(key){
 const c=db.catalog,l=c.libraries[key]
 if(key==='animals')return Object.keys(c.animals).map(id=>[id,id])
 if(l.kind)return c.stock.filter(s=>s.kind===l.kind).map(s=>[s.uid,[s.id,s.name,resName(s.owner)].join(' · ')])
 return Object.values(c.records[key]||{}).map(r=>[r.id,r.name+' · '+r.id])
}
function resourcePage(){
 const l=currentLibrary(),c=db.catalog
 if(!l)return empty('请选择资源库')
 const config=B('配置','res:config:'+l.id,'sliders')
 if(l.kind==='动物')return head(l.name,config)+animalPage()
 const action=l.kind?B('登记入库','stock','plus','primary')+(l.kind!=='样本'&&db.mode==='desktop'?B('高级管理','tool:'+l.kind,'sliders'):''):B('登记资源','res:record','plus','primary')
 const match=x=>x.join(' ').toLowerCase().includes(l.filter.toLowerCase())
 let html=head(l.name,'<div class="row">'+config+action+'</div>')+'<div class="card">'+(l.filter?tag('筛选 · '+l.filter):'')
 if(l.kind){
  const data=stocks.filter(s=>s.kind===l.kind&&match([s.id,s.name,s.location,s.kind,s.unit]))
  html+=tag('在库 '+data.length+' · 未知量 '+data.filter(s=>s.qty==null).length)+resTable(['名称','编号','项目','位置','余量','操作'],data.map(s=>[
   esc(s.name),esc(s.id),esc(s.p.name),esc(s.location),esc((s.qty??'未知')+' '+s.unit),
   B('库存操作','stock:'+stocks.indexOf(s))+(s.kind==='样本'?B('改名','res:rename:'+s.uid):'')+B('流水','res:history:'+s.uid)]))
  html+='<details><summary>已移出与历史流水</summary>'+c.stock.filter(s=>s.kind===l.kind&&!s.active).map(s=>'<div class="item">'+esc([s.id,s.name,resName(s.owner),s.status].join(' · '))+B('流水','res:history:'+s.uid)+(s.qty===0&&!['discarded','invalid','disposed','removed'].includes(s.status)?B('盘点更正','res:correct:'+s.uid):'')+'</div>').join('')+'</details>'
 }else{
  const data=Object.values(c.records[l.id]||{}).map(r=>[r.id,r.name,resName(r.project),r.experiment,...Object.entries(l.fields).map(([k,t])=>{
   const v=r.values[k]
   return t.startsWith('ref:')?resChoices(t.slice(4)).find(x=>x[0]===v)?.[1]||v:typeof v==='boolean'?(v?'是':'否'):v
  })]).filter(match)
  html+=resTable(['编号','名称','项目','实验',...Object.keys(l.fields)],data.map(row=>row.map(esc)))
 }
 return html+'</div>'
}
function resSend(action,data){
 return update('resource',{...data,action})
}
function resourceAction(action,id){
 const c=db.catalog,l=c.libraries[id],s=c.stock.find(s=>s.uid===id)
 if(action==='open')return go(l.kind?l.kind+'库':'库/'+id)
 if(action==='manage')return pop('管理资源库',B('新建库','res:config','plus')+Object.values(c.libraries).map(x=>'<div class="item">'+esc(x.icon+' '+x.name)+(c.prefs[x.id]?.hidden?tag('隐藏'):'')+B('配置','res:config:'+x.id)+'</div>').join(''))
 if(action==='config'){
  const pref=c.prefs[id]||{},keys=Object.keys(c.libraries)
  const fields=Object.entries(l?.fields||{}).map(([k,v])=>k+'='+v).join('，')
  return form('资源库配置',input('name','名称',l?.name,'text','required')+input('icon','图标',l?.icon)+input('order','显示顺序',pref.order??(l?keys.indexOf(id)+1:keys.length+1),'number','required')+
   select('hidden','侧栏',['显示','隐藏'],pref.hidden?'隐藏':'显示')+input('filter','保存筛选关键词',l?.filter)+
   (l?.kind?'':input('fields','字段（例如 备注=text，日期=date，数量=number，确认=boolean，关联=ref:samples）',fields)+'<small>关联库编号 · '+keys.map(k=>esc(c.libraries[k].name+'='+k)).join('，')+'</small>'),d=>{
    const fields=Object.fromEntries((d.fields||'').split(/[,，]/).filter(Boolean).map(x=>x.split('=').map(v=>v.trim())))
    return resSend('library',{...d,id,fields,hidden:d.hidden==='隐藏'})
   })
 }
 if(action==='record'){
  const lib=currentLibrary(),fields=Object.entries(lib.fields)
  return form('登记资源',fieldProject()+resId()+input('name','名称','','text','required')+input('experiment','实验编号')+fields.map(([k,t],i)=>{
   const n='v'+i
   return t.startsWith('ref:')?select(n,k,[['','未关联'],...resChoices(t.slice(4))]):t==='boolean'?select(n,k,['','是','否']):input(n,k,'',t,t==='number'?'step="any"':'')
  }).join(''),d=>resSend('record',{...d,library:lib.id,values:Object.fromEntries(fields.map(([k],i)=>[k,d['v'+i]]))}))
 }
 if(action==='rename')return form('样本名称',input('name','人工名称，清空后按材料信息显示',s.manual),d=>resSend('rename',{...d,project:s.owner,id:s.id}))
 if(action==='history')return pop(s.name+' · '+s.id,'<pre>'+esc(JSON.stringify(s.history,null,2))+'</pre>',true)
 if(action==='correct')return form('盘点更正 · '+s.id,input('quantity','数量','','number','required min="0" step="any"')+input('note','依据','','text','required'),d=>update('stock',{project:s.projects?.includes(scope)?scope:s.owner,line:{...d,op:'盘点',kind:s.kind,id:s.id,quantity:Number(d.quantity)}}))
 return animalCommand(action,id)
}

function resId(){
 return input('id','编号（字母、数字、下划线或短横线）','','text','required')
}
function animalLinks(r={}){
 return fieldProject(r.project)+input('experiment','关联实验编号',r.experiment)+input('sample','关联样本编号',r.sample)
}
function animalEvents(){
 return (db.catalog?.events||[]).filter(e=>!e.preview&&projects.some(p=>p.id===e.project)).map(e=>({
  ...e,animal:true,kind:'动物',period:'全天',conflict:!!e.conflict,status_label:e.conflict||(e.done?'已发生':''),
  p:projects.find(p=>p.id===e.project)
 }))
}
function animalAction(e){
 if(e.animal)e=db.catalog.events.find(x=>x.id===e.id)
 const linked=rows.findIndex(r=>r.p.id===e.project&&r.eid===e.experiment)
 const samples=db.catalog.stock.filter(s=>s.kind==='样本'&&s.id===e.sample)
 const link=[e.id,e.trigger,e.members.join('、'),resName(e.project),e.experiment,e.sample].filter(Boolean).join(' · ')
 const deps=Object.entries(e.after).map(([p,d])=>p+' 间隔 '+d+' 天').join('，')
 return pop(e.title,'<p>'+esc(link)+'</p><p>'+esc(e.date+' '+deps)+'</p><p class="warn">'+esc(e.conflict)+'</p>'+
 (linked<0?'':B('打开实验','read:'+linked))+samples.map(s=>B(resName(s.owner)+' · 样本流水','res:history:'+s.uid)).join('')+
 (e.done?tag('已发生'):(e.preview?B('确认写入','res:confirm:'+e.id)+B('取消预览','res:cancel:'+e.id):B('标为已发生','res:done:'+e.id))+
 B(e.locked?'解锁日期':'锁定日期','res:lock:'+e.id)+(e.locked?'':B('改期','res:move:'+e.id))))
}
function animalPage(){
 const c=db.catalog,animals=Object.values(c.animals),lots=Object.values(c.litters)
 const links=r=>[resName(r.project),r.experiment,r.sample].filter(Boolean).join(' · ')
 const filter=currentLibrary().filter.toLowerCase()
 return '<div class="card">'+B('登记窝次','res:litter','plus')+tag('共 '+lots.reduce((n,l)=>n+l.total,0)+' 只')+
 resTable(['窝次','总数','已编号','未编号','来源','操作'],lots.map(l=>[esc(l.id),l.total,l.numbered,l.remaining,esc(links(l)),B('分批编号','res:batch:'+l.id)]))+
 '<h2>个体档案</h2>'+resTable(['个体','窝次','品系','性别','出生日期','基因型','状态','笼位','亲本','后代','关联','变动'],
 animals.filter(r=>JSON.stringify(r).toLowerCase().includes(filter)).map(r=>[B(r.id,'res:profile:'+r.id),...[r.litter,r.strain,r.sex,r.birth,r.genotype,r.status,r.cage,r.parents.join('、'),r.children.join('、'),links(r)].map(v=>esc(v||'未知')),B('历史','res:trace:'+r.id)]))+
 '<h2>事件与日程</h2>'+B('登记事件','res:event','plus')+B('预设规则','res:preset')+B('自定义规则','res:rule')+
 Object.values(c.rules).map(r=>B(r.trigger+' → '+r.title+' +'+r.days+' 天 · '+(r.mode==='preview'?'预览':'自动'),'res:rule:'+r.id)).join('')+
 resTable(['日期','事件','类型','个体','关联','状态'],[...c.events].sort((a,b)=>a.date.localeCompare(b.date)).map(e=>[
 esc(e.date),B(e.title,'res:detail:'+e.id),esc(e.trigger),esc(e.members.join('、')),esc(links(e)),esc(e.conflict||(e.preview?'待确认':e.done?'已发生':e.locked?'锁定':'计划'))]))+'</div>'
}
function animalCommand(action,id){
 const c=db.catalog,r=c.animals[id],e=c.events.find(x=>x.id===id),rule=c.rules[id]
 const send=d=>resSend(action,{id,...d})
 if(action==='litter')return form('登记窝次',resId()+input('total','登记总数','','number','required min="1"')+animalLinks(),send)
 if(action==='batch')return form('分批编号 · '+id,input('numbers','个体编号，用逗号分隔')+animalLinks(c.litters[id]),send)
 if(action==='profile')return form('个体档案 · '+id,[['strain','品系'],['sex','性别'],['birth','出生日期'],['genotype','基因型'],['status','状态'],['cage','当前笼位']].map(([k,t])=>input(k,t,r[k],k==='birth'?'date':'text')).join('')+input('parents','已登记亲本编号，用逗号分隔',r.parents.join(','))+animalLinks(r),send)
 if(action==='trace')return pop('历史 · '+id,resTable(['时间','项目','原笼位','新笼位','实验','样本'],r.history.map(h=>[h.at,resName(h.project),h.previous,h.cage,h.experiment,h.sample].map(esc)))+c.events.filter(x=>x.members.includes(id)).map(x=>B(x.date+' '+x.title,'res:detail:'+x.id)).join(''),true)
 if(action==='event')return form('登记事件',resId()+input('trigger','事件类型','登记')+input('title','事件名称')+input('date','日期',today(),'date','required')+select('done','状态',['计划','已发生'])+input('members','个体编号，用逗号分隔')+input('after','前置事件编号，用逗号分隔')+animalLinks(),d=>send({...d,done:d.done==='已发生'}))
 if(action==='rule'||action==='preset'){
  const preset=action==='preset'
  return form('日程规则',(rule?'':resId())+input('trigger','触发事件类型',preset?'登记':rule?.trigger)+input('title','事项名称',preset?'登记信息复核':rule?.title)+input('days','间隔天数',rule?.days??0,'number','required min="0"')+select('mode','写入方式',[['auto','自动写入'],['preview','预览确认']],rule?.mode),d=>resSend('rule',{id,...d}))
 }
 if(action==='detail')return animalAction(e)
 if(action==='move')return form('调整日期',input('date','日期',e.date,'date','required'),send)
 if(action==='lock')return send({locked:!e.locked})
 if(['confirm','cancel','done'].includes(action))return send({})
}
