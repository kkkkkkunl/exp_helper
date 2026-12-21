"""Conversation-only previews and explicitly authorised local progress changes."""
import argparse
import copy
import json
import sys
from datetime import date

import _common as C
import stage_templates as T
import stage_workflow as G
import workflow as W
try:
    import desk_calendar as A
    import desk_steps as S
    import desk_workspace as D
    import planning_calendar as L
except ImportError as exc:
    if __name__=='__main__':
        C.die(f'本地规划能力缺失，请保留会话预览并核对安装副本。{exc}',code='planning_unavailable')
    raise

digest = G.digest


def ledger(p):
    data = D.read(p.state/'planning.json', dict(version=1, preferences={}, history=[], actions={}))
    if data.get('version') != 1:
        raise C.SkillError('规划版本不兼容，请使用匹配的主技能核对未完成回执')
    return data


def planning_reference(p, snapshot, plan, requested):
    """Read a method as evidence only. Never bind it to the record or plan."""
    name = requested if isinstance(requested, str) else None
    if requested is not None and requested is not True and not name:
        raise C.SkillError('请核对参考模板名称')
    if snapshot and (not name or name == snapshot['name']):
        template = T.frozen(p, snapshot)
        origin = 'snapshot'
    else:
        bound = plan.get('template')
        if not name and not bound and requested is not True:
            return None
        name = name or bound or (p.default_template() or {}).get('name')
        if not name or sum(t.get('name') == name for t in p.cfg.get('method_templates', [])) != 1:
            raise C.SkillError('请核对项目参考模板名称')
        version = plan.get('template_version') if name == bound else None
        template = T.select(p, name, version, method_only=True)
        origin = 'plan' if name == bound else 'reference'
    ref = {k:template[k] for k in ('name','version','format','sha256')}
    ref['origin'] = origin
    if template['format'] == 'staged':
        ref['stages'] = [dict(id=s['id'],title=s['title'],entry=s['entry'],next=s['next'],
                              requires=s['requires'],input_types=s['input_types'],
                              steps=[dict(id=t['id'],title=t['title']) for t in s['steps']])
                         for s in template['data']['stages']]
    else:
        ref['content'] = template['content']
    return ref


def reference_context(p, snapshot, plan, request):
    try:
        ref = planning_reference(p, snapshot, plan, request.get('reference_template'))
    except (C.SkillError, OSError, ValueError, KeyError, TypeError) as exc:
        return dict(reference=None,reference_error=str(exc))
    return dict(reference=ref,reference_error=None)


def stage_status(state):
    result = {}
    for sample,stages in state.get('stage_progress',{}).items():
        result[sample] = {}
        for sid,progress in stages.items():
            result[sample][sid] = {
                step:{k:item[k] for k in ('executed','complete') if k in item}
                for step,item in progress.get('steps',{}).items()}
    return result


