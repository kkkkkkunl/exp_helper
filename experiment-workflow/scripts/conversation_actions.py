"""Shared project tools. Skill proposes actions, local transactions verify and commit."""
from copy import deepcopy
from datetime import datetime
import _common as C
import desk_workspace as D
import desk_steps as S
import desk_calendar as A
import planning_calendar as L
import progress_planning as P
import workflow as W
import conversation_identity as I
import conversation_sources as F
from conversation_skill import load, bundle

ERRORS=(ValueError,KeyError,TypeError,AttributeError,OSError,RuntimeError,C.SkillError)

def book(p):
    return D.read(p.state/'conversation-log.json',dict(actions={},drafts={}))

def save(p,data,**files):
    writes={p.state/(name+'.json'):C.json_text(body) for name,body in files.items()}
    writes[p.state/'conversation-log.json']=C.json_text(data)
    W.action_transaction(p,writes)

def today(p):
    return datetime.now(A.B.tz(p.cfg.get('timezone','Asia/Shanghai'))).date().isoformat()

def context(p,modules,local=True):
    if not isinstance(modules,list) or any(m not in ('tasks','schedule','facts','history') for m in modules):
        raise C.SkillError('非法对话模块')
    result=bundle(['automation','contract',*modules])
    result['today']=today(p)
    if local:
        if p.cfg.get('require_experiment_id') and 'schedule' in modules:
            result['experiments']=D.experiment_choices(p)
        sources=[]
        scan=F.inspect_changes(p,sources.append,False)
        data=book(p)
        result.update(tasks=S.load(p),events=A.items(p),sources=sources,errors=scan['errors'],
                      drafts=data['drafts'],batches=list(data['actions'])[-10:])
    return result

def changes(before,after):
    return {k:[before.get(k),after.get(k)] for k in before.keys()|after.keys() if before.get(k)!=after.get(k)}

def snapshot(p,eid):
    state=W.peek_state(p,eid)
    body=(p.experiment_dir(eid)/C.RECORD_NAME).read_text(encoding='utf8')
    return dict(state=state,body=body,tasks={k:t for k,t in S.load(p).items() if t.get('eid')==eid})

def undo(p,data,q):
    batch=data['actions'][q['batch']]
    tasks,events=S.load(p),A.items(p)
    conflicts=[]
    ids=set(q.get('ids',[]))
    writes={}
    if not batch.get('records_undone') and q.get('only')!='calendar':
        for eid,pair in batch.get('records',{}).items():
            old,new=pair
            touched=set(changes(old['tasks'],new['tasks']))
            if ids and not ids.intersection(touched):
                continue
            if (ids and not touched<=ids) or snapshot(p,eid)!=new or new['state'].get('archived'):
                conflicts.append(eid)
                continue
            state=deepcopy(old['state'])
            state['record_history']=deepcopy(new['state'].get('record_history',[]))
            writes.update(S.H.prepare(p,eid,state,new['body'],old['body'],P.digest(['undo',q['batch'],eid]),'撤销对话保存'))
            state['updated']=C.ts_now()
            writes[p.experiment_dir(eid)/C.RECORD_NAME]=old['body']
            writes[W.state_path(p,eid)]=C.json_text(state)
            for key in touched:
                if key in old['tasks']:
                    tasks[key]=old['tasks'][key]
                else:
                    tasks.pop(key,None)
    selected={k for k in batch['tasks'] if not ids or k in ids}
    linked={t.get('event') for k in selected for t in batch['tasks'][k] if t}
    for key,(old,new) in batch['events'].items():
        if ids and key not in linked and key not in ids:
            continue
        if events.get(key)==old:
            continue
        if events.get(key)!=new or any(t.get('event')==key and k not in selected for k,t in tasks.items()):
            conflicts.append(key)
            continue
        if old:
            events[key]=old
        else:
            events.pop(key,None)
    for k in selected:
        old,new=batch['tasks'][k]
        if tasks.get(k)==old:
            continue
        if tasks.get(k)!=new or new.get('event') in conflicts:
            conflicts.append(k)
        elif q.get('only')=='calendar':
            if (old or {}).get('event'):
                tasks[k]['event']=old['event']
            else:
                tasks[k].pop('event',None)
        elif old:
            tasks[k]=old
        else:
            tasks.pop(k,None)
    if conflicts:
        return dict(status='review',conflicts=conflicts)
    if writes and not ids:
        batch['records_undone']=True
    batch['undo_at']=C.ts_now()
    writes.update({p.state/'key-steps.json':C.json_text(tasks),p.state/'agenda.json':C.json_text(events),
                   p.state/'conversation-log.json':C.json_text(data)})
    W.action_transaction(p,writes)
    return dict(status='review' if conflicts else 'done',conflicts=conflicts)

