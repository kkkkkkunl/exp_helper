/* All selections round-trip through the local planner before authorization. */
const pretty=v=>'<pre>'+esc(typeof v==='string'?v:JSON.stringify(v,null,2))+'</pre>'
const timing=v=>v?.date?v.date+' '+slot(v):'未安排'
const fraction=v=>v.fraction+'（'+v.percent+'%）'
const basis=b=>b?({instruction:'当前指令',context:'方案与对话',history:'同方法历史',inference:'AI 推断'}[b.source]||'核对来源')+' · '+b.reason:''
function planMarkup(packet,button,project){
 const {view:v,request:r,differences}=packet
 const action=(name,primary=false)=>button(name,'decide:'+name,primary?'primary':'')
 const cancel=action('取消')
 if(packet.intent)return '<b>核对操作范围</b>'+pretty(packet.intent)+action('确认',true)+cancel
 if(v.status==='identify'){
  return '<b>请核对归属</b>'+v.candidates.map((c,i)=>{
   const title=c.eid?project.rows.find(x=>x.eid===c.eid)?.title:project.events.find(x=>x.id===c.plan)?.title
   return button(esc((title||'')+' · '+(c.eid||c.plan)),'identify:'+i)
  }).join('')+cancel
 }
 const step=k=>v.steps.find(x=>x.id===k)?.title||k
 const check=(name,label,on=false)=>`<label><input type="checkbox" name="${name}" ${on?'checked':''}> ${esc(label)}</label>`
 const rows=v.rows.map((x,i)=>{
  const enabled=x.ref&&!x.review&&(x.link||x.reason!=='保留原安排')
  const choose=x.matches?select('link'+i,'关联日程',[['','暂缓'],['new','另建'],...x.matches.map(m=>[m.id,[m.title,m.experiment||m.plan,m.samples.join('、'),timing(m.time)].filter(Boolean).join(' · ')])]):
    enabled?check('row'+i,[x.manual?'允许移动手工安排':'采用',x.late?'允许逾期':'',x.alternate?'接受替代':''].filter(Boolean).join(' · '),x.selected):''
  return `<tr><td>${esc(x.title)}<br>${esc(x.scope?.join('、'))}</td><td>${esc(timing(x.original))}<br>${esc(timing(x.proposed))}</td>
   <td>${esc([x.review,x.reason,x.risk,x.verify?.length?'前置待核实 · '+x.verify.map(step).join('、'):'',basis(x.basis)].filter(Boolean).join(' · '))}</td><td>${choose}</td></tr>`
 }).join('')
 const suggestions=v.suggestions.map((x,i)=>`<div class="item"><div class="grow">${esc(x.title)}<br><small>${esc(basis(x.basis))}</small></div>${x.attached_to?'并入 '+esc(step(x.attached_to)):check('suggest'+i,'采纳',x.selected||x.decision==='review')+select('pref'+i,'未采纳时',[['reject','本实验不再建议'],['skip','仅本次跳过'],['long','本项目同方法不再建议']],x.decision)}</div>`).join('')
 const detail=(title,body,open=false)=>`<details ${open?'open':''}><summary>${esc(title)}</summary>${body}</details>`
 const kind={complete:'完成报告',partial:'部分进度',plan:'计划意图',change:'调整方案',delay:'延期',backfill:'补录',value:'补充数值',resume:'续接'}
 const deltas=v.rows.filter(x=>x.selected||x.risk||x.review||x.manual).map(x=>x.title+' · '+(x.selected?timing(x.proposed):x.review||x.risk||'待授权'))
 return (differences?'<b class="warn">内容已变化，需重新确认</b>'+pretty(differences):'')+
 `<h2>下一步　${esc(v.next?.title||'核对剩余事项')}</h2><p>${esc(v.next?timing(v.next.proposed):'')}　${esc(v.coverage)} · ${esc(v.timezone)}</p>
 <p>${esc(kind[v.kind])} · ${esc(v.owner)}<br>${esc([v.actual_date,v.fact||r.raw_input].filter(Boolean).join(' '))}</p>
 <b>${fraction(v.before)} → ${fraction(v.after)}</b>
 <p>${esc([...v.completed.map(k=>'完成 '+step(k)),...v.changes.map(c=>c.op+' '+c.title),...deltas].join('、')||'无新增变化')}</p>
 ${v.pending.map((k,i)=>button('查证并恢复 · '+esc(k),'recover:'+i)).join('')}
 ${suggestions}
 ${detail('全部余项与安排',`<div class="tablewrap"><table><thead><tr><th>步骤与范围</th><th>原时间 / 建议</th><th>依据与条件</th><th>选择</th></tr></thead><tbody>${rows}</tbody></table></div>`,v.full&&!differences)}
 ${v.questions?.length?pretty(v.questions):''}
 ${v.record_preview?detail('核对本次记录',pretty(v.record_preview),v.manual_edit):''}
 ${v.manual_edit&&v.record_preview?check('merge','已核对外部修改及合并内容'):''}
 ${v.inventory?pretty(v.inventory)+check('inventory','单独确认以上库存清单'):''}
 ${detail('编辑本次事实、计划与指定时间',`<textarea name="revision" rows="8">${esc(JSON.stringify(r,null,2))}</textarea>`)}
 <div class="actions">${action('确认',true)}${v.facts?action('只存记录'):''}${action('只排期')}${action('修改后再预览')}${cancel}</div>`
}
function planChanges(packet,field){
 const {view:v}=packet
 const r=JSON.parse(field('revision').value)
 r.choices={...r.choices}
 v.suggestions.forEach((x,i)=>{
  if(field('suggest'+i))r.choices[x.work]=field('suggest'+i).checked?'accept':field('pref'+i).value
 })
 r.links={...r.links}
 const set=(k,ref,on)=>{const s=new Set(r[k]||[]);if(on)s.add(ref);else s.delete(ref);r[k]=[...s]}
 v.rows.forEach((x,i)=>{
  if(field('link'+i))r.links[x.ref]=field('link'+i).value
  const box=field('row'+i)
  if(!box)return
  for(const [key,needed] of [['move',x.manual],['late',x.late],['alternate',x.alternate]])if(needed)set(key,x.ref,box.checked)
  set('omit',x.ref,!box.checked)
 })
 return r
}
function receiptMarkup(r,button){
 const labels={saved:'已保存',excluded:'未授权',unchanged:'未改变',pending:'待恢复',done:'已完成',cancelled:'已取消',review:'需核查',reconfirm:'需重新确认',merge_required:'请核对合并内容',no_facts:'本次没有执行事实'}
 const lines=[['record','记录'],['steps','步骤'],['todo','待办'],['calendar','日历'],['inventory_status','库存'],['external','外部同步']].filter(([k])=>r[k]).map(([k,n])=>n+' · '+(labels[r[k]]||r[k]))
 return `<b>${esc(labels[r.status]||r.status)}　${r.progress?fraction(r.progress):''}</b><p>${esc(lines.join('　'))}</p>${r.reason?esc(r.reason):''}
 ${r.differences?pretty(r.differences):''}
 ${r.result?.id?button('查看日程','showEvent'):''}
 ${r.calendar==='pending'?button('查证并恢复','recover'):''}
 ${r.status==='reconfirm'&&r.calendar==='pending'?button('重新预览未完成排期','replace'):''}
 <details><summary>分项回执</summary>${pretty(r)}</details>`
}