def context(p, request):
    events = A.items(p)
    choices = request.get('candidates')
    if choices is None:
        choices = ([dict(eid=request['eid'])] if request.get('eid') else [])
        if request.get('plan'):
            choices.append(dict(plan=request['plan']))
    strict=p.cfg.get('require_experiment_id')
    if strict and not choices:
        return dict(status='identify',candidates=D.experiment_choices(p))
    if not choices:
        choices = [dict(eid=f.parent.name) for f in p.experiments.glob('*/'+C.RECORD_NAME)]
        choices.extend(dict(plan=k) for k, e in events.items() if not e.get('experiment')
                       and not e.get('cancelled') and e.get('kind') == '实验计划' and e.get('plan',k)==k)
    targets = {}
    for choice in choices:
        eid, plan = choice.get('eid'), choice.get('plan')
        if bool(eid) == bool(plan):
            raise C.SkillError('每个候选须指定实验或计划')
        if plan:
            item = events.get(plan, {})
            if item.get('cancelled') or item.get('kind') != '实验计划':
                raise C.SkillError('原计划已变更，请重新核对')
            eid = item.get('experiment')
            plan = None if eid else item.get('plan') or plan
        targets[eid,plan] = dict(eid=eid,plan=plan)
    if strict:
        ids=[eid for eid,plan in targets if eid]
        if len(ids)!=len(targets) or not ids:
            return dict(status='identify',candidates=D.experiment_choices(p))
        if len(ids)>1 or not request.get('eid') and not request.get('plan'):
            return dict(status='identify',candidates=D.experiment_choices(p,ids))
        if ((request.get('eid') and request['eid']!=ids[0])
                or not W.state_path(p,C.safe_id(ids[0])).is_file()
                or not (p.experiment_dir(ids[0])/C.RECORD_NAME).is_file()):
            return dict(status='identify',candidates=D.experiment_choices(p))
    if len(targets) != 1:
        result = dict(status='identify', candidates=list(targets.values()))
        if not targets and request.get('reference_template'):
            result.update(reference_context(p, {}, {}, request))
        return result
    eid, plan = next(iter(targets))
    state, rows, record = {}, [], None
    if eid:
        state = W.peek_state(p,C.safe_id(eid))
        record = C.sha256_file(p.experiment_dir(eid)/C.RECORD_NAME)
        rows = [dict(eid=eid,todo=list(state['followups'].values()))]
    root = events.get(plan,{})
    template = state.get('template_snapshot') or {}
    method = template.get('name') or root.get('template') or state.get('experiment_type') or request.get('method')
    evidence = reference_context(p, template, root, request)
    if request.get('reference_hash') and request['reference_hash'] != (evidence['reference'] or {}).get('sha256'):
        raise C.SkillError('参考模板已变化或不可用，请重新核对余项')
    public = S.public(p,rows)
    tasks = {}
    for t in public['tasks']:
        if t.get('eid' if eid else 'plan') != (eid or plan):
            continue
        note = state.get('followups',{}).get(t.get('stage'),{})
        for key in ('depends','basis','allow_groups','deadline','branch_pending'):
            if key in note:
                t.setdefault(key,note[key])
        if note.get('samples'):
            t.setdefault('samples',dict.fromkeys(note['samples'],'待执行'))
        if (note.get('schedule') or {}).get('date') and not t.get('event') and t['id'] not in events:
            t['legacy_slot'] = note['schedule']
        if any('需选择后续分支' in line for line in note.get('missing',[])):
            t['branch_pending'] = True
        tasks[t['id']] = t
    owner = 'experiment/'+eid if eid else 'plan/'+plan
    related = {k:e for k,e in events.items() if (eid and e.get('experiment')==eid)
               or (plan and e.get('plan')==plan) or any(t.get('event')==k for t in tasks.values())}
    return dict(status='ready', project=D.identity(p), eid=eid, plan=plan, owner=owner,
                pending=[k for k,a in ledger(p)['actions'].items() if a['owner']==owner and a['calendar']=='pending'],
                method=method, template_version=template.get('version') or root.get('template_version'),
                stage_status=stage_status(state), branches=state.get('branches',{}), **evidence,
                tasks=tasks, events=related, record=record, state=digest(state),
                manual_edit=bool(eid and (record != state['record']['sha256'] or state['record'].get('stale'))),
                version=digest([list(tasks),tasks,related,template,root,p.cfg,evidence]))


def progress(tasks):
    n = sum(bool(t.get('done')) for t in tasks.values())
    return dict(fraction=f'{n}/{len(tasks)}', percent=round(100*n/(len(tasks) or 1),1))


def report(tasks, r):
    """The host extracts semantics. Never derive execution from a date or a schedule."""
    kind = r['kind']
    if kind not in ('complete','partial','value','backfill','plan','change','delay','resume'):
        raise C.SkillError('请核对进度含义')
    facts = kind in ('complete','partial','value','backfill')
    completed = []
    if kind == 'complete' or (kind == 'backfill' and r.get('executed')):
        for key, scope in r.get('completed',{}).items():
            t = tasks[key]
            if S.finished(t):
                raise C.SkillError('已处置步骤请核对原记录')
            samples = t.get('samples',{})
            for sample in scope:
                if samples.get(sample) not in ('待执行','完成'):
                    raise C.SkillError('样品范围与步骤不符')
                samples[sample] = '完成'
            if not samples or ('完成' in samples.values() and
                               all(x in ('完成','废弃','无效') for x in samples.values())):
                t['done'] = True
                completed.append(key)
    elif r.get('completed'):
        raise C.SkillError('计划和部分进度不能标记整步完成')
    return dict(facts=facts, completed=completed,
                full=bool(completed or kind in ('change','delay') or r.get('expand')))