def arrange(p,items,request,data,review):
    tasks,events=S.load(p),A.items(p)
    before,prior=deepcopy(tasks),deepcopy(events)
    groups,issues=I.split(tasks,items,request)
    review.extend(issues)
    rows=[]
    for owner,group in sorted(groups.items(),key=lambda pair:min(i.get('priority',4) for i in pair[1])):
        refs={i['work']:i['id'] for i in group if i.get('work')}
        times,delay,targets,links={},{},set(),{}
        for i in group:
            k,op=i['id'],i['op']
            t=tasks.get(k)
            if t and S.finished(t):
                review.append('已处置，请核对 '+t['title'])
                continue
            if i.get('link') is not None:
                if op!='plan' or not t or t.get('event') or t.get('slots') or i['link']!='new':
                    review.append('另建日程仅用于明确指定的未排期任务')
                    continue
                links[k]='new'
            if t and op=='new' and (t.get('event') or t.get('slots')):
                if i.get('slot'):
                    slot=i['slot']
                    when=A.timing(p.cfg.get('timezone','Asia/Shanghai'),slot['date'],slot.get('period'),
                                  slot.get('time'),slot.get('end'),slot.get('minutes'))
                    if L.times(events.get(t.get('event'),{}))!=when:
                        review.append('原任务已有其他排期，请核对是否改期或另建独立实例')
                continue
            if not t:
                t=tasks[k]=dict(id=k,title=S.title_of(i['title']),done=False,samples={},
                                eid=i.get('eid'),plan=i.get('plan'),standalone=bool(i.get('standalone')))
                if i.get('kind')=='实验计划' and t['standalone']:
                    t.update(plan=k,standalone=False)
                for field in ('source','source_step','stage_key','step','work','context_id','attempt_of'):
                    if i.get(field):
                        t[field]=i[field]
                if t.get('plan') in events and not any(x.get('event')==t['plan'] for x in tasks.values()):
                    t['event']=t['plan']
            e=events.get(t.get('event'))
            if op=='cancel':
                t['cancelled']=True
                if e and not any(x.get('event')==e['id'] and not S.finished(x) for x in tasks.values()):
                    e['cancelled']=True
                continue
            if op=='rename':
                t['title']=S.title_of(i['title'])
                if e and not t.get('group'):
                    e['title']=t['title']
                continue
            if op=='complete':
                t.update(done=True,completed_at=C.ts_now())
                if e and all(S.finished(x) for x in tasks.values() if x.get('event')==e['id']):
                    e['done']=True
                continue
            if op=='partial':
                t['partial']=str(i.get('progress',''))
            for field in ('priority','deadline','group','hold'):
                if field in i:
                    t[field]=i[field]
            if 'depends' in i:
                t['depends']=[refs.get(dep,dep) for dep in i['depends']]
            targets.add(k)
            if i.get('slot'):
                times[k]=i['slot']
                t['hold']=False
            if e and op in ('delay','partial'):
                delay[k]=i.get('slot') or dict(date=today(p),period='上午')
        if not targets:
            continue
        if any(tasks[k].get('plan') for k in targets):
            D.require_eid(p,group[0].get('eid'))
        pool={k:t for k,t in tasks.items() if I.owner(t)==owner or k in targets}
        linked=set(targets)
        for _ in pool:
            prev=len(linked)
            for k,t in pool.items():
                if k in linked:
                    linked.update(t.get('depends',[]))
                elif delay and linked.intersection(t.get('depends',[])):
                    linked.add(k)
            if len(linked)==prev:
                break
        pool={k:t for k,t in pool.items() if k in linked}
        periods=p.cfg.get('planning_periods')
        if not isinstance(periods,list) or not set(periods).intersection(A.PERIODS):
            periods=A.PERIODS
        ctx=dict(owner=owner,project=D.identity(p),eid=group[0].get('eid'),plan=group[0].get('plan'))
        view,writes=L.schedule(p,ctx,pool,dict(kind='delay' if delay else 'plan',delay=delay,
            action_id=request,times=times,links=links,automatic=True,periods=periods),agenda=events)
        for row in view['rows']:
            if row.get('review') or row.get('risk'):
                review.append(row)
            if row.get('selected'):
                rows.append(row)
        for t in pool.values():
            if t.get('event') in writes:
                e=writes[t['event']]
                if t.get('standalone'):
                    e['kind']=next((i.get('kind','待办') for i in group if i['id']==t['id']), '待办')
                if t.get('plan'):
                    e['plan']=t['plan']
        events.update(writes)
    batch=dict(time=C.ts_now(),tasks=changes(before,tasks),events=changes(prior,events),rows=rows)
    data['actions'][request]=batch
    batch.update(_tasks=tasks,_events=events)
    return batch

