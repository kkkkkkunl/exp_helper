"""Project-local key steps. Schedule edits and record annotations share a transaction."""
from datetime import date, datetime, timedelta
import re
import uuid

import _common as C
import desk_calendar as A
import desk_workspace as D
import desk_stock as K
import workflow as W
import record_history as H


def load(p):
    return D.read(p.state/'key-steps.json', {})


def version(tasks, events):
    return K.digest([list(tasks),tasks,events])


def finished(t):
    return t.get('done') or t.get('skipped') or t.get('cancelled')


def labels(p,tasks,events):
    """Derive status from saved facts on every refresh, including offline summaries."""
    data = D.read(p.state/'planning.json',{})
    today=datetime.now(A.B.tz(p.cfg.get('timezone','Asia/Shanghai'))).date().isoformat()
    pending = {key for a in data.get('actions',{}).values() if a.get('calendar')=='pending'
               for key in a['events']}
    for t in tasks.values():
        notices = []
        if t.get('partial') and not finished(t):
            notices.append('进行中 '+str(t['partial']))
        if not finished(t) and events.get(t.get('event'),{}).get('date','9999')<today:
            notices.append('逾期待核实')
        if not finished(t):
            pairs = list(t.get('slots',{}).items()) or [(None,t.get('event'))]
            for sample,key in pairs:
                e = events.get(key,{})
                if e.get('cancelled'):
                    continue
                flags = []
                if key in pending:
                    flags.append('日历待恢复')
                if any(not tasks.get(dep,{}).get('done') and
                       not (sample and tasks.get(dep,{}).get('samples',{}).get(sample)=='完成')
                       for dep in t.get('depends',[])):
                    flags.append('前置待核实')
                    if e.get('date') and e['date']<today:
                        flags.append('占位已过期，请核实')
                if sample:
                    flags.insert(0,sample+' '+e.get('date','待排期')+e.get('period',''))
                if flags:
                    notices.extend(flags)
                    if e:
                        e['status_label']=' · '.join(dict.fromkeys([*e.get('status_label','').split(' · '),*flags])).strip(' ·')
        if notices:
            t['status_label']=' · '.join(dict.fromkeys(notices))
        if t.get('notes'):
            t['detail']=t.get('detail',[])+[v['title'] for v in t['notes'].values()]


def public(p, rows):
    tasks, events = load(p), A.items(p)
    rev = version(tasks, events)
    # Existing workflow follow-ups are grouped by stage and never duplicated on refresh.
    for row in rows:
        for note in row['todo']:
            sid = C.sha256_text(row['eid']+'/'+note['id'])
            linked=[t for t in tasks.values() if t.get('eid')==row['eid'] and
                    t.get('stage_key') and t['stage_key']==note.get('stage')]
            if linked:
                for t in linked:
                    t['detail']=note.get('remaining',[])+note.get('missing',[])
                    if not t.get('split') and not t.get('event') and sid in events:
                        t['event']=sid
                continue
            if sid in tasks:
                continue
            slot = note.get('schedule') or {}
            tasks[sid] = dict(id=sid, title=note['title'], stage=note['id'],
                              eid=row['eid'], done=bool(note.get('completed')), inherited=True,
                              detail=note.get('remaining',[])+note.get('missing',[]),
                              event=sid if sid in events else None, due=slot.get('date'))
            if note.get('completed_at'):
                tasks[sid]['completed_at']=note['completed_at']
    labels(p,tasks,events)
    visible = []
    for t in tasks.values():
        e = events.get(t.get('event'), {})
        if e.get('experiment'):
            t['eid'] = e['experiment']
        t['due'] = e.get('date') if e else t.get('due')
        if e.get('cancelled'):
            t['due']=None
            t['event']=None
            t['unscheduled']=True
        if not t.get('cancelled') or t.get('eid'):
            visible.append(t)
    return dict(rev=rev, tasks=visible, events=[v for v in events.values() if not v.get('cancelled')])


def related(a,b):
    return bool((a.get('eid') and a.get('eid')==b.get('eid')) or
                (a.get('plan') and a.get('plan')==b.get('plan')))