def pref_key(owner, work):
    return digest([owner,work])


def suggestions(ctx, tasks, prefs, r):
    ranks = ('instruction','context','history','inference')
    found, display, changes = {}, [], []
    for option in sorted(r.get('suggestions',[]), key=lambda x:ranks.index(x['source'])):
        work = option['work']
        if not work or not option['reason'].strip():
            raise C.SkillError('请注明工作标识及建议依据')
        if option['source']=='history' and (not ctx['method'] or option.get('project')!=ctx['project']
                                            or option.get('method')!=ctx['method']):
            continue
        found.setdefault(work,option)
    for work, opt in found.items():
        if any(t.get('work',k)==work for k,t in tasks.items()):
            continue
        source = opt['source']
        basis = dict(source=source,reason=opt['reason'])
        direct = opt.get('evidence') if source in ('instruction','context') else None
        owner = ctx['owner']
        method = 'method/'+(ctx['method'] or '')
        old = prefs.get(pref_key(method,work)) or prefs.get(pref_key(owner,work))
        if old:
            if not direct or direct==old.get('evidence'):
                continue
            basis.update(change='新增直接依据',previous=old['basis'],evidence=direct)
        title = S.title_of(opt['title'])
        if not opt['independent']:
            target = tasks[opt['with']]
            target.setdefault('notes',{})[work] = dict(title=title,basis=basis)
            display.append(dict(work=work,title=title,basis=basis,attached_to=target['id']))
            continue
        decision = r.get('choices',{}).get(work,'accept')
        if decision not in ('accept','skip','reject','long'):
            raise C.SkillError('建议选择无效')
        display.append(dict(work=work,title=title,basis=basis,selected=decision=='accept',decision=decision))
        if decision in ('reject','long'):
            if decision=='long':
                if not ctx['method']:
                    raise C.SkillError('长期偏好需明确方法或模板')
                owner = method
            prefs[pref_key(owner,work)] = dict(owner=owner,work=work,basis=basis,evidence=direct)
        elif decision=='accept':
            key = digest([ctx['owner'],work])
            t = dict(id=key,title=title,work=work,basis=basis,done=False,eid=ctx['eid'],plan=ctx['plan'])
            for field in ('depends','group','allow_groups','deadline','stage_key'):
                if field in opt:
                    t[field] = opt[field]
            t['samples'] = dict.fromkeys(opt.get('samples',[]),'待执行')
            tasks[key] = t
            changes.append(dict(op='新增',id=key,title=title,basis=basis))
    aliases = {t['work']:k for k,t in tasks.items() if t.get('work')}
    for change in changes:
        t = tasks[change['id']]
        if 'depends' in t:
            t['depends'] = [aliases.get(k,k) if k not in tasks else k for k in t['depends']]
    return display,changes


def revise(tasks, r, changes):
    for item in r.get('edits',[]):
        key = item['id']
        t = tasks[key]
        op = item['op']
        if op=='约束':
            for name in ('depends','allow_groups','deadline','branch_pending','group','fixed'):
                if name in item:
                    t[name] = item[name]
        elif op in ('删除','合并'):
            if (S.finished(t) or t.get('inherited') or t.get('attempts') or t.get('event')
                    or t.get('slots') or any(s!='待执行' for s in t.get('samples',{}).values())):
                raise C.SkillError('须先核对已排期、已执行或继承的步骤')
            if op=='合并':
                dest = tasks[item['into']]
                if dest is t or S.finished(dest):
                    raise C.SkillError('合并目标无效')
                dest['title'] = S.title_of(dest['title']+'、'+t['title'])
                for sample in t.get('samples',{}):
                    dest.setdefault('samples',{}).setdefault(sample,'待执行')
                dest['depends'] = list(dict.fromkeys(dest.get('depends',[])+t.get('depends',[])))
                for other in tasks.values():
                    if key in other.get('depends',[]):
                        other['depends'] = [dest['id'] if k==key else k for k in other['depends']
                                            if other is not dest or k!=key]
            tasks.pop(key)
        else:
            raise C.SkillError('未知的方案变动')
        changes.append(dict(item,title=t['title']))
    for item in changes:
        if item['op']!='新增' and not item.get('reason'):
            raise C.SkillError('请说明方案变更依据')