def facts(p,request,items,access,review):
    groups={}
    for i in items:
        groups.setdefault(I.owner(i),[]).append(i)
    receipts=[]
    for owner,group in groups.items():
        with C.FileLock(p.state/'workflow.lock'):
            D.guard(p)
            data=book(p)
            draft=data['drafts'].setdefault(owner,[])
            for i in group:
                fact=i.get('fact') or i['evidence']
                if i.get('replaces') in draft:
                    draft.remove(i['replaces'])
                if fact not in draft:
                    draft.append(fact)
            save(p,data)
        done={i['id']:i.get('samples',[]) for i in group if i['op']=='complete' and i.get('id')}
        if not any(i['op']=='complete' for i in group):
            continue
        key=P.digest([request,owner])
        r=dict(action_id=key,kind='complete',completed=done,raw_input='\n'.join(draft),
               fact='\n'.join(draft),eid=group[0].get('eid'),plan=group[0].get('plan'))
        try:
            if key in P.ledger(p)['actions']:
                out=P.recover(p,key)
            else:
                view=P.preview(p,r)
                out=P.confirm(p,r,view,'只存记录')
            receipts.append(out)
            if out.get('record')=='saved':
                with C.FileLock(p.state/'workflow.lock'):
                    data=book(p)
                    data['drafts'][owner]=[v for v in data['drafts'].get(owner,[]) if v not in draft]
                    save(p,data)
            else:
                review.append(out)
        except ERRORS as exc:
            review.append(str(exc))
    return receipts

def summary(out):
    if out.get('status')=='identify':
        return '\n'.join([out['reason']]+[c['eid']+' · '+c['purpose'] for c in out['candidates']])
    if 'tasks' not in out:
        return C.json_text(out)
    lines=[f"本地待办变化 {out['tasks']} 项，日程变化 {len(out['calendar'])} 项。"]
    for row in out['calendar']:
        slot=row['proposed']
        lines.append(row['title']+' · '+slot['date']+' '+slot.get('period',slot.get('time','')))
    for rec in out['records']:
        lines.append('实验记录 '+str(rec.get('record',rec.get('status'))))
    if out.get('daily'):
        for label,key in [('今日','today'),('逾期待核实','overdue'),('冲突','conflicts')]:
            lines.append(label+' · '+('、'.join(out['daily'][key]) or '无'))
    if out['review']:
        lines.append('待核对 '+C.json_text(out['review']))
    if out.get('recovered'):
        lines.append('恢复结果 '+C.json_text(out['recovered']))
    return '\n'.join(lines)

