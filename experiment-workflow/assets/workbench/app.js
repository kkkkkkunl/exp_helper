'use strict';
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s))
const esc=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const icons={
 bin:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
 lab:'M8 3h8M10 3v7L3 20q0 1 2 1h14q2 0 2-1l-7-10V3M7 15q3-2 5 0t5 0',
 home:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 cal:'M4 5h16q1 0 1 1v14H3V6q0-1 1-1M7 3v4m10-4v4M3 10h18M7 14h2m3 0h2m-7 3h2',
 doc:'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6m-6 4h6',
 vial:'M6 3h12M8 3v15a4 4 0 0 0 8 0V3M8 10h8m-8 4h3',
 dna:'M5 2c0 11 14 9 14 20M19 2c0 11-14 9-14 20M6 5h12M6 19h12M8 8h8m-8 8h8',
 y:'M3 4l7 8v9m11-17-7 8v9M6 2l6 7 6-7',
 folder:'M2 6V4h8l2 3h10v13H2V6M2 10h20',
 paw:'M8 13c2-4 6-4 8 0l3 4c2 5-4 4-7 3s-9 2-7-3zM6 10a2 3 0 1 1-4 0 2 3 0 1 1 4 0M22 10a2 3 0 1 1-4 0 2 3 0 1 1 4 0M11 6a2 3 0 1 1-4 0 2 3 0 1 1 4 0M17 6a2 3 0 1 1-4 0 2 3 0 1 1 4 0',
 layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 gear:'M9 5l1-3h4l1 3 2 1 3-.5 2 3.5-2 2v2l2 2-2 3.5-3-.5-2 1-1 3h-4l-1-3-2-1-3 .5-2-3.5 2-2v-2L2 9l2-3.5 3 .5zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
 bell:'M5 10a7 7 0 0 1 14 0v5l2 3H3l2-3zM10 21h4',
 plus:'M5 12h14M12 5v14',close:'M6 6l12 12M6 18L18 6',arrow:'M9 6l6 6-6 6',back:'M15 6l-6 6 6 6',
 star:'M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z',
 clock:'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9M12 7v5l3 2',
 check:'M21 12a9 9 0 1 1-5-8M8 11l4 4 9-10',
 task:'M20 12v8H4V4h12M8 11l4 4 9-10',sliders:'M3 6h5m3 0h10M3 12h11m3 0h4M3 18h3m3 0h12M8 4v4m7 2v4m-8 2v4',
 ai:'M10 3q0 9 8 10-8 0-8 9 0-9-8-9 8-1 8-10M19 2v6m-3-3h6',refresh:'M20 10a8 8 0 1 0-1 7M20 3v7h-7',
 copy:'M8 7h13v14H8zM4 17H3V3h13v1'
}
const I=n=>icons[n]?`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[n]}"/></svg>`:''
const B=(title,fn,icon='',cls='',label='')=>`<button type="button" class="${cls}" data-act="${esc(fn)}" title="${esc(label||title)}">${I(icon)}${esc(title)}</button>`
const icon=(n,fn,label,extra='')=>B('',fn,n,'icon '+extra,label)
const offline=!!SNAPSHOT,modal=$('#modal')
let token=location.hash.slice(1)
if(!offline){if(token){sessionStorage.setItem('lab',token);history.replaceState(null,'','/')}else token=sessionStorage.getItem('lab')}
let db=SNAPSHOT,scope='',page='工作台',dt=new Date(),period='上下午',filters=0,query='',rows=[],events=[],tasks=[],stocks=[],alerts=[],projects=[],doc=null,preview=null
const day=d=>[d.getFullYear(),d.getMonth()+1,d.getDate()].map(v=>String(v).padStart(2,'0')).join('-')
const plus=(d,n)=>{let x=new Date(d);x.setDate(x.getDate()+n);return x}
const today=()=>day(new Date())
const categories=['全部实验','进行中','重要实验','已完成']
const titles=['实验日历','待办事项','最近打开','重要实验','库存与有效期提醒']
const names=['工作台','实验日历','实验记录','样本库','引物库','抗体库','模板中心','设置']
const navIcons=['home','cal','doc','vial','dna','y','folder','gear']
const labelMode=()=>({offline:'离线摘要',desktop:'桌面工作台',browser:'本机编辑'})[db.mode]
const toast=t=>{let e=$('#toast');e.textContent=t;e.style.display='block';clearTimeout(toast.timeout);toast.timeout=setTimeout(()=>e.style.display='none',3800)}
const empty=(t,action='')=>`<div class="empty">${esc(t)}${action}</div>`
const pop=(t,html,wide=false)=>{modal.className=wide?'wide':'';modal.innerHTML=`<div class="line"><h2>${esc(t)}</h2>${icon('close','close','关闭')}</div>${html}`;if(!modal.open)modal.showModal()}
const close=()=>modal.close()
const fail=e=>{let t=String(e.message||e);if(modal.open){let m=modal.querySelector('.message')||modal.appendChild(document.createElement('p'));m.className='bad message';m.textContent=t}else toast(t)}
async function api(op,a={}){
 if(offline)throw Error('请进入本机编辑模式')
 let r
 try{r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Labfolio':token},body:JSON.stringify({op,...a})})}catch{reconnect();throw Error('本机连接中断，保留当前页面及草稿，正在等待恢复。')}
 if(r.status===403)reconnect()
 const out=await r.json()
 if(!r.ok)throw Error(out.error||'本机连接已失效，请重新打开工作台')
 return out
}
const form=(title,html,fn,ok='保存',wide=false)=>{
 pop(title,`<form class="form">${html}<div class="actions">${B('取消','close')}<button type="submit" class="primary">${esc(ok)}</button></div></form>`,wide)
 let f=modal.querySelector('form')
 f.onsubmit=async ev=>{ev.preventDefault();let b=f.querySelector('[type=submit]');b.disabled=true;try{await fn(Object.fromEntries(new FormData(f)))}catch(e){fail(e)}finally{b.disabled=false}}
}
const input=(name,label,value='',type='text',extra='')=>`<label>${esc(label)}<input name="${name}" value="${esc(value)}" type="${type}" ${extra}></label>`
const options=(list,value)=>list.map(a=>{let [k,n]=Array.isArray(a)?a:[a,a];return `<option value="${esc(k)}" ${k===value?'selected':''}>${esc(n)}</option>`}).join('')
const select=(name,label,list,value)=>`<label>${esc(label)}<select name="${name}">${options(list,value)}</select></label>`
function fieldProject(key){
 const available=projects.filter(p=>!p.error)
 if(!available.length)throw Error('请先从设置中登记可用项目')
 return select('project','所属项目',available.map(p=>[p.id,p.name+(available.some(x=>x!==p&&x.name===p.name)?' · '+p.root:'')]),key||scope)
}
function collect(){
 if(scope&&!db.projects.some(p=>p.id===scope))scope=''
 projects=db.projects.filter(p=>!scope||p.id===scope)
 const all=field=>projects.flatMap(p=>(p[field]||[]).map(x=>({...x,p})))
 rows=all('rows').sort((a,b)=>Number(a.completed===true)-Number(b.completed===true)||(b.updated||0)-(a.updated||0)||b.eid.localeCompare(a.eid))
 events=all('events').concat(db.catalog?animalEvents():[]).sort((a,b)=>slot(a).localeCompare(slot(b)))
 tasks=all('tasks')
 stocks=db.catalog?sharedStock():all('stock');alerts=all('alerts')
}
const slot=e=>e.period||(e.time||'')+'–'+(e.end||'').slice(11,16)
const subsets=()=>[rows,rows.filter(r=>r.completed===false),rows.filter(r=>r.important),rows.filter(r=>r.completed)]
const segment=(arr,value,act)=>`<div class="segment">${arr.map((x,i)=>B(x,act+':'+i,'',x===value?'active':'')).join('')}</div>`
const head=(t,action='',sub='')=>`<div class="heading"><div class="row"><h1>${esc(t)}</h1>${sub}</div>${action}</div>`
const tag=(t,c='')=>`<span class="tag ${c}">${esc(t)}</span>`
function shell(){
 const previousNav=$('#rail nav')
 const offset=previousNav&&[previousNav.scrollLeft,previousNav.scrollTop]
 const nav=i=>`<button data-act="nav:${i}" title="${names[i]}" class="${(i===2&&doc||page===names[i]&&!doc)?'active':''}">${I(navIcons[i])}<span>${names[i]}</span></button>`
 const libraries=db.catalog?resourceRail():'<hr><h5>资源库</h5>'+[3,4,5].map(nav).join('')
 $('#rail').innerHTML=`<div class="brand" title="${labelMode()}">${I('lab')}<span>Labfolio</span></div>
 <nav aria-label="工作台导航"><h5>工作空间</h5>${[0,1,2].map(nav).join('')}${libraries}<hr>${nav(6)}</nav>
 <div class="foot">${nav(7)}</div>`
 if(offset)$('#rail nav').scrollTo(...offset)
 $('#bar').innerHTML=`<button class="search" data-act="search" aria-label="搜索" title="搜索 (${db.macOS?'⌘':'Ctrl'} K)">${I('search')}<span class="clip">${offline?'搜索实验摘要…':'搜索实验、样本、引物、抗体…'}</span><kbd>${db.macOS?'⌘':'Ctrl'} K</kbd></button>
 ${doc||!['工作台','设置'].includes(page)?tag(labelMode()):''}
 <select id="scope" aria-label="项目范围">${options([['','全部项目'],...db.projects.map(p=>[p.id,p.name+(db.projects.some(q=>q!==p&&q.name===p.name)?' · '+p.root:'')+(p.error?' · 离线':'')])],scope)}</select>
 ${icon('bell','alerts','库存提醒')}${offline?B('重试连接','connect','doc','primary'):B('新建实验','new','plus','primary')}
 ${!offline?B('AI 助手','assistant','ai'):''}`
 $('#scope').onchange=ev=>{scope=ev.target.value;go('工作台')}
}
function table(list,recent=false){
 if(!list.length)return recent?empty('尚未打开实验'):empty('暂无符合条件的实验',offline?'':B('新建实验','new','plus','ghost'))
 const columns=['实验名称','所属项目','实验目的','状态','实验日期','重要程度']
 return '<div class="tablewrap"><table class="list"><thead><tr>'+columns.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+list.map(r=>{
  const i=rows.indexOf(r)
  const summary=offline||r.p.error?null:purposeHTML((r.purpose||'').trim())
  const purpose=summary===null?'连接后查看':!summary?'未填写':`<details class="purpose"><summary>${summary}</summary><div>${summary}</div></details>`
  const star=r.important===true?'重要':r.important===false?'普通':'待核对'
  const name=r.p.name+(db.projects.some(p=>p!==r.p&&p.name===r.p.name)?' · '+r.p.id.slice(0,6):'')
  const completion=offline||r.p.error||r.readonly||typeof r.completed!=='boolean'?'':`<input type="checkbox" data-act="complete:${i}" aria-label="实验完成 · ${esc(r.title)}" title="标记实验执行结束，保留步骤进度" ${r.completed?'checked':''}> `
  const values=[recordLink(r)+icon('copy','path:'+i,'查看原件路径')+(r.warning?tag(r.warning,'warn'):''),esc(name),purpose,completion+statusTag(r),esc(r.actual||'未填写'),
    offline||r.p.error||r.readonly||typeof r.important!=='boolean'?star:`<input class="importance" type="checkbox" data-act="star:${i}" title="${star} · 切换重要程度" aria-label="重要 · ${esc(r.title)}" ${r.important?'checked':''}>`]
  return '<tr>'+values.map((v,j)=>`<td data-label="${columns[j]}">${v}</td>`).join('')+'</tr>'
 }).join('')+'</tbody></table></div>'
}
const statusTag=r=>(r.completed===true?tag('已完成','dim'):r.completed===false?tag('● 进行中'):tag('请核对完成属性','warn'))
const recordLink=r=>offline&&!r.p.error?`<a class="name" href="${esc(db.default==='Obsidian'?r.obsidian:r.uri)}">${I('doc')} ${esc(r.title)}</a>`:B(r.title,'read:'+rows.indexOf(r),'doc','name')
const statCards=()=>`<div class="grid">${subsets().map((list,i)=>`<button data-act="filter:${i}" class="stat"><span>${categories[i]}</span><b>${list.length}</b></button>`).join('')}</div>`
function conflict(e){
 const precise=x=>!x.cancelled&&!x.period&&x.time&&(x.end||x.minutes)
 if(!precise(e))return false
 if(typeof e.conflict==='boolean')return e.conflict
 const range=x=>{
  const start=Date.parse(x.date+'T'+x.time)
  return [start,x.end?Date.parse(x.end):start+x.minutes*60000]
 }
 let [l,r]=range(e)
 return events.some(x=>x!==e&&precise(x)&&range(x)[0]<r&&range(x)[1]>l)
}
const progress=list=>{
 const n=list.filter(t=>t.done).length
 return n+'/'+list.length+' '+Math.round(1000*n/(list.length||1))/10+'%'
}
const samePlan=(a,b)=>a.p===b.p&&(a.eid?a.eid===b.eid:a.plan&&a.plan===b.plan)
const active=t=>!t.done&&!t.skipped&&!t.cancelled
const calendarModes=['日','周','月']
const calendarMode=()=>db.calendarViews?.[page]||'周'
function calendarPage(d,mode,n){
 if(!n)return new Date()
 if(mode!=='月')return plus(d,n*(mode==='周'?7:1))
 const x=new Date(d)
 x.setMonth(x.getMonth()+n,1)
 x.setDate(Math.min(d.getDate(),new Date(x.getFullYear(),x.getMonth()+1,0).getDate()))
 return x
}
function calendar(){
 const mode=calendarMode(),sel=day(dt),month=mode==='月'
 const anchor=month?plus(dt,1-dt.getDate()):dt
 const start=mode==='日'?dt:plus(anchor,-((anchor.getDay()+6)%7))
 const count=month?7*Math.ceil(((anchor.getDay()+6)%7+new Date(dt.getFullYear(),dt.getMonth()+1,0).getDate())/7):mode==='周'?7:1
 const turn=(n,arrow,label)=>'<span data-day="'+day(calendarPage(dt,mode,n))+'">'+icon(arrow,'calendarPage:'+n,label+mode)+'</span>'
 let html='<div class="line calendar-tools">'+segment(['小时','上下午'],period,'period')+'<b>'+sel+'</b><div class="row">'+turn(-1,'back','上一')+B('今天','calendarPage:0','','ghost')+turn(1,'arrow','下一')+'</div></div><div class="week">'
 for(let i=0;i<count;i++){
  const d=plus(start,i),v=day(d),total=events.filter(x=>x.date===v).length
  const label=(i<7?'周'+'日一二三四五六'[d.getDay()]:'')+'<b>'+(month&&d.getMonth()!==dt.getMonth()?d.getMonth()+1+'/':'')+d.getDate()+'</b>'
  html+='<button class="'+(sel===v?'sel':'')+'" aria-label="'+v+'，'+total+' 项" data-day="'+v+'" data-act="date:'+v+'">'+label+(month?(total?total+' 项':'　'):'<i>'+'<em></em>'.repeat(Math.min(total,4))+'</i>')+'</button>'
 }

 let list=events.filter(x=>x.date===sel)
 const hr=e=>period==='上下午'&&!e.period?(e.time<'12:00'?'上午':'下午'):slot(e)
 const upcoming=events.filter(e=>e.date>=today()||e.status_label?.includes('占位已过期')).sort((a,b)=>a.date.localeCompare(b.date)||(a.time||(a.period==='上午'?'00':'12')).localeCompare(b.time||(b.period==='上午'?'00':'12'))).slice(0,5)
 const recent=upcoming.length?'<details><summary>近期安排</summary>'+upcoming.map(e=>{
  const group=tasks.filter(t=>t.p===e.p&&(e.experiment?t.eid===e.experiment:e.plan&&t.plan===e.plan))
  return '<div class="item">'+esc(e.date+' '+slot(e))+' '+B(e.title,'event:'+events.indexOf(e),'','name grow')+'<small>'+esc([group.length?progress(group):'',e.status_label].filter(Boolean).join(' · '))+'</small></div>'
 }).join('')+'</details>':''
 const pending=tasks.filter(t=>t.status_label?.includes('日历待恢复'))
 const notice=pending.length?'<p class="warn">日历待恢复 · '+pending.map(t=>esc(t.title)).join('、')+'</p>':''
 return html+'</div>'+(projects.some(p=>p.coverageIncomplete)?'<p class="warn">忙闲检查范围不完整</p>':'')+notice+(list.length?list.map((e,i)=>{
 let group=tasks.filter(t=>t.p===e.p&&(e.experiment?t.eid===e.experiment:e.plan?t.plan===e.plan:t.event===e.id))
 return `<div class="event" draggable="${!offline&&e.locked!==true&&!e.p.error}" data-index="${events.indexOf(e)}" style="--mark:${['#24856b','#537abb','#9c75ce'][i%3]}"><time>${esc(hr(e))}</time>${B(e.title,'event:'+events.indexOf(e),'','name grow')}${group.length?`<small>${progress(group)}</small>`:''}${e.locked===true?tag('已锁定'):''}${e.status_label?tag(e.status_label,'warn'):''}${conflict(e)?tag('时间冲突','warn'):tag(e.kind,['','blue','violet'][i%3])}</div>`}).join(''):empty('这一天还没有安排',offline?'':B('添加日程','addEvent','plus','ghost')))+recent
}
let timeline=false,showTaskBin=false,binTimer
function taskBin(){
 const now=Date.now()
 const items=tasks.filter(t=>t.done&&!t.skipped&&!t.cancelled&&Date.parse(t.bin_until)>now)
 items.sort((a,b)=>Date.parse(a.bin_until)-Date.parse(b.bin_until))
 if(items.length){
  // Long months can exceed the browser's maximum timer delay.
  binTimer=setTimeout(()=>{
   const card=$('[data-box="1"]')
   if(card&&showTaskBin)card.outerHTML=box(1)
  },Math.min(Date.parse(items[0].bin_until)-now,2147483647))
 }
 const list=items.map(t=>{
  const i=tasks.indexOf(t),record=rows.find(r=>r.p===t.p&&r.eid===t.eid)
  const source=[t.p.name,record?.title||t.eid,t.group].filter(Boolean).join(' · ')
  const restore=!offline&&!t.p.error&&!t.p.readonly&&(t.eid?!!t.entry:!t.plan)
  return `<div class="task"><div class="grow">${B(t.title,'task:'+i,'','name')}
   <small>${esc(source)}</small><small>${esc(t.bin_until.slice(0,19).replace('T',' '))} 到期</small></div>
   ${restore?B('撤销完成','toggle:'+i):''}</div>`
 }).join('')
 return '<p class="muted">已完成事项保留一个月，到期后自动移出。时间为北京时间。</p>'+
  '<div class="tasks task-bin">'+(list||empty('回收站为空'))+'</div>'
}
function todo(){
 clearTimeout(binTimer)
 if(showTaskBin)return taskBin()
 const valid=tasks.filter(t=>t.eid||t.plan),count=valid.filter(t=>t.done).length
 let s=`<div class="completion"><span>完成进度</span><div class="bar"><div style="width:${100*count/(valid.length||1)}%"></div></div><span>${progress(valid)}</span></div>`
 const groups=new Map()
 const ordered=timeline?[...tasks].sort((a,b)=>(a.due||'9999').localeCompare(b.due||'9999')):tasks
 for(const t of ordered){const k=timeline?(t.due||'未排期'):JSON.stringify([t.p.id,t.eid,t.plan,t.group||t.stage_key]);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(t)}
 let out=''
 for(const groupTasks of groups.values()){
  const entries=groupTasks.filter(t=>!t.done)
  if(!entries.length)continue
  let x=entries[0],r=rows.find(r=>r.eid===x.eid&&x.p===r.p)
  const group=x.group||x.stage_key||(x.eid||x.plan?'':'独立待办')
  out+='<strong>'+esc(timeline?x.due||'未排期':[x.p.name,group].filter(Boolean).join(' · '))+'</strong>'
  if(!timeline&&r)out+=`<div class="line">${recordLink(r)}<small>${progress(groupTasks)}</small></div>`
  else if(!timeline&&x.plan)out+='<div class="line"><b>实验计划</b><small>'+progress(groupTasks)+'</small></div>'
  out+=entries.map(t=>`<div class="task"><input aria-label="完成 ${esc(t.title)}" type="checkbox" data-act="toggle:${tasks.indexOf(t)}" ${offline||t.skipped||t.cancelled||t.p.error||t.p.readonly||(t.plan&&!t.eid)?'disabled':''}>${B(t.title,'task:'+tasks.indexOf(t),'','name grow')}${t.status_label?tag(t.status_label,'warn'):''}<small>${esc(t.cancelled?'已取消安排':t.skipped?'已跳过':t.due===today()?'今天':t.due||'待排期')}</small></div>`).join('')
 }
 return s+'<div class="tasks">'+(out||empty('暂无待办',offline?'':B('添加待办','addTask','plus','ghost')))+'</div>'
}
function box(i){
 const taskActions=showTaskBin?B('返回待办','taskBin','back','ghost'):
  B(timeline?'按实验分层':'按时间查看','taskView','','ghost')+B('回收站','taskBin','bin','ghost')+(offline?'':icon('plus','addTask','添加待办'))
 const edges=[segment(calendarModes,calendarMode(),'calendarMode')+(offline?'':icon('plus','addEvent','添加日程')),taskActions,B('查看全部','filter:0','arrow','ghost'),B('查看全部','filter:2','arrow','ghost'),B('查看全部','alerts','arrow','ghost')]
 let inside=[calendar,todo,()=>table(rows.filter(r=>r.recent>0).sort((a,b)=>b.recent-a.recent).slice(0,4),true),()=>subsets()[2].slice(0,5).map(r=>`<div class="item">${I('star')}<div class="grow">${recordLink(r)}</div>${statusTag(r)}</div>`).join('')||empty('尚未标记重要实验'),()=>alertList(5)][i]()
 const title=i===1&&showTaskBin?I('bin')+'回收站':I(['cal','task','clock','star','bell'][i])+titles[i]+(i===1?' '+tag(tasks.filter(active).length):'')
 return `<section class="card" data-box="${i}" style="grid-column:span ${db.layout.sizes?.[i]||[7,5,12,6,6][i]}"><div class="line"><h2>${title}</h2><div class="row">${edges[i]}</div></div>${inside}</section>`
}
function alertList(n){return alerts.slice(0,n).map(a=>`<div class="item"><div class="grow">${esc(a.label)} <small>${esc(a.kind+' · '+a.p.name)}</small></div>${tag(a.flags.join(' · '),'warn')}${offline?`<a href="${esc(a.uri)}">原件</a>`:''}</div>`).join('')||empty('暂无库存与有效期提醒')}
function render(){
 collect();shell();if(!offline)syncAssistant()
 if(doc){renderDoc();return}
 let html=db.exportError?'<p class="warn">离线摘要更新失败 · '+esc(db.exportError)+'</p>':''
 html+=projects.filter(p=>p.readonly).map(p=>'<p class="warn">'+esc(p.name+' · '+p.readonly)+'</p>').join('')
 html+=projects.filter(p=>p.error||p.stockError).map(p=>`<p class="warn">${esc(p.name)} · ${esc(p.error?'项目离线，显示上次摘要 · '+(p.asOf||'无缓存'):p.stockError)}</p>`).join('')
 if(page==='工作台'){
  html+=head(page,B('自定义首页','layout','sliders'),tag(labelMode())+`<small>${offline?'更新于 '+db.at:new Date().toLocaleDateString('zh-CN',{dateStyle:'full'})}</small>`)
  if(!projects.length&&!offline)html+=`<div class="card line" style="margin-bottom:16px"><div><h2>开始使用 Labfolio</h2><small>打开含 experiment-project.yaml 的项目，或在空目录中新建项目。</small></div><div class="row">${B('打开项目','register:addProject','folder')}${B('新建项目','register:create','plus','primary')}</div></div>`
  html+=statCards()+'<div class="board">'+(db.layout.order||[0,1,2,3,4]).filter(i=>!db.layout.hidden?.includes(i)).map(box).join('')+'</div>'
 }else if(page==='实验日历')html+=head(page,offline?'':B('新增关键步骤','addTask','plus','primary'))+'<div class="board">'+box(0)+box(1)+'</div>'
 else if(page==='实验记录'){
  html+=head(page,segment(['全部','进行中','已完成'],['全部','进行中','已完成'][filters],'status'))+`<div class="card">
   <div class="row wrap record-options">
    <select aria-label="所属项目" data-list="project">${options([['','全部项目'],...projects.map(p=>[p.id,p.name+' · '+p.id.slice(0,6)])],criteria.project)}</select>
    <select aria-label="重要程度" data-list="importance">${options(['全部重要程度','重要','普通'],criteria.importance)}</select>
    <label>实验日期 <input type="date" data-list="date" value="${esc(criteria.date)}"></label>
    <select aria-label="排序" data-list="order">${options(['进行中优先','实验日期降序','最近更新','重要优先'],criteria.order)}</select>
    ${B('重置','filter:0')}
   </div>
   <input id="query" placeholder="搜索名称、编号、项目、目的或日期…" value="${esc(query)}"><div id="results">${results()}</div></div>`
 }else if(page==='设置')html+=settings()
 else html+=resources()
 $('#content').innerHTML=(offline?'':tabBar())+html
}


const defaultCriteria=()=>({project:'',importance:'全部重要程度',date:'',order:'进行中优先'})
let criteria=defaultCriteria()
function results(){
 const {project,importance,date,order}=criteria
 const list=rows.filter(r=>(!filters||r.completed===(filters===2))&&(!project||r.p.id===project)
  &&(importance==='全部重要程度'||r.important===(importance==='重要'))&&(!date||r.actual===date)
  &&[r.title,r.eid,r.p.name,r.tags,r.purpose,r.actual].join(' ').toLowerCase().includes(query.toLowerCase()))
 if(order==='实验日期降序')list.sort((a,b)=>(b.actual||'').localeCompare(a.actual||''))
 if(order==='最近更新')list.sort((a,b)=>(b.updated||0)-(a.updated||0))
 if(order==='重要优先')list.sort((a,b)=>Number(!!b.important)-Number(!!a.important))
 return '<small>'+list.length+' 项</small>'+table(list)
}
document.addEventListener('change',e=>{
 if(e.target.dataset.list){criteria[e.target.dataset.list]=e.target.value;$('#results').innerHTML=results()}
})
function settings(){
 if(offline)return head('设置',tag(labelMode()))+'<div class="card"><h2>项目清单</h2>'+db.projects.map(p=>'<p>'+esc(p.name+' · '+p.root)+'</p>').join('')+'<p>摘要生成于 '+esc(db.at)+'</p>'+B('进入本机编辑','connect')+'</div>'
 return head('设置',tag(labelMode()))+`<div class="vstack"><div class="card"><div class="line"><h2>项目清单</h2><div class="row">${B('扫描目录','register:scan')}${B('打开项目','register:addProject','folder')}${B('新建项目','register:create','plus','primary')}</div></div>`+
 db.projects.map((p,i)=>`<div class="item"><div class="grow"><b>${esc(p.name)}</b> ${p.error?tag('离线','warn'):tag('可用')}<br><small>${esc(p.root)}</small></div>${B('重新定位','register:locate:'+i)}${B('解除关联','remove:'+i,'','ghost')}</div>`).join('')+
 `</div><div class="card"><h2>工作模式与原件</h2><p class="muted">${offline?'摘要生成于 '+db.at+'。进入本机编辑后可管理项目。':esc(db.page)}</p><br><div class="row wrap">${B('启动偏好','prefs','sliders')+B('启用登录连接','bridge:enable')+B('停用连接','bridge:disable')+B('移除连接','bridge:remove')}${B(offline?'进入本机编辑':'打开离线摘要',offline?'connect':'offline','folder')}${offline?'':B(db.mode==='desktop'?'切换到浏览器':'切换到桌面窗口','switch')}${db.mode==='desktop'?B('高级工具与备份','tool:设置','gear'):''}</div></div>
 ${updateSettings()}<div class="card"><h2>可恢复草稿</h2>${(db.drafts||[]).map((s,i)=>`<div class="item"><span class="grow">${esc(s.eid||'未命名实验')} · ${esc(new Date(s.time*1000).toLocaleString())}</span>${B('恢复','restore:'+i)}${B('丢弃','drop:'+i)}</div>`).join('')||empty('暂无草稿')}</div></div>`
}
function resources(){
 if(page==='模板中心'&&!offline&&window.templatePage)return window.templatePage()
 if(db.catalog&&page!=='模板中心')return resourcePage()
 let kind=page.slice(0,2),tpl=page==='模板中心'
 let action=db.mode==='desktop'&&kind!=='样本'?B('高级管理','tool:'+kind,'sliders'):''
 let data=stocks.filter(s=>s.kind===kind)
 return head(page,`<div class="row">${action}${offline||tpl?'':B('登记入库','stock','plus','primary')}</div>`)+`<div class="card">`+(offline?projects.map(p=>'<p>'+esc(p.name+' · '+(tpl?'模板请连接本机后查看':kind+' '+(p.resources?.[kind]??'未知')+' 项'))+'</p>').join('')+B('进入本机编辑','connect'):tpl?projects.map(p=>p.templates.map(t=>`<div class="item"><span class="grow">${esc(t)} <small>${esc(p.name)}</small></span>${B('使用模板','template:'+db.projects.indexOf(p)+':'+p.templates.indexOf(t))}</div>`).join('')).join('')||empty('暂无已登记的模板'):data.length?`<div class="tablewrap"><table><tr><th>编号</th><th>名称</th><th>项目</th><th>位置</th><th>余量</th><th>操作</th></tr>${data.map(s=>`<tr><td>${esc(s.id)}</td><td>${esc(s.name)}</td><td>${esc(s.p.name)}</td><td>${esc(s.location)}</td><td>${esc((s.qty??'未知')+' '+s.unit)}</td><td>${B('库存操作','stock:'+stocks.indexOf(s))}</td></tr>`).join('')}</table></div>`:empty('暂无'+kind))+'</div>'
}
async function update(op,a){
 db=await api(op,a);close();render();if(db.exportError)toast('离线摘要更新失败 · '+db.exportError)
 if(db.calendarWarnings?.length)toast(db.calendarWarnings.join('、'))
}
const mutation=(op,t,opt={})=>update(op,{project:t.p.id,rev:t.p.rev,id:t.id,...opt})
function go(n){if(doc)leaveDoc();doc=null;page=n;showTaskBin=false;query='';close();render();scrollTo(0,0)}
function editDate(e){
 if(offline)return connect()
 form('调整日程 · '+e.title,input('date','日期',e.date,'date','required')+`<label><span><input type="checkbox" name="only"> 提前时仅调整当前步骤</span></label><small>默认等距移动同一实验后续未执行的安排。冲突会在日历中标出。</small>`,d=>mutation('move',e,{date:d.date,only:!!d.only}))
}

function addTask(kind,t=null,record=null){
 const p=t?.p||record?.p||projects.find(p=>!p.error)
 if(!p)return act('register:addProject')
 const isEvent=kind==='addEvent',slot=events.find(x=>t&&x.id===t.event&&x.p===t.p)
 form(t?'安排步骤':isEvent?'添加日程':'添加待办或关键步骤',
 (t||record?tag(p.name):fieldProject(p.id))+(t?tag(t.title):input('title','名称','','text','required maxlength="200"')+
 (isEvent?select('kind','类型',['实验计划','会议','采购','仪器预约'])+select('template','从模板拆解计划',[['','手动安排'],...p.templates]):'')+
 (record?tag(record.title):select('eid','关联实验',[['','独立事项'],...rows.filter(r=>r.p===p).map(r=>[r.eid,r.eid+' · '+(r.purpose||'实验目的未记录')])]))+
 input('group','阶段名称（同一实验下默认合并）')+input('samples','样品编号（可选，逗号分隔）'))+
 `<div class="row">${input('date','日期',t?.due||(isEvent?day(dt):''),'date',isEvent?'required':'')}${select('period','排期',['上午','下午','精确时间'],slot?.period||(slot?.time?'精确时间':'上午'))}</div>
 <div class="row" id="times" style="display:${slot?.time?'flex':'none'}">${input('time','开始',slot?.time||'','time')}${input('end','结束',slot?.end?.slice(11,16)||'','time')}${input('minutes','或时长（分钟）','','number','min="1"')}</div>
 <label><span><input name="split" type="checkbox" ${t?.split?'checked':''}> 独立排期</span></label>${t?'<label><span><input type="checkbox" name="only"> 提前时仅调整当前步骤</span></label>':''}`,
 async d=>{
  if(d.period!=='精确时间'){delete d.time;delete d.end;delete d.minutes}else delete d.period
  let pr=db.projects.find(x=>x.id===d.project)||p
  await mutation(t?'schedule':'add',t||{p:pr},{...d,eid:record?.eid||d.eid,samples:(d.samples||'').split(/[,，\s]+/).filter(Boolean),split:!!d.split})
  if(d.date){dt=new Date(d.date+'T12:00');render()}
 })
 $('[name=period]').onchange=e=>$('#times').style.display=e.target.value==='精确时间'?'flex':'none'
 if($('[name=project]'))$('[name=project]').onchange=e=>{
  $('[name=eid]').innerHTML=options([['','独立事项'],...rows.filter(r=>r.p.id===e.target.value).map(r=>[r.eid,r.eid+' · '+(r.purpose||'实验目的未记录')])])
  if(isEvent)$('[name=template]').innerHTML=options([['','手动安排'],...projects.find(x=>x.id===e.target.value).templates])
 }
}
function taskDetail(t,i){
 let sam=Object.entries(t.samples||{}),allBad=sam.length&&sam.every(([,s])=>['无效','废弃'].includes(s))
 const peers=tasks.filter(x=>x!==t&&samePlan(t,x)&&active(x))
 const linked=t.eid&&rows.find(r=>r.p===t.p&&r.eid===t.eid)
 let actions=''
 if(!offline&&!t.p.error){
  if(linked)actions+=B('打开实验','read:'+rows.indexOf(linked))
  if(active(t)){
   actions+=B('改名','rename:'+i)+B('上移','up:'+i)+B('下移','down:'+i)
   if(!t.inherited)actions+=B('删除','delete:'+i)
   if(t.plan||t.eid)actions+=B('拆分步骤','divide:'+i)
   if(peers.length)actions+=B('合并步骤','combine:'+i)
   if(peers.some(x=>x.event&&x.event!==t.event))actions+=B('合回日程','join:'+i)
   if(allBad)actions+=B('重新执行','retry:'+i)+B('跳过','skip:'+i)
   actions+=B('安排日期','schedule:'+i,'cal','primary')
  }
  if(t.eid&&!t.cancelled)actions+=B('提前终止','terminate:'+i)
 }
 pop(t.title,`<small>${esc([t.p.name,t.group,t.due,t.status_label].filter(Boolean).join(' · '))}</small><p>${esc((t.detail||[]).join('，'))}</p>`+
 sam.map(([id,v],j)=>`<div class="line item">${esc(id)}<select data-sample="${i}:${j}" ${!active(t)||!t.eid||t.p.error?'disabled':''}>${options(['待执行','完成','无效','废弃'],v)}</select></div>`).join('')+
 (sam.length?'<small>无效或废弃会将相应样品移出共享库存，保留历史。</small>':'')+
 `<div class="actions">${actions}</div>`)
}
function projectControls(f,busy){
 f.elements.path.readOnly=busy
 f.querySelector('[data-act="browse"]').disabled=busy
 f.querySelector('[type=submit]').disabled=busy||!f.elements.path.value.trim()
}
async function act(code,el){
 let [op,id,arg]=code.split(':'),i=Number(id),r=rows[i],t=tasks[i],e=events[i],p=db.projects[i]
 if(op==='taskView'){timeline=!timeline;return render()}
 if(op==='taskBin'){showTaskBin=!showTaskBin;return render()}
 if(op==='close')return close()
 if(!offline&&writing)return
 if(!offline&&op==='upgrade')return updateAction(id,arg,el)
 if(!offline&&op==='browse'){
  const f=el.closest('form'),field=f.elements.path,initial=field.value,session=token
  if(el.disabled||field.readOnly)return
  projectControls(f,true)
  try{
   const path=await api('chooseFolder',{existing:f.dataset.projectAction==='addProject'})
   if(path&&session===token&&!reconnectTimer&&modal.open&&el.isConnected&&field.value===initial){
    field.value=path
    modal.querySelector('.message')?.remove()
   }
  }catch(e){if(modal.open&&el.isConnected&&session===token)fail(e)}finally{projectControls(f,false)}
  return
 }
 if(op==='res')return resourceAction(id,arg)
 if(op==='event'&&e?.animal)return animalAction(e)
 if(op==='assistant')return openAssistant()
 if(op==='tab'||op==='closeTab')return switchTab(i,op==='closeTab')
 if(op==='nav'&&names[i]!=='实验记录')return go(names[i])
 if(op==='status'){filters=i;return render()}
 if(op==='filter'||(op==='nav'&&names[i]==='实验记录')){
  filters=op==='nav'?0:[0,1,0,2][i]
  criteria=defaultCriteria()
  if(op==='filter'&&i===2)criteria.importance='重要'
  return go('实验记录')
 }
 if(op==='period'){period=['小时','上下午'][i];return render()}
 if(op==='calendarMode'){
  const mode=calendarModes[i]
  if(!offline)return update('prefs',{calendarView:[page,mode]})
  db.calendarViews={...db.calendarViews,[page]:mode}
  return render()
 }
 if(op==='calendarPage'||op==='date'){
  dt=op==='date'?new Date(id+'T12:00'):calendarPage(dt,calendarMode(),i)
  return render()
 }
 if(op==='alerts')return pop('库存与有效期提醒',alertList(alerts.length))
 if(op==='search'){
  pop('全局搜索','<input autofocus placeholder="输入实验名称、编号或关键字" id="find" style="width:100%"><div id="hits" class="scroll"></div>',true)
  $('#find').oninput=ev=>{let v=ev.target.value.toLowerCase();$('#hits').innerHTML=table(rows.filter(r=>[r.title,r.eid,r.p.name,r.tags,r.purpose,r.actual].join(' ').toLowerCase().includes(v)))+stocks.filter(s=>v&&[s.id,s.name].join().toLowerCase().includes(v)).map(s=>`<div class="item">${esc([s.kind,s.id,s.name,s.qty,s.unit].join(' '))}</div>`).join('')}
  $('#find').focus();$('#find').dispatchEvent(new Event('input'));return
 }
 if(op==='path')return pop('原始记录',`<p>${esc(r.p.name)}</p><pre>${esc(r.path)}</pre><div class="actions">${B('复制路径','copy:'+i,'copy')}${r.p.error?'':offline?`<a class="btn" href="${esc(r.obsidian)}">Obsidian</a><a class="btn" href="${esc(r.uri)}">打开原件</a>`:B('打开目录','open:'+i+':目录')+B('Obsidian','open:'+i+':Obsidian')+B('系统默认','open:'+i+':系统')+B('内置阅读','internal:'+i,'','primary')}</div>`)
 if(op==='copy'){await navigator.clipboard.writeText(r.path);close();return toast('已复制路径')}
 if(op==='task')return taskDetail(t,i)
 if(op==='event'){
  const linked=rows.find(r=>r.p===e.p&&r.eid===e.experiment)
  const steps=tasks.filter(t=>t.p===e.p&&(t.event===e.id||Object.values(t.slots||{}).includes(e.id)))
  let actions=offline?'':B(e.locked===true?'解锁日期':'锁定日期','lockDate:'+i)+(e.locked===true?'':B('改期','move:'+i))+B('取消日程','cancel_event:'+i)
  if(linked)actions+=offline?recordLink(linked):B('打开实验','read:'+rows.indexOf(linked))
  else if(!offline&&!e.experiment&&e.kind==='实验计划')actions+=B('开始实验','begin:'+i,'','primary')
  return pop(e.title,'<p>'+esc([e.p.name,e.date,slot(e),e.status_label,conflict(e)?'时间冲突':''].filter(Boolean).join(' · '))+'</p>'+steps.map(t=>'<div class="item">'+B(t.title,'task:'+tasks.indexOf(t),'task','name')+'</div>').join('')+'<div class="actions">'+actions+'</div>')
 }
 if(op==='layout'){
  let order=db.layout.order||[0,1,2,3,4]
  form('自定义首页',order.map(j=>`<div class="row" data-pos="${j}"><label><input type="checkbox" name="v${j}" ${db.layout.hidden?.includes(j)?'':'checked'}><b class="grow">${titles[j]}</b></label><select aria-label="${titles[j]}宽度" name="s${j}">${options([['5','窄'],['6','一半'],['7','宽'],['12','整行']],String(db.layout.sizes?.[j]||[7,5,12,6,6][j]))}</select>${B('上移','lift','','ghost')}</div>`).join('')+B('恢复默认','resetLayout'),async d=>{
   let layout={order:$$('[data-pos]').map(el=>Number(el.dataset.pos)),hidden:order.filter(j=>!d['v'+j]),sizes:order.map((_,j)=>Number(d['s'+j]))}
   if(offline){db.layout=layout;close();render()}else await update('prefs',{layout})
  });return
 }
 if(op==='lift'){let box=el.parentElement;if(box.previousElementSibling?.hasAttribute("data-pos"))box.previousElementSibling.before(box);return}
 if(op==='resetLayout'){if(offline){db.layout={};close();return render()}return update('prefs',{layout:{}})}
 if(offline)return connect()
 if(op==='bridge'&&confirm('确定更改当前用户的登录连接组件？移除将同时清除已配对浏览器授权。'))return update('connector',{mode:id})
 if(op==='prefs')return form('启动偏好',select('preferred','默认入口',['自动','桌面','浏览器'],db.preferred)+select('default','点击记录名称时',['内置阅读','系统默认','Obsidian'],db.default)+input('dir','离线摘要目录',db.dir,'text','required')+`<label><span><input type="checkbox" name="auto" ${db.auto?'checked':''}> 每次调用 Skill 都打开摘要</span></label>`,d=>update('prefs',{...d,auto:!!d.auto}))
 if(op==='register'){
  const pick=id==='create'||id==='addProject'
  form(({addProject:'打开项目',create:'新建项目',scan:'扫描目录',locate:'重新定位'})[id],input('path',id==='create'?'新项目空目录':'本机文件夹路径','','text','required')+(pick?B('浏览','browse','folder'):'')+'<small>仅登记本机项目。解除关联不会删除文件。</small>',d=>update(id,{path:d.path.trim().replace(/^"|"$/g,''),project:db.projects[Number(arg)]?.id}))
  if(!offline&&pick){
   const f=modal.querySelector('form'),submit=f.onsubmit
   f.dataset.projectAction=id
   f.elements.path.oninput=()=>{
    if(f.elements.path.readOnly)return
    modal.querySelector('.message')?.remove()
    projectControls(f,false)
   }
   f.onsubmit=async ev=>{
    ev.preventDefault()
    if(f.elements.path.readOnly||!f.elements.path.value.trim())return
    projectControls(f,true)
    try{await submit(ev)}finally{projectControls(f,false)}
   }
   return act('browse',f.querySelector('[data-act="browse"]'))
  }
  return
 }
 if(op==='remove'&&confirm('从本机工作台移除该项目？原始文件保留。')){scope='';return update('remove',{project:p.id})}
 if(op==='tool')return api('tools',{tool:id})
 if(op==='offline'||op==='switch')return api(op,{mode:db.mode==='desktop'?'serve':'desktop'})
 if(op==='star'||op==='complete'){
  const star=op==='star',value=star?!r.important:!r.completed
  const s=tabs.find(t=>t.project===r.p.id&&t.experiment===r.eid)
  writing=true
  try{
   await queue
   if(s&&(s.changed||s.dirty)){
    Object.assign(s,await api(star?'readImportant':'readCompletion',{...sessionArgs(s),text:s.text,value}))
    db=await api('list');render()
   }else{
    await update(star?'important':'completed',{project:r.p.id,eid:r.eid,value})
    if(s)Object.assign(s,await api('read',{project:s.project,eid:s.experiment,background:true}))
   }
  }finally{writing=false}
  return
 }
 if(['open','read','internal'].includes(op)){
  if(!r)throw Error('关联原件已缺失，请核对实验目录')
  try{
   if(r.p.error)throw Error('项目离线，请在设置中重新定位')
   const mode=op==='internal'?'内置阅读':arg||db.default
   if(mode==='内置阅读')return await openDoc('read',{project:r.p.id,eid:r.eid})
   await api('open',{project:r.p.id,eid:r.eid,mode})
   close()
   if(!doc&&mode!=='目录'){db=await api('list');render()}
  }catch(err){await act('path:'+i);fail(err)}
  return
 }
 if(op==='templates')return window.templateLibrary(p.id,arg)
 if(op==='new'||op==='template'){
  if(!projects.some(p=>!p.error))return act('register:addProject')
  let pr=p||projects.find(x=>!x.error)
  form('新建实验',fieldProject(pr.id)+input('title','实验名称','','text','required')+select('template','实验模板',[['','空白实验'],...pr.templates],pr.templates[arg]),d=>openDoc('new',d),'进入编辑')
  $('[name=project]').onchange=ev=>$('[name=template]').innerHTML=options([['','空白实验'],...projects.find(p=>p.id===ev.target.value).templates]);return
 }
 if(op==='begin')return openDoc('new',{project:e.p.id,event:e.plan||e.id,title:events.find(x=>x.id===e.plan&&x.p===e.p)?.title||e.title})
 if(op==='restore'||op==='drop'){let d=db.drafts[i];if(op==='restore')return openDoc('restore',{project:d.project,sid:d.id});if(confirm('丢弃这份未提交草稿？')){await queue;await api('discard',{sid:d.id,project:d.project});const j=tabs.findIndex(s=>s.id===d.id);if(j>=0)tabs.splice(j,1);return update('list',{})}return}
 if(op==='lockDate')return mutation(op,e,{locked:e.locked!==true})
 if(op==='move')return editDate(e)
 if(op==='cancel_event'){if(confirm('取消日程？保留实验原件。'))return mutation(op,e);return}
 if(op==='addEvent'||op==='addTask')return addTask(op)
 if(op==='toggle'){
  if(t.done&&!(Date.parse(t.bin_until)>Date.now()))return render()
  await mutation(op,t)
  if(t.done)toast('已恢复到待办事项')
  return
 }
 if(op==='schedule')return addTask('schedule',t)
 if(op==='divide'){const title=prompt('拆出步骤的名称');if(title)return mutation(op,t,{title});return}
 if(op==='join'||op==='combine'){
  const peers=tasks.filter(x=>x!==t&&samePlan(t,x)&&active(x)&&(op==='join'?x.event&&x.event!==t.event:!x.inherited))
  if(!peers.length)throw Error('没有可合并的目标')
  return form(op==='join'?'合回日程':'合并步骤',select('other','目标步骤',peers.map(x=>[x.id,x.title+' · '+(x.due||'待排期')])),d=>mutation(op,t,d))
 }
 if(op==='rename'){let title=prompt('关键步骤名称',t.title);if(title)return mutation(op,t,{title});return}
 if(op==='up'||op==='down')return mutation('reorder',t,{by:op==='up'?-1:1})
 if(op==='retry'){let v=prompt('重新执行的样品编号（逗号分隔）');if(v)return mutation('retry',t,{samples:v.split(/[,，\s]+/).filter(Boolean)});return}
 if(op==='delete'||op==='skip')return mutation(op,t)
 if(op==='terminate'){if(confirm('终止实验安排并取消剩余待办？保留实际执行历史。'))return mutation(op,t,{eid:t.eid});return}
 if(op==='stock'){
  let x=stocks[i],k=db.catalog?currentLibrary().kind:page.slice(0,2)
  const details=!x&&k==='样本'?input('material','材料')+input('source','来源')+input('group','分组'):''
  return form(x?'库存操作 · '+x.name:'登记'+k,(x?select('op','操作',['取用','归还','盘点','报废']):fieldProject()+input('id','容器编号','','text','required')+input('product','资料编号','','text','required')+input('name','名称')+details+input('batch','批次')+input('unit','单位'))+input('quantity','数量','','number','min="0" step="any"')+input('note','说明'),d=>update('stock',{project:x?.booking||x?.p.id||d.project,line:{...d,details:details?{material:d.material,source:d.source,group:d.group}:{},kind:k,id:x?.id||d.id,op:d.op||'入库',quantity:d.quantity===''?null:Number(d.quantity)}}),'确认记账')
 }
 if(doc)return docAction(op,id,arg,el)
}
document.addEventListener('click',ev=>{let el=ev.target.closest('[data-act]');if(el){ev.preventDefault();act(el.dataset.act,el).catch(fail)}})
document.addEventListener('input',e=>{if(e.target.id==='query'){query=e.target.value;$('#results').innerHTML=results()}})
document.addEventListener('change',ev=>{if(ev.target.dataset.sample){let [i,j]=ev.target.dataset.sample.split(':'),t=tasks[i];mutation('sample',t,{sample:Object.keys(t.samples)[j],status:ev.target.value}).catch(fail)}})
document.addEventListener('dragstart',e=>{if(e.target.dataset.index)e.dataTransfer.setData('text/labfolio',e.target.dataset.index)})
document.addEventListener('dragover',e=>{if(e.target.closest('[data-day]'))e.preventDefault()})
document.addEventListener('drop',async ev=>{
 const d=ev.target.closest('[data-day]'),e=events[ev.dataTransfer.getData('text/labfolio')]
 if(!e||!d||offline||e.locked===true)return
 ev.preventDefault()
 const date=d.dataset.day
 if(date===e.date)return
 try{
  if(e.animal){
   if(e.done)return
   await resSend('move',{id:e.id,date})
  }else await mutation('move',e,{date,only:date<e.date&&!!(e.experiment||e.plan)&&!confirm('后续日程一起提前？取消则仅移动当前步骤。')})
  dt=new Date(date+'T12:00')
  render()
 }catch(err){fail(err)}
})
document.addEventListener('keydown',e=>{if(!modal.open&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();act('search').catch(fail)}if(doc&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();if(!modal.open){if(document.activeElement.dataset.prop)document.activeElement.blur();saveDoc().catch(fail)}}})
async function refresh(){
 if(modal.open||document.hidden)return
 if(doc)return checkDoc()
 let next=await api('list')
 if(JSON.stringify(next)!==JSON.stringify(db)&&!['INPUT','SELECT'].includes(document.activeElement.tagName)){db=next;render()}
}
if(offline){
 render()
 if(SNAPSHOT.bridge)connect()
}else startWorkbench().catch(fail)