def selection(ctx,r,data,scope):
    tasks = copy.deepcopy(ctx['tasks'])
    before = progress(tasks)
    info = report(tasks,r)
    if scope=='schedule':
        tasks = copy.deepcopy(ctx['tasks'])
    options, changes = [], []
    if scope!='record':
        options,changes = suggestions(ctx,tasks,data['preferences'],r)
        revise(tasks,r,changes)
    after = progress(tasks)
    if changes:
        data['history'].append(dict(owner=ctx['owner'],action=r['action_id'],before=before,
                                    after=after,changes=changes))
    return tasks, dict(info, before=before, after=after, suggestions=options, changes=changes)


def stage_input(ctx,r):
    # Only fields representing reported observations may enter the stage draft.
    draft = dict(action_id=r['action_id'],action='confirm',raw_input=r['raw_input'])
    if ctx['eid']:
        draft['experiment'] = ctx['eid']
    else:
        draft['agenda_id'] = ctx['plan']
        if ctx['template_version']:
            draft.update(template=ctx['method'],template_version=ctx['template_version'])
        else:
            draft['blank'] = True
    for field in ('operations','actual_values','inventory_items','inventory_review','conflicts',
                  'method_operations','calculations','calculation_links','preparation_deliveries'):
        if field in r:
            draft[field] = r[field]
    if r.get('fact'):
        if r.get('actual_date'):
            date.fromisoformat(r['actual_date'])
        draft['method_text'] = ((r['actual_date']+' ') if r.get('actual_date') else '')+r['fact']
    if not any(draft.get(f) for f in ('operations','actual_values','method_operations','method_text')):
        raise C.SkillError('请提供本次已报告的事实')
    return draft


def prepare(p,r,scope='all'):
    ctx = context(p,r)
    if ctx['status']!='ready':
        return ctx,None
    if not r.get('action_id','').strip():
        raise C.SkillError('缺少稳定动作标识')
    data = ledger(p)
    replaces = r.get('replaces')
    if replaces:
        if replaces not in ctx['pending'] or r['kind'] not in ('change','delay'):
            raise C.SkillError('仅可重新预览本计划未完成的日程')
        prior = data['actions'][replaces]
        actual = A.items(p)
        for key,e in prior['events'].items():
            if actual.get(key) not in (e,prior['originals'][key]):
                raise C.SkillError('原日程结果待查证，请先核对关联')
    prefs = digest(data['preferences'])
    tasks,view = selection(ctx,r,data,scope)
    # The same proposed events survive a narrower grant. Unrecorded prerequisites
    # become conditions, never facts or extra appointments.
    projected = copy.deepcopy(tasks)
    if scope=='schedule':
        report(projected,r)
    calendar,events = L.schedule(p,ctx,projected,r)
    # An ambiguous suggestion cannot create a second formal task while its
    # ownership is unresolved. Other independent choices can still be saved.
    held = {row['id'] for row in calendar['rows'] if row.get('matches')
            and row['id'] not in ctx['tasks'] and not projected[row['id']].get('slots')}
    if held:
        for key in held:
            work = tasks.pop(key)['work']
            projected.pop(key)
            for option in view['suggestions']:
                if option['work']==work:
                    option.update(selected=False,decision='review')
        view['changes'][:] = [x for x in view['changes'] if x['id'] not in held]
        view['after'] = progress(tasks)
        if view['changes']:
            data['history'][-1]['after']=view['after']
        else:
            data['history'].pop()
    if replaces:
        remaining = [k for k,e in prior['events'].items() if actual.get(k)!=e and k not in events]
        if remaining:
            calendar['unresolved'] = remaining
    if scope=='record':
        events = {}
    else:
        for key,t in projected.items():
            for field in ('event','slots'):
                if field in t:
                    tasks[key][field] = t[field]
    for row in calendar['rows']:
        if 'ref' in row and row['id'] in tasks:
            row['verify'] = L.conditions(tasks,tasks[row['id']],row['scope'][0]
                                         if row['ref']!=row['id'] else None)
    draft,stage = None,None
    if view['facts'] and scope!='schedule':
        draft = stage_input(ctx,r)
        stage = G.preview(p,draft)
        if stage['inventory']:
            stage['inventory'].pop('created',None)
    rows = calendar['rows']
    next_row = next((x for x in rows if not x.get('review')),None)
    view.update(calendar,status='preview',scope=scope,kind=r['kind'],owner=ctx['owner'],
                steps=[dict(id=k,title=t['title'],done=bool(t.get('done')),samples=t.get('samples',{}))
                       for k,t in tasks.items()],
                selected=[x['ref'] for x in rows if x.get('selected')] if scope!='record' else [],
                actual_date=r.get('actual_date') if draft else None,
                next=next_row,manual_edit=ctx['manual_edit'],fact=r.get('fact') if draft else None,
                pending=ctx['pending'],replaces=replaces,
                record_preview=stage['record'] if stage else None,
                inventory=stage['inventory'] if stage else None,
                questions=stage['questions'] if stage else None,
                versions=dict(project=ctx['project'],record=ctx['record'],state=ctx['state'],
                              plan=ctx['version'],preferences=prefs,stage=stage['preview_hash'] if stage else None))
    view['token'] = digest([r,view])
    return view,(ctx,data,tasks,events,draft,stage)