def title_of(value):
    title=' '.join(value.split())
    if not title or len(title)>200:
        raise C.SkillError('请输入 1–200 字的名称')
    return title


def retire(events,tasks,key):
    if key and not any(t.get('event')==key for t in tasks.values()):
        events[key]['cancelled']=True


def arrange(p,tasks,events,data,warnings=None):
    adding=data['op']=='add'
    kind=data.get('kind')
    if adding:
        eid=data.get('eid') or None
        if eid:
            W.peek_state(p,C.safe_id(eid))
        uid=uuid.uuid4().hex
        plan=uid if not eid and kind=='实验计划' else None
        group=data.get('group','').strip()
        t=dict(id=uid,title=title_of(data['title']),group=group,eid=eid,plan=plan,done=False,samples={})
        if eid or plan:
            t['samples']={C.safe_id(s):'待执行' for s in data.get('samples',[])}
        tasks[uid]=t
    else:
        t=tasks[data['id']]
        uid=t['id']
        if finished(t):
            raise C.SkillError('已完成事项不能重新排期')
    if not data.get('date'):
        if not adding:
            if A.locked(events.get(t.get('event'),{})):
                raise C.SkillError('日期已锁定，请先解锁')
            old=t.pop('event',None)
            t['unscheduled']=True
            t.pop('due',None)
            retire(events,tasks,old)
        return
    if kind=='实验计划' or t.get('plan'):
        D.require_eid(p,t.get('eid'))
    slot=A.timing(p.cfg.get('timezone','Asia/Shanghai'),data['date'],
                  data.get('period'),data.get('time'),data.get('end'),data.get('minutes'))
    old=t.get('event')
    split=bool(data.get('split'))
    key=old
    if split and any(x is not t and x.get('event')==old for x in tasks.values()):
        key=None
    if not split and t.get('group'):
        match=next((x for x in tasks.values() if x is not t and related(t,x) and
                    not finished(x) and x.get('group')==t['group'] and not x.get('split')
                    and x.get('event') in events and not events[x['event']].get('cancelled')),None)
        if match and (adding or not key):
            key=match['event']
            slot={k:v for k,v in events[key].items() if k in ('date','period','time','end','timezone')}
    if not key or events[key].get('cancelled'):
        key=uid if uid not in events else uuid.uuid4().hex
    prev=events.get(key,{})
    if prev and key==old:
        delta=slot_start(slot)-slot_start(prev)
        shift(events,tasks,key,delta,data.get('only',False),warnings,p)
    item={k:v for k,v in prev.items() if k not in ('date','period','time','end')}
    item.update(slot,id=key,title=(t.get('group') if not split else '') or t['title'],
                kind=prev.get('kind',kind or ('实验计划' if t.get('eid') or t.get('plan') else '待办')),
                calendar=D.identity(p),experiment=t.get('eid'),stage=t.get('stage'),
                plan=t.get('plan'),sync='pending',time_source='manual')
    events[key]=item
    t.update(event=key,split=split,unscheduled=False)
    if adding and t.get('plan') and data.get('template'):
        import stage_templates as T
        tmpl=T.select(p,data['template'])
        item.update(template=tmpl['name'],template_version=tmpl['version'])
        stages=(tmpl.get('data') or {}).get('stages',[])
        if stages:
            tasks.pop(uid)
            for i,stage in enumerate(stages):
                for step in stage['steps']:
                    sid=uuid.uuid4().hex
                    tasks[sid]=dict(t,id=sid,group=stage['title'],stage_key=stage['id'],
                                    title=title_of(step['title']),event=key if not i else None)


def bind_plan(p,agenda,uid,eid):
    plan=agenda[uid].get('plan') or uid
    tasks=load(p)
    for event in agenda.values():
        if event['id']==uid or event.get('plan')==plan:
            event['experiment']=eid
    for t in tasks.values():
        if t.get('plan')==plan or t.get('event')==uid:
            t['eid']=eid
    return {p.state/'agenda.json':C.json_text(agenda),p.state/'key-steps.json':C.json_text(tasks)}


