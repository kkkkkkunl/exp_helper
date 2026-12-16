/* Keep the original Markdown as the editing model. No executable plugin code. */
let view=0,checkpointTimer,queue=Promise.resolve(),writing=false,renderId=0,pics=[],photoIndex=0,photoScale=1,compare=false,liveEdit=null
const tabs=[]
function position(){
 const source=$('#source')
 if(source)return Math.round(source.scrollTop/parseFloat(getComputedStyle(source).lineHeight))
 const blocks=$$('.paper [data-lines],.paper tr[data-row],.paper [data-at]')
 const el=blocks.find(x=>x.getBoundingClientRect().bottom>130)
 return el?Number((el.dataset.lines||el.dataset.row||el.dataset.at).split(':')[0]):0
}
function returnTo(n){
 if(!n)return
 const source=$('#source')
 if(source){
  source.scrollTop=n*parseFloat(getComputedStyle(source).lineHeight)
  window.scrollTo(0,0)
 }else{
  const el=$$('.paper [data-lines],.paper tr[data-row],.paper [data-at]').reverse().find(x=>Number((x.dataset.lines||x.dataset.row||x.dataset.at).split(':')[0])<=n)
  if(el){el.scrollIntoView({block:'start'});scrollBy(0,-115)}
 }
}
function tabBar(){
 return tabs.length?'<div class="tabs">'+tabs.map((s,i)=>B(properties(s.text.split('\n')).fields.get('experiment_title')?.val||s.experiment||'新实验','tab:'+i,'doc',s===doc?'primary':'')+icon('close','closeTab:'+i,'关闭标签')).join('')+'</div>':''
}
function activate(s){
 if(scope&&s.project!==scope)scope=s.project
 doc=s;view=s.view??(s.experiment?0:1)
 close();render();scrollTo(0,0);returnTo(s.position)
}
function switchTab(i,remove){
 const s=tabs[i]
 if(remove){
  tabs.splice(i,1)
  if(s===doc)return go(page)
  return render()
 }
 leaveDoc();activate(s)
}
const modes=['阅读','实时预览编辑','源码']
function sessionArgs(s=doc){return {project:s.project,sid:s.id}}
function putDraft(s){
 const a={...sessionArgs(s),text:s.text,position:s===doc?position():s.position}
 queue=queue.catch(()=>{}).then(()=>api('draft',a))
 queue.catch(fail)
 return queue
}
function leaveDoc(){
 clearTimeout(checkpointTimer)
 if(doc){doc.position=position();doc.view=view}
 if(doc?.changed&&!doc.readonly)putDraft(doc)
 liveEdit=null
}
async function openDoc(op,a){
 leaveDoc()
 await queue.catch(()=>{})
 let s=tabs.find(x=>x.project===a.project&&((op==='restore'&&x.id===a.sid)||(op==='read'&&x.experiment===a.eid)||(op==='new'&&a.event&&x.entry.agenda_id===a.event)))
 if(!s){s=await api(op,a);tabs.push(s)}
 else if(op==='read')await api('visit',a)
 if(op==='read')db=await api('list')
 activate(s)
}
function changed(text){
 if(!doc||doc.readonly||writing)return
 doc.text=text;doc.changed=true
 const s=doc
 if($('#saveStatus'))$('#saveStatus').textContent='正在保存草稿…'
 clearTimeout(checkpointTimer)
 checkpointTimer=setTimeout(()=>putDraft(s).then(()=>{if(doc===s&&$('#saveStatus'))$('#saveStatus').textContent='已保存本机草稿'}).catch(fail),450)
}
function replaceLines(i,n,value,repaint=true){
 let lines=doc.text.split('\n');lines.splice(i,n,...(value==null?[]:value.split('\n')));changed(lines.join('\n'))
 if(repaint)renderDoc()
}
async function saveDoc(resolution={}){
 if(!doc||writing||doc.readonly)return
 clearTimeout(checkpointTimer)
 const s=doc
 const pos=position()
 writing=true;$('#content').inert=true
 try{
  await queue.catch(()=>{})
  let a={...sessionArgs(s),text:s.text,position:pos,...resolution}
  let info=await api('save',a)
  if(info.conflicts){
   const both=info.conflicts.map(([x,y],i)=>'<fieldset><legend>冲突 '+(i+1)+'</legend>'+[['local','草稿',x],['disk','原件',y]].map(([v,label,text])=>'<label><input required type="radio" name="part'+i+'" value="'+v+'">'+label+'<pre>'+esc(text)+'</pre></label>').join('')+'</fieldset>').join('')
   form(info.stale?'原件再次变化，请重新选择':'同一段有外部修改',both,
    d=>saveDoc({action:resolution.action,hash:info.hash,choices:info.conflicts.map((_,i)=>d['part'+i])}),'合并保存',true)
   return
  }
  Object.assign(s,info,{changed:false});close();db=await api('list');render();if(s===doc)returnTo(pos);if(resolution.action==='pause'&&!db.exportError){
   const remaining=tasks.filter(t=>t.eid===info.experiment&&t.p.id===s.project&&active(t))
   pop('已暂停并保存执行进度',remaining.map(t=>B(t.title+' · '+(t.due||'待排期'),'task:'+tasks.indexOf(t))).join('')||'没有待排期的阶段')
  }else toast(db.exportError?'记录已保存，摘要更新失败 · '+db.exportError:'实验记录已保存')
 }finally{writing=false;$('#content').inert=false

  }
}
async function checkDoc(){
 let s=doc
 if(!s.experiment||writing||s.readonly)return
 let result=await api('check',sessionArgs())
 if(doc!==s||!result.changed)return
 if(s.changed||s.dirty||liveEdit){$('#saveStatus').textContent='原件已更新，保存时核对差异';return}
 let updated=await api('read',{eid:s.experiment,project:s.project,background:true})
 if(doc===s&&!s.changed&&!liveEdit){let pos=position();Object.assign(s,updated);renderDoc();returnTo(pos);toast('已刷新外部修改')}
}
const propLabels={experiment_id:'实验编号',experiment_title:'实验名称',project:'课题',project_category:'小分类',sample_batch:'样品批次',completed:'已完成',completed_at:'完成时间',completed_date:'完成日期',start_date:'开始日期',tags:'标签',important:'重要',voided:'作废',record_type:'记录类型'}
function properties(lines){
 let fields=new Map(),end=lines[0]?.trim()==='---'?lines.findIndex((s,i)=>i>0&&s.trim()==='---'):-1
 if(end<0)return {fields,end:0}
 for(let i=1;i<end;i++){
  let m=lines[i].match(/^([\w\u0080-\uffff-]+):[ \t]*(.*)$/)
  if(!m)continue
  let n=i+1
  while(n<end&&/^(?:\s+|- )\S/.test(lines[n]))n++
  let val=m[2],comment=''
  let match=val.match(/^("(?:\\.|[^"\\])*"|'[^']*'|[^"'#]*?)(\s+#.*)$/)
  if(match){val=match[1];comment=match[2]}
  let complex=n>i+1||/^[\[{|>]/.test(val)
  if(complex)val=[val,...lines.slice(i+1,n)].join('\n').trim()
  else if(val.startsWith('"')){try{val=JSON.parse(val)}catch{complex=true}}
  else val=val.replace(/^'(.*)'$/,'$1').replace(/^(null|~)$/,'')
  fields.set(m[1],{i,val,type:/^(true|false)$/.test(m[2].split(' #')[0])?'checkbox':'text',comment,complex})
 }
 return {fields,end:end+1}
}
function propControl(key,fields,inline=false){
 let field=fields.get(key)||{val:'',type:'text'},v=field.val
 if(field.complex)return `<code>${esc(v)}</code><small>复杂属性，请在源码中修改</small>`
 if(key==='important'&&doc.experiment){
  return '<input type="checkbox" data-read-important aria-label="重要" '+(v==='true'?'checked ':'')+(doc.readonly||field.type!=='checkbox'?'disabled':'')+'>'
 }
 if(!view&&key==='completed'&&doc.experiment&&!doc.readonly&&field.type==='checkbox')
  return `<input type="checkbox" data-read-completion aria-label="已完成" title="标记实验执行结束，保留步骤进度" ${v==='true'?'checked':''}>`
 if(!view||doc.readonly||key==='experiment_id')return `<span>${esc(field.type==='checkbox'?(v==='true'?'是':'否'):v||'—')}</span>`
 return `<input data-prop="${esc(key)}" aria-label="${esc(propLabels[key]||key)}" type="${field.type}" value="${esc(v)}" ${field.type==='checkbox'&&v==='true'?'checked':''}>`
}
function setProp(k,val){
 const {fields,end}=properties(doc.text.split('\n')),p=fields.get(k)
 if(p?.complex)throw Error('请在源码中修改此属性')
 let raw=k+': '+JSON.stringify(val)+(p?.comment||'')
 if(p)replaceLines(p.i,1,raw)
 else if(end)replaceLines(end-1,0,raw)
 else replaceLines(0,0,'---\n'+raw+'\n---')
}
// Marked masks code and escapes before matching emphasis. Keep offsets and source intact.
marked.use({tokenizer:{emStrong(src,masked,prev){
 if(!src.startsWith('**'))return false
 const boundary=masked.replace(/\p{P}(?=\*\*\p{Script=Han})/gu,p=>'字'.repeat(p.length))
 return marked.Tokenizer.prototype.emStrong.call(this,src,boundary,prev)
}}})
function purposeHTML(raw){
 const tpl=document.createElement('template')
 tpl.innerHTML=marked.parseInline(raw)
 // Rebuild a text-only subset without attributes, links, images or editor controls.
 function clean(node){
  if(node.nodeType===3)return esc(node.data)
  if(node.nodeType!==1)return ''
  if(node.tagName==='IMG')return esc(node.getAttribute('alt')||'')
  if(node.tagName==='BR')return '\n'
  const content=Array.from(node.childNodes,clean).join('')
  const tag=node.tagName.toLowerCase()
  return ['strong','em','code','del','b','i'].includes(tag)?'<'+tag+'>'+content+'</'+tag+'>':content
 }
 return Array.from(tpl.content.childNodes,clean).join('')
}
function safeContent(raw,inline=false){
 const source=raw.replace(/(!?)\[\[([^\]\n]+)\]\]/g,(_,bang,content)=>{
  let [url,alias]=content.replace(/\\\|/g,'|').split('|')
  return bang+'['+(alias||url).replace(/[\[\]]/g,'')+'](<'+encodeURI(url).replace(/[()]/g,encodeURIComponent)+'>)'
 })
 const tpl=document.createElement('template')
 tpl.innerHTML=inline?marked.parseInline(source):marked.parse(source)
 const tags='P DIV H1 H2 H3 H4 H5 H6 EM I STRONG B DEL S SUB SUP MARK BLOCKQUOTE PRE CODE UL LI OL HR BR A IMG SPAN TABLE THEAD TBODY TR TD TH'.split(' ')
 for(let node of [...tpl.content.querySelectorAll('*')]){
  if(!tags.includes(node.tagName)){node.replaceWith(document.createTextNode(node.textContent));continue}
  let url=node.getAttribute(node.tagName==='IMG'?'src':'href')||'',alt=node.getAttribute('alt'),style=node.getAttribute('style')||''
  for(let at of [...node.attributes])node.removeAttribute(at.name)
  for(let m of style.matchAll(/(?:^|;)\s*(color|background-color)\s*:\s*(#[a-f\d]{3,8}|[a-z]+|rgba?\([\d., %]+\))\s*(?=;|$)/gi))node.style.setProperty(m[1],m[2])
  if(node.tagName==='IMG'){
   let ix=pics.push({url,alt})-1
   node.alt=alt||url;node.dataset.pic=ix;node.dataset.act='photo:'+ix
  }else if(node.tagName==='A'){
   if(/^https?:\/\//i.test(url)){node.href=url;node.target='_blank';node.rel='noopener noreferrer'}
   else{node.dataset.act='file';node.dataset.ref=url;node.setAttribute('tabindex','0');node.title=url}
  }else if(node.tagName==='CODE'&&node.parentElement?.tagName!=='PRE'){
   let text=node.textContent,inp=text.match(/^INPUT\[(?:text|date):([\w-]+)\]$/)
   if(inp)node.outerHTML=propControl(inp[1],properties(doc.text.split('\n')).fields,true)
   else if(/^INPUT\[suggester\(optionQuery\("20_Projects\/00_Project_Index"\).*:project\]$/.test(text))node.outerHTML=choiceField('project')
  }
 }
 return tpl.innerHTML
}
function choiceField(k){
 let {fields}=properties(doc.text.split('\n')),v=fields.get(k)?.val||'',pr=fields.get('project')?.val
 if(!view||doc.readonly)return esc(v||'—')
 if(k==='project_category'&&!pr)return '<small>请先选择课题</small>'
 let folder=k==='project'?'20_Projects/00_Project_Index':'20_Projects/'+pr+'/01_Categories'
 return `<select data-prop="${k}" data-folder="${esc(folder)}">${options([v],v)}</select>`
}
function cells(line){
 let pos=[],code=false,wiki=0
 for(let i=0;i<line.length;i++){
  if(line[i]==='\\'){i++;continue}
  if(line[i]==='`')code=!code
  if(!code&&line.slice(i,i+2)==='[[')wiki++
  if(!code&&line.slice(i,i+2)===']]')wiki=Math.max(0,wiki-1)
  if(line[i]==='|'&&!code&&!wiki)pos.push(i)
 }
 if(!line.trimStart().startsWith('|'))pos.unshift(-1)
 if(!line.trimEnd().endsWith('|'))pos.push(line.length)
 return pos.slice(1).map((b,j)=>({start:pos[j]+1,end:b,raw:line.slice(pos[j]+1,b)}))
}
const isHead=(lines,i)=>lines[i]?.includes('|')&&/^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*$/.test(lines[i+1]||'')
function tableEnd(lines,i){
 let j=i+2
 while(j<lines.length&&lines[j].includes('|')&&!isHead(lines,j)&&!lines[j].trim().startsWith('<!--'))j++
 return j
}
function mdTable(lines,i,end){
 let edit=view===1&&!doc.readonly
 let controls=B('冻结首列','freeze:'+i)+B('排序 ↑↓','sort:'+i)+`<select data-column="${i}">${options(cells(lines[i]).map((c,j)=>[String(j),c.raw.trim()||'列 '+(j+1)]))}</select><input data-filter="${i}" placeholder="筛选表格">`
 if(edit)controls+=B('加行','addRow:'+i)+B('加列','addCol:'+i)+B('删行','delRow:'+i)+B('删列','delCol:'+i)
 let html=`<div class="tools">${controls}</div><div class="tablewrap"><table id="t${i}">`
 for(let j=i;j<end;j++){
  if(j===i+1)continue
  let tag=j===i?'th':'td'
  html+=(j===i?'<thead>':'')+`<tr data-row="${j}">`+cells(lines[j]).map((c,k)=>{
   let text=c.raw.trim()
   return `<${tag} data-cell="${i}:${j}:${k}" ${edit?'tabindex="0" title="双击编辑，或粘贴 Excel 数据"':''}>${safeContent(text,true)}</${tag}>`
  }).join('')+'</tr>'+(j===i?'</thead><tbody>':'')
 }
 return html+'</tbody></table></div>'
}
function changeCell(cell,text){
 let [i,j,k]=cell.dataset.cell.split(':').map(Number),ls=doc.text.split('\n'),end=tableEnd(ls,i)
 let data=text.replace(/\r/g,'').replace(/\n$/,'').split('\n').map(row=>row.split('\t'))
 let width=cells(ls[i]).length
 if(j===i&&data.length>1)throw Error('请从表格正文开始粘贴多行')
 if(data.some(row=>k+row.length>width))throw Error('列数不足，请先加列')
 data.forEach((row,n)=>{
  if(j+n>=end){ls.splice(end,0,'|'+'  |'.repeat(width));end++}
  let line=ls[j+n],cols=cells(line)
  if(cols.length!==width)throw Error('表格列数不齐，请在源码中核对')
  for(let m=row.length-1;m>=0;m--){
   let c=cols[k+m],v=row[m].replace(/(?<!\\)\|/g,'\\|')
   if(v===c.raw.trim())continue
   let fmt=c.raw.match(/^(\s*)(.*?)(\s*)$/)
   line=line.slice(0,c.start)+fmt[1]+v+fmt[3]+line.slice(c.end)
  }
  ls[j+n]=line
 })
 changed(ls.join('\n'));renderDoc()
}
function tableAction(op,i){
 const table=$('#t'+i),col=Number($('[data-column="'+i+'"]').value)
 if(op==='freeze')return table.classList.toggle('frozen')
 if(op==='sort'){
  let sign=table.dataset.sign==='1'?-1:1
  table.dataset.sign=sign
  let body=table.tBodies[0]
  Array.from(body.rows).sort((a,b)=>sign*(a.cells[col]?.textContent||'').localeCompare(b.cells[col]?.textContent||'','zh-CN',{numeric:true})).forEach(r=>body.append(r))
  return
 }
 let ls=doc.text.split('\n'),end=tableEnd(ls,i),w=cells(ls[i]).length
 if(op==='addRow')ls.splice(end,0,'|'+'  |'.repeat(w))
 if(op==='delRow'){
  let r=Number(prompt('删除第几行数据？按源码顺序，从 1 开始',String(end-i-2)))
  if(!Number.isInteger(r)||r<1||r>end-i-2)return
  ls.splice(i+1+r,1)
 }
 if(op==='addCol'||op==='delCol'){
  if(op==='delCol'&&(w<=1||!confirm('删除选中列及其内容？')))return
  for(let j=i;j<end;j++){
   let data=cells(ls[j]).map(c=>c.raw)
   if(data.length!==w)throw Error('列数不齐，请在源码中编辑')
   if(op==='addCol')data.push(j===i?' 新列 ':j===i+1?'---':'  ')
   else data.splice(col,1)
   ls[j]='|'+data.join('|')+'|'
  }
 }
 changed(ls.join('\n'));renderDoc()
}
function block(kind,raw,i){
 if(kind==='sheet'){
  let ref=raw.match(/^filename:\s*["']?(.+?\.xlsx)["']?\s*$/im)?.[1]
  if(ref)return `<section class="card"><div class="line"><b>${esc(ref)}</b>${B('用 Excel 编辑','excel:'+i)}</div><div class="tablewrap" data-workbook="${esc(ref)}" data-i="${i}">读取预览…</div>${B('刷新预览','reloadSheet:'+i,'refresh','ghost')}</section>`
 }
 if(kind==='meta-bind-js-view'&&raw.includes('{project} as project')&&raw.includes('01_Categories'))return choiceField('project_category')
 if(kind==='meta-bind-button'&&/bindTarget:\s*completed\b/.test(raw)&&raw.includes('completed_date'))return B('标记实验完成','legacyDone')
 if(kind==='calc-js'||kind==='calc'){
  const saved=raw.match(/(?:^|\n|\s)(?:result|output|结果)\s*[:=]\s*([^\n]*?)(?:\s*-->|\n|$)/i)
  return '<details><summary>MarkCalc · '+(saved?.[1]?'历史结果 '+esc(saved[1]):'无已保存结果')+' · 来源 '+esc(kind)+' 第 '+(i+1)+' 行</summary><pre>'+esc(raw)+'</pre></details>'
 }
 return `<details><summary>${esc(kind||'源代码')} · 已保留原文，请在源码中编辑</summary><pre>${esc(raw)}</pre></details>`
}
function renderDoc(){
 liveEdit=null;pics=[];const gen=++renderId
 const ls=doc.text.split('\n'),{fields,end}=properties(ls)
 const title=fields.get('experiment_title')?.val||doc.experiment||'新实验'
 let content=''
 if(view===2)content=`<textarea id="source" spellcheck="false" ${doc.readonly?'readonly':''}>${esc(doc.text)}</textarea>`
 else{
  if(fields.size)content=`<details class="props" open><summary>属性</summary>${Array.from(fields.keys()).map(k=>`<div class="prop"><span>${esc(propLabels[k]||k)}</span>${propControl(k,fields)}</div>`).join('')}</details>`
  for(let i=end;i<ls.length;){
   let fence=ls[i].match(/^\s*(```+|~~~+)(.*)$/)
   if(fence){
    let j=i+1;while(j<ls.length&&!ls[j].trim().startsWith(fence[1]))j++
    content+='<div data-at="'+i+'">'+block(fence[2].trim(),ls.slice(i+1,j).join('\n'),i)+'</div>'
    i=j+1;continue
   }
   if(isHead(ls,i)){let j=tableEnd(ls,i);content+=mdTable(ls,i,j);i=j;continue}
   if(/^\s*<!--/.test(ls[i])){
    let j=i;while(j<ls.length&&!ls[j].includes('-->'))j++
    let text=ls.slice(i,j+1).join('\n')
    if(text.includes('calc:'))content+=block('calc',text,i)
    else if(view===1)content+=block('注释',text,i)
    i=j+1;continue
   }
   if(!ls[i].trim()){i++;continue}
   let j=i+1
   if(!/^#/.test(ls[i]))while(j<ls.length&&ls[j].trim()&&!/^\s*(#|```|~~~|<!--)/.test(ls[j])&&!isHead(ls,j))j++
   content+=`<div class="live" data-lines="${i}:${j-i}">${safeContent(ls.slice(i,j).join('\n'))}</div>`
   i=j
  }
  if(view===1&&!doc.readonly)content+=`<div class="tools">${B('添加段落','addText','plus')+B('插入表格','addTable','plus')+B('插入旧模板','insertTemplate','doc')+B('插入附件链接','insertLink','folder')}</div>`
 }
 $('#content').innerHTML=tabBar()+`<div class="heading doc-head"><div class="row">${icon('back','backDoc','返回')}<h2 class="clip">${esc(title)}</h2>${tag(db.projects.find(p=>p.id===doc.project)?.name||'')}</div><div class="row wrap">${view===2&&doc.experiment?'<label>'+propControl('important',fields)+' 重要</label>':''}${segment(modes,modes[view],'view')}${doc.readonly?'':B('暂停','pause')+B('提交最终结果','final_results')+B('保存','save','','primary')}</div></div>
 <div class="line" style="margin-bottom:12px"><small id="saveStatus">${esc(doc.readonly||((doc.dirty||doc.changed)?'编辑草稿':view===1?'点击段落编辑，双击单元格填写 · '+(db.macOS?'⌘S':'Ctrl+S')+' 保存':'已载入 · '+(doc.experiment||'尚未正式保存')))}</small><div class="row">${doc.experiment?B('关键步骤','docTasks','task','ghost')+B('原件','original','folder','ghost'):''}</div></div><article class="paper card">${content}</article>`
 if(view===2)$('#source').oninput=e=>changed(e.target.value)
 if(doc.experiment){
  const ref={project:doc.project,eid:doc.experiment}
  const files=document.createElement('details')
  $('.paper').append(files)
  files.innerHTML='<summary>已登记附件</summary>'
  files.ontoggle=async()=>{
   if(!files.open)return
   try{
    const list=await api('recordFiles',ref)
    files.innerHTML='<summary>已登记附件</summary>'+list.map(([id,name,mode],i)=>
     '<div class="row">'+esc(name+' · '+mode)+'<button data-choose="'+i+'">选择打开程序</button><button data-folder-index="'+i+'">打开所在文件夹</button></div>').join('')
    files.onclick=e=>{
     const {choose,folderIndex}=e.target.dataset
     if(choose===undefined&&folderIndex===undefined)return
     api('recordFiles',{...ref,id:list[choose??folderIndex][0],operation:choose===undefined?'folder':'choose'}).catch(fail)
    }
   }catch(error){fail(error)}
  }
 }
 for(let img of $$('[data-pic]')){
  let pic=pics[img.dataset.pic]
  api('image',{...sessionArgs(),ref:pic.url}).then(src=>{if(renderId===gen){img.src=src;pic.src=src}}).catch(e=>{img.alt=e.message+' · '+pic.alt;img.dataset.act='file';img.dataset.ref=pic.url})
 }
 for(let el of $$('[data-folder]'))api('options',{...sessionArgs(),folder:el.dataset.folder}).then(values=>{
  const prior=el.value
  el.innerHTML=options([...new Set(['',prior,...values])],prior)
  if(el.dataset.prop==='project_category'&&prior&&!values.includes(prior)){
   const note=document.createElement('small')
   note.className='warn';note.textContent='原分类不在当前课题中，请重新选择'
   el.after(note)
  }
 }).catch(fail)
 for(let el of $$('[data-workbook]'))loadSheet(el)
}
async function loadSheet(el){
 try{
  let data=await api('sheet',{...sessionArgs(),ref:el.dataset.workbook})
  el.innerHTML='<table>'+data.map(row=>'<tr>'+row.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</table><small>首张表 · 最多预览 500 行</small>'
 }catch(e){el.textContent=e.message}
}
function viewer(){
 let pic=pics[photoIndex],next=pics[(photoIndex+1)%pics.length]
 const image=p=>`<img src="${esc(p.src||'')}" alt="${esc(p.alt)}" style="width:${photoScale*(compare?48:100)}%">`
 pop(pic.alt||'图片',`<div class="viewer">${image(pic)}${compare?image(next):''}</div><div class="tools">${B('上一张','photoPrev')+B('下一张','photoNext')+B('放大','zoomIn')+B('缩小','zoomOut')+B('全屏','fullscreen')+(pics.length>1?B('并排对比','compare'):'')+B('打开原件','imageFile')+(doc.readonly?'':B('添加图注','caption'))}</div>`,true)
}
async function docAction(op,id,arg,el){
 let i=Number(id),r=rows.find(r=>r.eid===doc.experiment&&r.p.id===doc.project)
 if(op==='backDoc'){go(page);await queue;db=await api('list');return render()}
 if(op==='view'){let n=position();view=i;renderDoc();return returnTo(n)}
 if(op==='pause'||op==='final_results'){
  if(confirm(op==='pause'?'保存当前记录并暂停，随后核对剩余排期？':'提交当前最终结果？'))return saveDoc({action:op})
  return
 }
 if(op==='save')return saveDoc()
 if(op==='original')return act('path:'+rows.indexOf(r))
 if(op==='docTasks')return addTask('addTask',null,r)
 if(op==='file'||op==='imageFile')return api('file',{...sessionArgs(),ref:op==='file'?el.dataset.ref:pics[photoIndex].url})
 if(op==='excel'||op==='reloadSheet'){
  let sheet=$('[data-workbook][data-i="'+id+'"]')
  if(op==='excel')return api('file',{...sessionArgs(),ref:sheet.dataset.workbook,mode:'Excel'})
  return loadSheet(sheet)
 }
 if(op==='legacyDone'&&!doc.readonly){
  const {fields}=properties(doc.text.split('\n'))
  if(fields.get('completed')?.val==='true')return toast('实验已完成')
  setProp('completed',true)
  if(fields.has('completed_date')||!fields.has('completed_at'))setProp('completed_date',today())
  renderDoc()
  return toast('已更新草稿，'+(db.macOS?'⌘S':'Ctrl+S')+' 正式保存')
 }
 if(['freeze','sort','addRow','delRow','addCol','delCol'].includes(op))return tableAction(op,i)
 if(op==='photo'){photoIndex=i;photoScale=1;compare=false;return viewer()}
 if(op==='photoPrev'||op==='photoNext'){photoIndex=(photoIndex+pics.length+(op==='photoPrev'?-1:1))%pics.length;return viewer()}
 if(op==='compare'){compare=!compare;return viewer()}
 if(op==='fullscreen')return document.fullscreenElement?document.exitFullscreen():modal.requestFullscreen()
 if(op==='zoomIn'||op==='zoomOut'){photoScale=Math.max(.25,Math.min(5,photoScale+(op==='zoomIn'?.25:-.25)));return viewer()}
 if(op==='caption'){
  let text=prompt('图注'),idx=doc.text.split('\n').findIndex(l=>l.includes(decodeURI(pics[photoIndex].url)))
  if(text&&idx>=0){close();replaceLines(idx+1,0,'\n*'+text+'*\n')}
  return
 }
 if(op==='insertTemplate'){
  const s=doc,file=document.createElement('input')
  file.type='file';file.accept='.md'
  file.onchange=async()=>{
   const raw=await file.files[0].text()
   if(doc!==s||writing||doc.readonly)return
   const ls=doc.text.split('\n'),head=properties(ls)
   const resolved=raw.replace(/\{\{(title|time|date(?::YYYY-MM-DD)?)\}\}/g,(_,key)=>
    key==='title'?'实验记录':key==='time'?new Date().toTimeString().slice(0,5):today()).replace(/\r\n/g,'\n')
   const lines=resolved.split('\n'),template=properties(lines)
   if(template.end&&head.end){
    const fields=[...template.fields],extra=[]
    for(const [j,[key,f]] of fields.entries()){
     if(!head.fields.has(key))extra.push(...lines.slice(f.i,fields[j+1]?.[1].i??template.end-1))
    }
    ls.splice(head.end-1,0,...extra)
   }
   changed(ls.join('\n')+'\n'+lines.slice(head.end?template.end:0).join('\n')+'\n')
   renderDoc()
  }
  file.click();return
 }
 if(['addText','addTable','insertLink'].includes(op)){
  let extra=op==='addTable'?'| 项目 | 内容 |\n|---|---|\n|  |  |':op==='insertLink'?prompt('已存在的项目内附件路径'):prompt('段落内容')
  if(extra){if(op==='insertLink')extra='[['+extra+']]';changed(doc.text+'\n\n'+extra+'\n');renderDoc();scrollTo(0,document.body.scrollHeight)}
 }
}
document.addEventListener('input',e=>{
 if(e.target.dataset.filter){
  let q=e.target.value.toLowerCase()
  for(let row of $('#t'+e.target.dataset.filter).tBodies[0].rows)row.hidden=!row.textContent.toLowerCase().includes(q)
 }
})
document.addEventListener('change',async e=>{
 const important=e.target.hasAttribute('data-read-important')
 if(important||e.target.hasAttribute('data-read-completion')){
  const src=$('#source'), selection=src&&[src.selectionStart,src.selectionEnd], y=scrollY
  const s=doc,pos=position(),value=e.target.checked
  if(writing||!s)return
  writing=true;$('#content').inert=true;clearTimeout(checkpointTimer)
  try{
   await queue
   Object.assign(s,await api(important?'readImportant':'readCompletion',{...sessionArgs(s),text:s.text,value}))
   db=await api('list')
   if(doc===s){
    render();returnTo(pos);scrollTo(0,y)
    if(selection)$('#source').setSelectionRange(...selection)
   }
   toast(important?(value?'已标为重要':'已取消重要'):value?'实验已完成':'实验已恢复进行中')
  }catch(err){e.target.checked=!value;fail(err)}
  finally{writing=false;$('#content').inert=false
   if(doc===s)(selection?$('#source'):$(important?'[data-read-important]':'[data-read-completion]'))?.focus({preventScroll:true})
  }
  return
 }
 if(e.target.dataset.prop)try{setProp(e.target.dataset.prop,e.target.type==='checkbox'?e.target.checked:e.target.value)}catch(err){fail(err)}
})
document.addEventListener('click',e=>{
 if(!doc||doc.readonly||view!==1||e.target.closest('input,button,select,textarea,a,img'))return
 const el=e.target.closest('[data-lines]')
 if(!el||liveEdit)return
 const [start,n]=el.dataset.lines.split(':').map(Number),ls=doc.text.split('\n')
 let area=document.createElement('textarea')
 area.value=ls.slice(start,start+n).join('\n');area.className='editblock';area.rows=Math.max(2,n+1)
 const update=()=>changed([...ls.slice(0,start),area.value,...ls.slice(start+n)].join('\n'))
 area.oninput=update;area.onblur=()=>{if(liveEdit===area){liveEdit=null;setTimeout(()=>{if(area.isConnected&&!liveEdit)renderDoc()},160)}}
 el.replaceChildren(area);liveEdit=area;area.focus()
})
document.addEventListener('dblclick',e=>{
 let td=e.target.closest('[data-cell]')
 if(!td||view!==1||doc.readonly)return
 let [,j,k]=td.dataset.cell.split(':').map(Number)
 const v=prompt('单元格内容',cells(doc.text.split('\n')[j])[k].raw.trim())
 if(v!==null)try{changeCell(td,v)}catch(error){fail(error)}
})
document.addEventListener('paste',e=>{
 let td=e.target.closest('[data-cell]')
 if(!td||view!==1||doc.readonly)return
 e.preventDefault()
 try{changeCell(td,e.clipboardData.getData('text/plain'))}catch(error){fail(error)}
})