def preview(p,r):
    return prepare(p,r)[0]


def differences(old,new):
    from difflib import unified_diff
    changes = {}
    for name in ('owner','before','after','changes','suggestions','coverage','pending','inventory','manual_edit','selected'):
        if old.get(name)!=new.get(name):
            changes[name] = [old.get(name),new.get(name)]
    left,right = [{x.get('ref',x['id']):x for x in view.get('rows',[])} for view in (old,new)]
    changes['rows'] = [dict(previous=left.get(k),current=right.get(k))
                       for k in dict.fromkeys([*left,*right]) if left.get(k)!=right.get(k)]
    if old.get('record_preview')!=new.get('record_preview'):
        changes['merge'] = list(unified_diff((old.get('record_preview') or '').splitlines(),
                                             (new.get('record_preview') or '').splitlines(),lineterm=''))
    changes['versions'] = [k for k,v in old.get('versions',{}).items() if new.get('versions',{}).get(k)!=v]
    return changes


def write_initial(p,prepared,view,receipt,eid,state,writes):
    ctx,data,tasks,events,draft,stage = prepared
    path = p.state/'key-steps.json'
    stored = json.loads(writes[path]) if path in writes else S.load(p)
    original = ctx['tasks']
    for key in original.keys()-tasks.keys():
        stored.pop(key,None)
    for key,t in tasks.items():
        prior = original.get(key,{})
        if prior==t:
            continue
        # Materialise only approved changes. Derived UI data is never a draft store.
        if key not in stored:
            stored[key] = {k:v for k,v in prior.items() if k not in
                           ('detail','due','legacy_slot','status_label','pending','verify')}
        item = stored[key]
        for field,value in t.items():
            if field not in prior or prior[field]!=value:
                item[field]=value
        if eid:
            item['eid']=eid
        if t.get('done') and not prior.get('done'):
            item['completed_at']=C.ts_now()
            if state and t.get('stage') in state.get('followups',{}):
                state['followups'][t['stage']]['completed']=True
    if state:
        if ctx['eid'] and C.sha256_file(p.experiment_dir(eid)/C.RECORD_NAME)!=ctx['record']:
            raise C.SkillError('正文在提交时发生变化，请重新合并')
        writes[W.state_path(p,eid)]=C.json_text(state)
    if eid and ctx['plan']:
        owner = 'experiment/'+eid
        for k,pref in list(data['preferences'].items()):
            if pref['owner']==ctx['owner']:
                del data['preferences'][k]
                pref['owner']=owner
                data['preferences'][pref_key(owner,pref['work'])]=pref
        for history in data['history']:
            if history['owner']==ctx['owner']:
                history['owner']=owner
        receipt['owner']=owner
        for event in events.values():
            event['experiment']=eid
    agenda_path = p.state/'agenda.json'
    agenda = json.loads(writes[agenda_path]) if agenda_path in writes else A.items(p)
    receipt.update(eid=eid,record_version=state['record']['sha256'] if state else ctx['record'],
                   task_version=digest([list(stored),stored]),events=events,
                   originals={k:agenda.get(k) for k in events},missing=view['missing'])
    data['actions'][receipt['action_id']]=receipt
    if view.get('replaces'):
        data['actions'][view['replaces']].update(calendar='superseded',replacement=receipt['action_id'])
    result = {p.state/'planning.json':C.json_text(data)}
    if stored!=S.load(p):
        result[path]=C.json_text(stored)
    return result