def slot_start(e):
    # Midnight and noon are ordering boundaries only. Never persist them as actual times.
    return datetime.fromisoformat(e['date']+'T'+(e.get('time') or
                                  ('12:00' if e.get('period')=='下午' else '00:00')))


def shift(events, tasks, uid, delta, only=False, warnings=None, project=None):
    # One pass over agenda identities preserves current gaps even for shared steps.
    item = dict(events[uid])
    if not delta:
        return
    scope = 'experiment' if item.get('experiment') else 'plan'
    followups = None
    for key, e in events.items():
        if e.get('cancelled') or not e.get('date'):
            continue
        if key != uid:
            if (only and delta < timedelta() or not item.get(scope) or
                    e.get(scope) != item[scope] or (scope=='plan' and e.get('experiment')) or
                    slot_start(e) < slot_start(item)):
                continue
        group = [t for t in tasks.values() if t.get('event') == key or key in t.get('slots',{}).values()]
        # Older stage events can have completion facts only in the workflow state.
        if project and e.get('experiment') and e.get('stage') and followups is None:
            followups=W.peek_state(project,e['experiment']).get('followups',{})
        if (finished(e) or e.get('completed') or e.get('actual_date') or
                (followups or {}).get(e.get('stage'),{}).get('completed') or
                group and all(finished(t) or any(slot==key and t.get('samples',{}).get(sample) in ('完成','无效','废弃')
                                           for sample,slot in t.get('slots',{}).items()) for t in group)):
            if key == uid:
                raise C.SkillError('已完成的步骤保留原日期')
            continue
        start=slot_start(e)+delta
        if A.locked(e) and start.date().isoformat()!=e['date']:
            if key==uid:
                raise C.SkillError('日期已锁定，请先解锁')
            if warnings is not None:
                warnings.append(e['date']+' '+e.get('title',key)+' 日期已锁定，未联动')
            continue
        e['date']=start.date().isoformat()
        if e.get('period'):
            e['period']='上午' if start.hour<12 else '下午'
        if e.get('end'):
            e['time']=start.strftime('%H:%M')
            e['end'] = (datetime.fromisoformat(e['end'])+delta).isoformat(timespec='minutes')
        e['sync'] = 'pending'
        e['time_source'] = 'manual'


def annotation(p, t, done):
    eid = t['eid']
    state = W.peek_state(p,eid)
    path = p.experiment_dir(eid)/C.RECORD_NAME
    before = C.sha256_file(path)
    if before != state['record']['sha256'] or state['record'].get('stale'):
        raise C.SkillError('记录已有外部修改，请先在编辑器核对保存')
    old = path.read_text(encoding='utf-8')
    key = '<!-- labfolio-step:'+t['id']+' -->'
    if done:
        if key in old:
            raise C.SkillError('此步骤已记录，请刷新')
        line = '- [x] '+t['title']+' '+key
        t['entry'] = line
        at = re.search(r'^## 结果\s*$',old,re.M)
        if not at:
            raise C.SkillError('请先核对记录的结果章节')
        new = old[:at.start()]+line+'\n'+old[at.start():]
    else:
        line = t.get('entry','')
        if not line or old.count(line+'\n') != 1:
            raise C.SkillError('原完成记录已手动修改，无法安全撤销')
        new = old.replace(line+'\n','',1)
    writes = H.prepare(p,eid,state,old,new,uuid.uuid4().hex,'关键步骤完成状态变更')
    state['record']['sha256'] = C.sha256_text(new)
    state.update(updated=C.ts_now(),archived=False,archived_at=None)
    if t.get('stage') in state.get('followups',{}):
        state['followups'][t['stage']]['completed'] = done
    writes.update({path:new,W.state_path(p,eid):C.json_text(state)})
    manifest = path.parent/'归档清单.json'
    deletes = []
    if manifest.is_file():
        writes[path.parent/C.STATE_DIR/'archive-history'/(C.sha256_file(manifest)+'.json')] = manifest.read_text(encoding='utf-8')
        deletes.append(manifest)
    if C.sha256_file(path) != before:
        raise C.SkillError('写入时记录已变化')
    return writes,deletes


