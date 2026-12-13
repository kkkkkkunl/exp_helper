// Project template library. No writes until a specific save or publish action.
;(()=>{
 const label={method:'方法模板',layout:'记录模板',pair:'关联草稿'}
 const ref=x=>x&&({name:x.name,version:x.version})
 const title=x=>x?x.name+' · v'+x.version:'通用记录模板'
 const button=(action,text)=>'<button type="button" data-template="'+action+'">'+esc(text)+'</button>'
 const optionsFor=list=>list.map((x,i)=>'<option value="'+i+'">'+esc(title(x))+'</option>').join('')
 const call=(project,action,data={})=>api('templates',{project,action,...data})
 function show(titleText,body,handlers){
  pop(titleText,'<div class="form" id="templateBody">'+body+'<p role="alert"></p></div>',true)
  const root=modal.querySelector('#templateBody')
  root.onclick=async e=>{
   const b=e.target.closest('[data-template]')
   if(!b)return
   b.disabled=true
   try{await handlers[b.dataset.template](root)}
   catch(err){root.querySelector('[role=alert]').textContent=err.message}
   finally{b.disabled=false}
  }
  return root
 }
 window.templatePage=()=>head('模板中心','')+projects.map(p=>'<section class="card"><h3>'+esc(p.name)+'</h3><div class="row">'+
 ['method','layout'].map(k=>B(label[k],'templates:'+db.projects.indexOf(p)+':'+k)).join('')+'</div><p>按用途管理自定义模板、草稿、已发布版本和默认配对。</p></section>').join('')
 function download(data){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
  a.download=data.name+'.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 window.templateLibrary=async(project,kind)=>{
  const lib=await call(project,'list'), methods=kind==='method'
  const list=methods?lib.methods:lib.records
  const edit=x=>editor(project,x,lib)
  const handlers={create:()=>edit({name:'',kind,[kind]:methods?'':lib.blank}),
   import:async root=>{
    const f=root.querySelector('input').files[0]
    if(!f)throw Error('请选择 Markdown 或 JSON 文件')
    const text=await f.text(), data=/\.json$/i.test(f.name)?JSON.parse(text):{[kind]:text}
    if(typeof data[kind]!=='string')throw Error('文件用途与当前入口不符')
    edit({kind,name:data.name||f.name,[kind]:data[kind],format:data.format,source:f.name+' '+(data.source||''),imported:true})
   }}
  let html=button('create','新建'+label[kind])+'<input type="file" accept=".md,.txt,.json">'+button('import','导入并审阅')
  html+='<h3>已发布版本</h3>'+lib.errors.map(esc).join(' · ')
  list.forEach((x,i)=>{
   const data={kind,name:x.name,[kind]:x[kind],source:x.source,format:x.format,imported:x.imported,
    [methods?'expected_version':'expected_layout_version']:x.version,expected_revision:x.revision||0}
   handlers['edit'+i]=()=>edit(data)
   handlers['copy'+i]=()=>edit({...data,name:x.name+' 副本',expected_version:undefined,expected_layout_version:undefined,expected_revision:undefined})
   handlers['export'+i]=()=>download(data)
   handlers['pair'+i]=()=>pairing(project,x,lib)
   html+='<div class="item"><div class="grow">'+esc(title(x))+(methods?'<br>默认表 · '+esc(title(x.default)):'')+'</div>'+
    button('edit'+i,'查看 / 编辑')+button('copy'+i,'复制')+button('export'+i,'导出')+(methods?button('pair'+i,'选表 / 使用'):'')+'</div>'
  })
  html+='<h3>草稿</h3>'
  lib.drafts.forEach((x,i)=>{
   if(!Object.hasOwn(x,kind))return
   handlers['draft'+i]=()=>edit({...x,kind:x.kind||'pair'})
   html+=button('draft'+i,x.name+' · '+label[x.kind||'pair'])
  })
  show(label[kind],html,handlers)
 }
 function pairing(project,x,lib){
  const history=lib.history.filter(h=>h.method.name===x.name&&h.method.version===x.version)
  const records=lib.records, current=records.findIndex(y=>y.name===x.default?.name&&y.version===x.default?.version)
  let pair, seq=0
  const root=show(title(x),'<p>当前默认表 · '+esc(title(x.default))+'</p><select id="target"><option value="-1">通用记录模板</option>'+optionsFor(records)+'</select>'+
   '<div id="diff"></div>'+button('bind','修改默认配对')+button('use','仅本次使用并新建')+
   '<details><summary>关联历史</summary>'+history.map(h=>'<p>'+esc(h.time+' '+title(h.previous)+' → '+title(h.target))+'</p>').join('')+'</details>',{
    bind:async()=>{if(!pair?.token)throw Error('请先选定已发布表并核对差异')
     await call(project,'bind',{pair});await window.templateLibrary(project,'method')},
    use:async()=>{
     if(!pair)throw Error('请等待字段检查完成')
     const field_actions=Object.fromEntries([...root.querySelectorAll('[data-field]')].map(el=>[el.dataset.field,el.value]))
     await openDoc('new',{project,template:x.name,template_version:x.version,record_ref:pair.target,field_actions,generic_record:!pair.target})
     close()
    }
   })
  const select=root.querySelector('#target'), diff=root.querySelector('#diff')
  if(current<0&&x.default){
   select.add(new Option('默认表失效，请明确选择其他表','unavailable'))
   select.value='unavailable'
  }else select.value=String(current)
  async function update(){
   const number=++seq,target=ref(records[select.value])||null
   pair=null
   if(select.value==='unavailable'){diff.textContent='请恢复原版本或明确选择其他表。';return}
   diff.textContent='正在核对字段…'
   const request={method:ref(x),target}
   const report=target?await call(project,'compare',{pair:request}):{missing:x.fields,matched:[],columns:[],previous_columns:[]}
   if(number!==seq)return
   pair={...request,token:report.token}
   diff.innerHTML='<p>'+esc(title(x.default)+' → '+title(target))+'。修改默认仅影响该方法版本以后新建的实验。</p><p>原栏目 · '+esc(report.previous_columns.join('、'))+'<br>目标栏目 · '+esc(report.columns.join('、'))+'<br>自动匹配 · '+esc(report.matched.join('、'))+'</p>'+
    report.missing.map(f=>'<label>'+esc(f)+'<select data-field="'+esc(f)+'"><option value="ignore">本次忽略</option><option value="add">补充空栏目</option>'+report.columns.map(c=>'<option value="map:'+esc(c)+'">映射到 '+esc(c)+'</option>').join('')+'</select></label>').join('')
  }
  select.onchange=()=>update().catch(e=>diff.textContent=e.message)
  select.onchange()
 }

 function editor(project,data,lib){
  const kinds=data.kind==='pair'?['method','layout']:[data.kind]
  const body='<label>模板名称<input id="tn" value="'+esc(data.name)+'"></label><label>来源<input id="ts" value="'+esc(data.source)+'"></label>'+
   kinds.map(k=>'<section><h3>'+label[k]+'</h3><textarea style="width:100%" rows="10" id="src'+k+'">'+esc(data[k])+'</textarea>'+
   button('visual'+k,'可视化编辑')+button('source'+k,'源码')+'<div id="visual'+k+'" hidden></div>'+
   '<select id="versions'+k+'">'+optionsFor(k==='method'?lib.methods:lib.records)+'</select>'+button('compare'+k,'对比版本')+'<pre style="white-space:pre-wrap" id="diff'+k+'"></pre></section>').join('')+
   (kinds.length===2?'<label>保留范围<select id="keep"><option value="pair">两份草稿默认关联</option><option value="method">仅方法</option><option value="layout">仅记录表</option></select></label>':'')+
   '<details><summary>来源冲突和缺项审阅清单 · JSON</summary><textarea id="issues">'+esc(JSON.stringify(data.review?.issues||[]))+'</textarea></details>'+
   button('save','保存草稿')+button('export','导出候选')+button('review','校验发布条件')+'<div id="report"></div>'
  const get=id=>root.querySelector('#'+id)
  function collectCandidate(){
   const kind=get('keep')?.value||data.kind
   const result={...data,kind,name:get('tn').value.trim(),source:get('ts').value.trim(),review:{issues:JSON.parse(get('issues').value)}}
   for(const k of kinds){
    if(kind===k||kind==='pair')result[k]=get('src'+k).value
    else delete result[k]
   }
   return result
  }
  let reviewed,report
  const handlers={
   save:async()=>{const candidate=collectCandidate();await call(project,'draft',{candidate});await window.templateLibrary(project,candidate.kind==='layout'?'layout':'method')},
   export:()=>download(collectCandidate()),
   review:async()=>{
    const candidate=collectCandidate()
    const result=await call(project,'review',{candidate})
    reviewed=JSON.stringify(candidate);report=result
    get('report').innerHTML=result.blockers.map(i=>'<p>'+esc(i.location+' '+i.description)+'</p>').join('')+
     result.confirmable.map(i=>'<label><input type="checkbox" value="'+esc(i.id)+'">'+esc(i.location+' '+i.description)+'</label>').join('')+
     (result.blockers.length?'':button('publish','确认来源和空白栏目并发布'))
   },
   publish:async()=>{
    const candidate=collectCandidate()
    if(JSON.stringify(candidate)!==reviewed)throw Error('候选已变化，请重新校验')
    candidate.review.confirmation={candidate_hash:report.candidate_hash,accepted:[...get('report').querySelectorAll('input:checked')].map(el=>el.value)}
    await call(project,'publish',{candidate})
    db=await api('list')
    collect()
    await window.templateLibrary(project,candidate.kind==='layout'?'layout':'method')
   }
  }
  const root=show(label[data.kind],body,handlers)
  for(const k of kinds){
   const src=get('src'+k), visual=get('visual'+k)
   handlers['source'+k]=()=>{visual.hidden=true;src.hidden=false}
   handlers['visual'+k]=()=>{
    src.hidden=true;visual.hidden=false
    const lines=src.value.split('\n')
    visual.replaceChildren()
    lines.forEach((line,i)=>{
     const row=document.createElement('div')
     row.className='row'
     const table=/^\|.*\|\s*$/.test(line)
     const cells=table?line.split('|'):[line]
     cells.forEach((value,j)=>{
      if(table&&(j===0||j===cells.length-1))return
      const input=document.createElement('input')
      input.value=value;input.style.minWidth='0';input.className='grow'
      input.setAttribute('aria-label','行 '+(i+1)+' 栏 '+(j+1))
      input.oninput=()=>{cells[j]=input.value;lines[i]=cells.join('|');src.value=lines.join('\n')}
      row.append(input)
     })
     visual.append(row)
    })
   }
   handlers['compare'+k]=()=>{
    const previous=(k==='method'?lib.methods:lib.records)[get('versions'+k).value]
    if(!previous)throw Error('当前没有可对比版本')
    const before=previous[k].split('\n'),after=src.value.split('\n')
    get('diff'+k).textContent=Array.from({length:Math.max(before.length,after.length)},(_,i)=>before[i]===after[i]?'':(i+1)+' − '+(before[i]??'')+'\n   + '+(after[i]??'')+'\n').join('')||'内容一致'
   }
  }
 }
 window.openTemplateDraft=async(project,{method,layout,name,source})=>{
  const lib=await call(project,'list')
  const origin=/(?:^|\n)来源：([^\n]+)\s*$/
  source=source||origin.exec(layout||method||'')?.[1]||name
  if(method)method=method.replace(origin,'').trimEnd()
  if(layout){
   layout=layout.replace(origin,'').trimEnd()
   // Only column headings cross from a source table into an empty record.
   const lines=layout.split(/\r?\n/), tables=[]
   for(let i=1;i<lines.length;i++){
    if(/^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-*:?\s*$/.test(lines[i])&&lines[i-1].includes('|'))
     tables.push(lines[i-1]+'\n'+lines[i])
   }
   if(!tables.length){
    const first=lines.find(line=>/[,|\t]/.test(line))
    if(first){
     const cells=first.replace(/^\||\|$/g,'').split(/[,|\t]/)
     tables.push('| '+cells.join(' | ')+' |\n|'+' --- |'.repeat(cells.length))
    }
   }
   if(!tables.length)throw Error('未识别到空白表头，请核对材料中的记录栏目')
   layout=lib.blank.replace('{{结果}}',()=> '{{结果}}\n\n'+tables.join('\n\n'))
  }
  editor(project,{name,source:source||name,method,layout,imported:true,kind:method&&layout?'pair':method?'method':'layout'},lib)
 }
})()