def outcome(receipt, **extra):
    result = {k:receipt.get(k) for k in ('action_id','eid','record','steps','todo','calendar','progress','scope')}
    result.update(external='未同步',status='pending' if result['calendar']=='pending' else 'done')
    result.update(extra)
    return result


def finish_calendar(p,data,action):
    receipt = data['actions'][action]
    if receipt['calendar']!='pending':
        return outcome(receipt)
    actual = A.items(p)
    todo,conflicts = {},[]
    zone,busy,missing = L.calendars(p)
    for k,e in receipt['events'].items():
        if actual.get(k)==e:
            continue
        current = actual.get(k) or {}
        if A.locked(current) and L.times(current)!=L.times(e):
            conflicts.append(dict(id=k,reason='日期已锁定，请重新核对改期',current=L.times(current)))
            continue
        if actual.get(k)!=receipt['originals'][k]:
            conflicts.append(dict(id=k,reason='原事项已变化或结果待核对',current=L.times(actual.get(k,{}))))
            continue
        original = receipt['originals'][k]
        # Automatic half-day slots were chosen from free periods. Recheck
        # that invariant on recovery without changing explicit time choices.
        occupied=busy.overlaps(e,k)
        if e.get('period') and e.get('time_source')=='planning':
            occupied=bool(busy[L.interval(e,zone)[0]]-{k})
        if missing!=receipt['missing'] or (L.times(original or {})!=L.times(e) and occupied):
            conflicts.append(dict(id=k,reason='占用或检查范围变化',proposed=L.times(e)))
        todo[k]=e
    if todo:
        tasks = S.load(p)
        if digest([list(tasks),tasks])!=receipt['task_version']:
            conflicts.append(dict(reason='待办已修改'))
        if receipt['eid'] and C.sha256_file(p.experiment_dir(receipt['eid'])/C.RECORD_NAME)!=receipt['record_version']:
            conflicts.append(dict(reason='正文已修改'))
    if conflicts:
        return outcome(receipt,status='reconfirm',differences=conflicts)
    receipt.update(calendar='saved')
    writes = {p.state/'planning.json':C.json_text(data)}
    if todo:
        actual.update(todo)
        writes[p.state/'agenda.json']=C.json_text(actual)
    W.action_transaction(p,writes)
    return outcome(receipt)


def resume_locked(p,action):
    data = ledger(p)
    receipt = data['actions'][action]
    try:
        if receipt['record']=='saved':
            saved = D.read(G.receipt_path(p,action))
            if not saved or saved['experiment']!=receipt['eid']:
                return outcome(receipt,status='review',reason='请查证阶段回执')
            if saved['status']=='record_saved':
                G.continue_action(p,saved)
        result = finish_calendar(p,data,action)
        if receipt['record']=='saved':
            result['inventory_status']=saved['status']
        return result
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
        # A response may have been lost after the transaction became durable.
        return outcome(ledger(p)['actions'][action],status='review',reason=str(exc))


def recover(p,action):
    with C.FileLock(p.state/'workflow.lock'):
        W.recover_actions(p)
        D.guard(p)
        return resume_locked(p,action)