def apply(p, data):
    action = data['op']
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        tasks, events = load(p), A.items(p)
        if version(tasks,events) != data['rev']:
            raise C.SkillError('日程或待办已变化，请刷新后重试')
        writes,deletes = {},[]
        uid = data.get('id')
        for affected in (uid,data.get('other')):
            event = tasks.get(affected,{}).get('event')
            if event and event not in events:
                raise C.SkillError('日历待恢复，请先核对原动作回执')
        if uid in tasks and tasks[uid].get('slots') and action in ('schedule','delete','combine','divide','join'):
            raise C.SkillError('请先逐组核对或取消分组日程')
        if action in ('combine','join') and tasks[data['other']].get('slots'):
            raise C.SkillError('请先核对分组日程')
        warnings=[]
        if action=='terminate' or (uid and uid not in tasks and action not in ('move','cancel_event','lockDate')):
            for t in public(p,list(D.records(p)))['tasks']:
                if t['id']==uid or (action=='terminate' and t.get('eid')==data['eid']):
                    tasks.setdefault(t['id'],t)
        if action in ('add','schedule'):
            arrange(p,tasks,events,data,warnings)
        elif action=='join':
            t=tasks[uid]
            other=tasks[data['other']]
            if (not related(t,other) or finished(t) or finished(other) or
                    not other.get('event') or events[other['event']].get('cancelled')):
                raise C.SkillError('请选择同一实验的未完成日程')
            old=t.get('event')
            t.update(event=other['event'],group=other.get('group',''),split=False)
            other['split']=False
            retire(events,tasks,old)
        elif action=='combine':
            t,other=tasks[uid],tasks[data['other']]
            if (t is other or not related(t,other) or finished(t) or finished(other)
                    or other.get('inherited') or any(v!='待执行' for v in other.get('samples',{}).values())
                    or other.get('attempts')):
                raise C.SkillError('只能合并同一实验尚未执行的计划步骤')
            t['title']=title_of(t['title']+'、'+other['title'])
            for sample in other.get('samples',{}):
                t.setdefault('samples',{}).setdefault(sample,'待执行')
            tasks.pop(other['id'])
            retire(events,tasks,other.get('event'))
            if t.get('event'):
                events[t['event']].update(title=t.get('group') or t['title'],sync='pending')
        elif action=='divide':
            t=tasks[uid]
            if finished(t) or not (t.get('eid') or t.get('plan')) or any(
                    v!='待执行' for v in t.get('samples',{}).values()):
                raise C.SkillError('只能拆分未执行的计划步骤')
            new=dict(t,id=uuid.uuid4().hex,title=title_of(data['title']),inherited=False)
            for k in ('stage','entry','attempts','work'):
                new.pop(k,None)
            tasks[new['id']]=new
        elif action=='lockDate':
            if type(data.get('locked')) is not bool or events[uid].get('cancelled'):
                raise C.SkillError('请明确选择锁定或解锁有效日程')
            events[uid]['locked']=data['locked']
        elif action=='move':
            if events[uid].get('kind')=='实验计划':
                D.require_eid(p,events[uid].get('experiment'))
            delta = date.fromisoformat(data['date'])-date.fromisoformat(events[uid]['date'])
            shift(events,tasks,uid,delta,data.get('only',False),warnings,p)
        elif action=='cancel_event':
            events[uid]['cancelled']=True
            for t in tasks.values():
                if uid in t.get('slots',{}).values():
                    t['slots']={s:k for s,k in t['slots'].items() if k!=uid}
                if t.get('event')==uid:
                    t.pop('event')
                    t['unscheduled']=True
                    t.pop('due',None)
                    if not (t.get('eid') or t.get('plan')):
                        t['cancelled']=True
        elif action=='terminate':
            eid = C.safe_id(data['eid'])
            W.peek_state(p,eid)
            for t in tasks.values():
                if t.get('eid')==eid and not finished(t):
                    t['cancelled']=True
            for e in events.values():
                if e.get('experiment')==eid and not any(x.get('done') and x.get('event')==e['id'] for x in tasks.values()):
                    e['cancelled']=True
        elif action=='delete':
            if finished(tasks[uid]):
                raise C.SkillError('先撤销勾选再删除计划')
            if tasks[uid].get('inherited') or tasks[uid].get('attempts') or any(
                    s!='待执行' for s in tasks[uid].get('samples',{}).values()):
                raise C.SkillError('保留已有执行或处置历史的步骤')
            key = tasks.pop(uid).get('event')
            if key and not any(x.get('event')==key for x in tasks.values()):
                events[key]['cancelled']=True
        elif action=='rename':
            t=tasks[uid]
            title=' '.join(data['title'].split())
            if finished(t) or not title:
                raise C.SkillError('请填写未完成步骤的新名称')
            t['title']=title
            if t.get('event') and not t.get('group'):
                events[t['event']].update(title=title,sync='pending')
        elif action=='reorder':
            keys=list(tasks)
            current=tasks[uid]
            group=[k for k in keys if related(tasks[k],current) or
                   not (current.get('eid') or current.get('plan') or tasks[k].get('eid') or tasks[k].get('plan'))]
            i=group.index(uid)
            j=max(0,min(len(group)-1,i+int(data['by'])))
            a,b=keys.index(uid),keys.index(group[j])
            keys[a],keys[b]=keys[b],keys[a]
            tasks={k:tasks[k] for k in keys}
        elif action=='toggle':
            t = tasks[uid]
            if t.get('cancelled') or t.get('skipped') or (t.get('plan') and not t.get('eid')):
                raise C.SkillError('请先正式保存实验，已取消或跳过的步骤不可勾选')
            value = not t.get('done')
            if value and t.get('samples'):
                statuses = t['samples'].values()
                if any(x not in ('完成','无效','废弃') for x in statuses) or '完成' not in statuses:
                    raise C.SkillError('请核对样品状态，全部无效时选择终止、重做或跳过')
            if t.get('eid'):
                writes,deletes = annotation(p,t,value)
            t['done'] = value
            t['completed_at']=C.ts_now() if value else None
            if t.get('event'):
                events[t['event']]['sync']='pending'
        elif action in ('sample','skip','retry'):
            t=tasks[uid]
            if t.get('done') or t.get('cancelled') or not t.get('eid'):
                raise C.SkillError('请先保存实验，不能变更已完成或已取消的步骤')
            if action in ('skip','retry') and (not t.get('samples') or
                    not all(x in ('无效','废弃') for x in t['samples'].values())):
                raise C.SkillError('仅全部无效或废弃时可以重做或跳过')
            if action=='sample':
                sample,status = data['sample'],data['status']
                if sample not in t['samples'] or status not in ('待执行','完成','无效','废弃'):
                    raise C.SkillError('样品或状态不存在')
                if t['samples'][sample] in ('无效','废弃') and t['samples'][sample]!=status:
                    raise C.SkillError('样品已有处置历史，请核对记录或重新执行')
                if status in ('无效','废弃'):
                    obj=K.containers(p).get(('样本',sample))
                    if obj and obj.get('status')!='discarded':
                        line=dict(kind='样本',id=sample,op='报废',note=status+' · '+t['title'])
                        line['event_id']='step-'+C.sha256_text(uid+'/'+sample)
                        plan=K.preview(p,line['event_id'],[line],t['eid'])
                        K.commit_under_workflow_lock(p,plan,plan['hash'])
                t['samples'][sample]=status
            elif action=='skip':
                t['skipped']=True
            else:
                if not data['samples']:
                    raise C.SkillError('重新执行需提供样品')
                t.setdefault('attempts',[]).append(t['samples'])
                t['samples']={C.safe_id(s):'待执行' for s in data['samples']}
                t.pop('skipped',None)
        else:
            raise C.SkillError('未知待办操作')
        writes[p.state/'agenda.json']=C.json_text(events)
        writes[p.state/'key-steps.json']=C.json_text(tasks)
        W.action_transaction(p,writes,deletes)
        return warnings