def apply(p,message,request,proposal,local=True):
    from conversation_calendar import policy
    allowed={'action','scope','items','checked','review','batch','evidence','ids','only','date'}
    fields=set('op id eid plan standalone title work evidence kind slot link source source_step stage_key step context_id samples progress fact replaces priority depends group hold deadline'.split())
    if (not isinstance(proposal,dict) or proposal.keys()-allowed
            or not isinstance(proposal.get('items',[]),list)
            or any(not isinstance(i,dict) or i.keys()-fields for i in proposal.get('items',[]))):
        raise C.SkillError('操作建议包含不受支持的字段')
    modules={'automation','contract'}
    if proposal.get('items'):
        modules.add('tasks')
    for item in proposal.get('items',[]):
        if item.get('op') in ('value','partial','complete'):
            modules.add('facts')
        if item.get('op') not in ('value','complete'):
            modules.add('schedule')
    if proposal.get('action','apply')!='apply':
        modules.add('history')
    version=P.digest(load(sorted(modules)))
    q=proposal
    access=policy(p,message,related=True,scope=q.get('scope','all'))
    action=q.get('action','apply')
    if access in ('disabled','ignored','readonly') or action=='readonly':
        return dict(status='readonly')
    data=book(p)
    if action=='history':
        return dict(status='history',actions={k:{a:b for a,b in v.items() if a!='records'} for k,v in data['actions'].items()
                    if not q.get('date') or str(v['time']).startswith(q['date'])})
    if action=='apply' and access!='record' and p.cfg.get('require_experiment_id'):
        # Never infer an experiment from a shared title, a plan id or the number of records.
        for i in q.get('items',[]):
            if i.get('op') not in ('plan','new','redo','partial','delay'):
                continue
            eid=i.get('eid')
            if not eid and i.get('standalone') and i.get('kind')!='实验计划' and not i.get('plan'):
                continue
            try:
                if eid and not i.get('plan') and not i.get('standalone'):
                    W.peek_state(p,C.safe_id(eid))
                    if (p.experiment_dir(eid)/C.RECORD_NAME).is_file():
                        continue
            except (C.SkillError,ValueError,OSError,TypeError):
                pass
            return dict(status='identify',reason='请先确认实验编号和实验目的',
                        candidates=D.experiment_choices(p) if local else [])
    if not q.get('items') and action=='apply' and not q.get('checked') and q.get('review'):
        return dict(status='review',review=q.get('review',[]))
    pending=[k for k,v in P.ledger(p)['actions'].items() if v['calendar']=='pending']
    if action=='pending':
        return dict(status='pending',pending=pending,errors=data.get('errors',{}),retry=list(data.get('retry',{})))
    if action=='undo' and access=='all':
        if not q.get('evidence') or q['evidence'] not in message:
            return dict(status='review',reason='撤销须有用户原话依据')
        if not q.get('batch') or q['batch'] not in data['actions']:
            return dict(status='review',reason='请先核对原批次')
        with C.FileLock(p.state/'workflow.lock'):
            D.guard(p)
            return undo(p,book(p),q)
    if action not in ('recover','apply') or not request:
        raise C.SkillError('操作或标识无效')
    if request in data['actions']:
        if data['actions'][request]['hash']!=P.digest(message):
            raise C.SkillError('请求标识已使用')
        return data['actions'][request]['receipt']
    review=list(q.get('review',[]))
    recovered=[]
    if access=='all':
        with C.FileLock(p.state/'workflow.lock'):
            D.guard(p)
            data=book(p)
            for key,entry in list(data.get('retry',{}).items()):
                if entry['version']!=S.version(S.load(p),A.items(p)):
                    review.append('后续变化，恢复需核对 '+key)
                    continue
                trial=deepcopy(data)
                issues=[]
                try:
                    batch=arrange(p,entry['items'],key,trial,issues)
                    if issues:
                        review.extend(issues)
                        continue
                    trial['retry'].pop(key)
                    batch.update(hash=entry['hash'],receipt=dict(status='done',batch=key,
                        tasks=len(batch['tasks']),calendar=batch['rows'],records=[],review=[]))
                    save(p,trial,**{'key-steps':batch.pop('_tasks'),'agenda':batch.pop('_events')})
                    data=trial
                    recovered.append(key)
                except ERRORS as exc:
                    review.append(str(exc))
        for key in pending:
            try:
                recovered.append(P.recover(p,key))
            except ERRORS as exc:
                review.append(str(exc))
    if request in data.get('retry',{}):
        return dict(status='pending',batch=request,review=review)
    if request in data['actions']:
        return data['actions'][request]['receipt']
    sources=[]
    if local and access=='all':
        F.inspect_changes(p,sources.append,False)
    available={i['source']:i for i in sources}
    items,records=[],[]
    failed=set()
    for i in q.get('items',[]):
        try:
            op=i['op']
            if op not in ('plan','new','redo','rename','cancel','partial','complete','delay','value'):
                raise ValueError('操作无效')
            if 'link' in i and (not i.get('id') or op!='plan' or i['link']!='new'):
                raise ValueError('另建日程须指定已有任务 id')
            proof=i['evidence']
            src=available.get(i.get('source'))
            if i.get('source') and (not src or src['kind']=='match' or op!='plan' or
                    src.get('eid')!=i.get('eid') or src.get('plan')!=i.get('plan')):
                raise ValueError('来源不匹配')
            body=(src.get('text') or src.get('event',{}).get('title','')) if src else message
            if not isinstance(proof,str) or not proof.strip() or proof not in body or (i.get('fact') and i['fact'] not in body):
                raise ValueError('缺少原文依据')
            owner=I.owner(i)
            if not owner or sum(bool(i.get(k)) for k in ('eid','plan','standalone'))!=1:
                raise ValueError('待核对归属')
            if i.get('eid'):
                W.peek_state(p,i['eid'])
            if i.get('plan') and i['plan'] not in A.items(p):
                raise ValueError('计划不存在')
            if i.get('priority',4) not in range(6):
                raise ValueError('优先级无效')
            if i.get('slot'):
                slot=i['slot']
                A.timing(p.cfg.get('timezone','Asia/Shanghai'),slot['date'],slot.get('period'),
                         slot.get('time'),slot.get('end'),slot.get('minutes'))
            if i.get('kind','待办') not in (*A.KINDS,'待办'):
                raise ValueError('类型无效')
            if op=='complete' and not i.get('id') and owner=='standalone':
                raise ValueError('请核对完成的任务')
            if op in ('value','partial','complete') and owner!='standalone':
                if access=='schedule':
                    continue
                records.append(i)
                if op!='partial':
                    continue
            if access!='record' and op!='value':
                items.append(i)
        except ERRORS as exc:
            failed.add(i.get('source'))
            review.append(str(exc))
    originals={i['eid']:snapshot(p,i['eid']) for i in records if i.get('eid') and i['op']=='complete'}
    receipts=facts(p,request,records,access,review)
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        data=book(p)
        if request in data['actions']:
            return data['actions'][request]['receipt']
        try:
            batch=arrange(p,items,request,data,review)
        except (OSError,RuntimeError) as exc:
            data=book(p)
            data.setdefault('retry',{})[request]=dict(items=items,version=S.version(S.load(p),A.items(p)),
                reason=str(exc),hash=P.digest(message))
            save(p,data)
            return dict(status='pending',records=receipts,reason=str(exc),batch=request)
        day=today(p)
        result=dict(status='review' if review else 'done',batch=request,review=review,
                    records=receipts,recovered=recovered,tasks=len(batch['tasks']),calendar=batch['rows'])
        if day!=data.get('day'):
            events=batch['_events']
            zone,busy,missing=L.calendars(p)
            finished={t.get('event') for t in batch['_tasks'].values() if S.finished(t)}
            finished.difference_update(t.get('event') for t in batch['_tasks'].values() if not S.finished(t))
            active=[e for e in events.values() if not e.get('cancelled') and not e.get('done') and e['id'] not in finished]
            result['daily']=dict(today=[e['title'] for e in active if e['date']==day],
                overdue=[e['title'] for e in active if e['date']<day],
                conflicts=[e['title'] for e in active if busy.overlaps(e,e['id'])],missing=missing)
            data['day']=day
        batch['records']={o['eid']:[originals[o['eid']],snapshot(p,o['eid'])] for o in receipts
                          if o.get('record')=='saved' and o.get('eid') in originals}
        batch.update(hash=P.digest(message),receipt=result,skill_version='conversation-v1',modules=sorted(modules),rules_digest=version)
        save(p,data,**{'key-steps':batch.pop('_tasks'),'agenda':batch.pop('_events')})
        if local and access=='all':
            def consume(src):
                key=src['source']
                if key not in q.get('checked',[]) or key in failed or available.get(key)!=src or review:
                    raise ValueError('来源待核对')
            data['errors']=F.inspect_changes(p,consume)['errors']
            save(p,data)
        return result