def confirm(p,r,old,decision,*,inventory_hash=None,merge_hash=None):
    if decision=='取消':
        return dict(status='cancelled')
    if decision=='修改后再预览':
        return preview(p,r)
    scope = {'确认':'all','只存记录':'record','只排期':'schedule'}[decision]
    if old.get('status')!='preview' or not old.get('token'):
        raise C.SkillError('请先核对当前预览')
    action = r['action_id']
    if action not in ledger(p)['actions']:
        try:
            current = preview(p,r)
        except (C.SkillError,KeyError) as exc:
            return dict(status='reconfirm',differences=dict(review=str(exc)),choices=r.get('choices',{}))
        if current.get('token')!=old['token']:
            return dict(status='reconfirm',differences=differences(old,current),preview=current)
        if (scope!='schedule' and current['facts'] and current['manual_edit']
                and merge_hash!=current['versions']['record']):
            return dict(status='merge_required',record=current['versions']['record'],merged=current['record_preview'])
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        existing = ledger(p)['actions'].get(action)
        if existing:
            if existing['token']!=old['token'] or existing['scope']!=scope or existing['input_hash']!=digest(r):
                raise C.SkillError('不得重解释已确认的动作')
            return resume_locked(p,action)
        if G.receipt_path(p,action).exists():
            raise C.SkillError('动作标识已用于阶段保存，请先核对回执')
        view,prepared = prepare(p,r,scope)
        current = view if scope=='all' else preview(p,r)
        if current.get('token')!=old['token']:
            return dict(status='reconfirm',differences=differences(old,current),preview=current)
        ctx,data,tasks,events,draft,stage = prepared
        if scope!='record' and (set(view['pending'])-{view['replaces']} or view.get('unresolved')):
            return dict(status='review',pending=view['pending'],reason='请先查证待恢复日程并逐项核对改期')
        if draft and ctx['manual_edit'] and merge_hash!=ctx['record']:
            return dict(status='merge_required',record=ctx['record'],merged=stage['record'])
        if not draft and scope=='record':
            return dict(status='no_facts')
        if not draft and inventory_hash:
            raise C.SkillError('排期不授权库存变更')
        receipt = dict(action_id=action,owner=ctx['owner'],scope=scope,token=old['token'],input_hash=digest(r),
                       progress=view['after'],record='saved' if draft else 'excluded',
                       steps='saved',todo='saved',calendar='pending' if events else 'unchanged')
        def initial(eid,state,writes):
            return write_initial(p,prepared,view,receipt,eid,state,writes)
        if draft:
            try:
                G.save(p,draft,stage['preview_hash'],decision,inventory_hash,planning_writes=initial)
            except (OSError,ValueError,RuntimeError) as exc:
                saved = ledger(p)['actions'].get(action)
                if not saved:
                    raise
                return outcome(saved,status='review',reason=str(exc))
        else:
            W.action_transaction(p,initial(ctx['eid'],None,{}))
        return resume_locked(p,action)


def revoke(p,key):
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        data = ledger(p)
        if data['preferences'].pop(key,None):
            W.action_transaction(p,{p.state/'planning.json':C.json_text(data)})
        return data['preferences']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',required=True)
    parser.add_argument('command',choices=['context','preview','confirm','recover','preferences','revoke','history'])
    args = parser.parse_args()
    try:
        p = C.Project(args.project)
        if args.command in ('preferences','history'):
            result = ledger(p)[args.command]
        else:
            data = json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))
            if args.command=='confirm':
                result = confirm(p,data['request'],data['preview'],data['decision'],
                                 inventory_hash=data.get('inventory_hash'),merge_hash=data.get('merge_hash'))
            elif args.command=='recover':
                result = recover(p,data['action_id'])
            elif args.command=='revoke':
                result = revoke(p,data['key'])
            else:
                result = (context if args.command=='context' else preview)(p,data)
        C.ok(result=result)
    except (RuntimeError,ValueError,KeyError,OSError,TypeError,AttributeError) as exc:
        C.die(str(exc),code='planning_error')


if __name__=='__main__':
    main()
