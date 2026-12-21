"""Project-local half-day planning. Wall-time boundaries never become execution times."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path

import _common as C
import desk_calendar as A
import desk_workspace as D
import desk_steps as S


def half(dt):
    return dt.date().toordinal()*2 + int(dt.hour>=12)


def slot(index, zone):
    return A.timing(zone,date.fromordinal(index//2).isoformat(),A.PERIODS[index%2])


def bounds(e, zone):
    tz = A.B.tz(e.get('timezone') or zone)
    start = S.slot_start(e).replace(tzinfo=tz)
    if e.get('end'):
        end = datetime.fromisoformat(e['end']).replace(tzinfo=tz)
    elif e.get('minutes'):
        end = start + timedelta(minutes=e['minutes'])
    else:
        end = start + timedelta(hours=12 if e.get('period') else 24)
    if end<=start:
        raise C.SkillError('请核对日历起止时间')
    target = A.B.tz(zone)
    return start.astimezone(target),end.astimezone(target)


def interval(e,zone):
    start,end=bounds(e,zone)
    return half(start),half(end-timedelta(microseconds=1))


def precise(e):
    return not e.get('period') and e.get('time') and (e.get('end') or e.get('minutes'))


class Busy(defaultdict):
    """Index half-days and retain anonymous intervals for exact requests."""
    def __init__(self,zone):
        super().__init__(set)
        self.zone=zone
        self.intervals=[]

    def reserve(self,e,key):
        lo,hi=interval(e,self.zone)
        # Keep half-day load for automatic suggestions, separate from conflicts.
        if precise(e):
            self.intervals.append((*bounds(e,self.zone),key))
        for i in range(lo,hi+1):
            self[i].add(key)

    def overlaps(self,e,key):
        if not precise(e):
            return False
        start,end=bounds(e,self.zone)
        return any((k is None or k!=key) and a<end and start<b for a,b,k in self.intervals)


def calendars(p):
    """Do not return remote project identity, titles, participants or sample metadata."""
    zone = p.cfg.get('timezone','Asia/Shanghai')
    busy = Busy(zone)
    missing = 0
    home = getattr(p,'workbench_home',None) or D.home()
    try:
        cfg = D.read(home/'workbench.json')
        roots = cfg['roots'] if cfg is not None else {
            str(i):path for i,path in enumerate(D.read(home/'layout.json',{}).get('projects',[]))}
        if not isinstance(roots,dict):
            raise ValueError('登记信息不可读')
    except (ValueError,OSError,KeyError,TypeError):
        roots,missing = {},1
    seen = {p.root}
    def collect(project, local):
        items = A.items(project)
        for key,e in items.items():
            if e.get('cancelled') or not e.get('date'):
                continue
            busy.reserve(dict(e,timezone=e.get('timezone') or project.cfg.get('timezone','Asia/Shanghai')),key if local else None)
        # Legacy stage schedules may predate the local agenda.
        for f in project.experiments.glob('*/'+C.STATE_DIR+'/workflow.json'):
            eid = f.parent.parent.name
            for note in D.read(f,{}).get('followups',{}).values():
                key = C.sha256_text(eid+'/'+note['id'])
                e = note.get('schedule') or {}
                if key in items or not e.get('date') or note.get('cancelled'):
                    continue
                busy.reserve(dict(e,timezone=e.get('timezone') or project.cfg.get('timezone','Asia/Shanghai')),key if local else None)
    collect(p,True)
    for key,path in roots.items():
        try:
            root = Path(path).resolve()
            if root in seen:
                continue
            other = C.Project(root)
            if (cfg is not None and D.identity(other)!=key) or (other.state/'workflow-transaction.json').exists():
                raise C.SkillError('项目待核对')
            collect(other,False)
            seen.add(root)
        except (RuntimeError,ValueError,OSError,KeyError,TypeError,AttributeError,OverflowError):
            missing += 1
    return zone,busy,missing


def times(e):
    return {k:e[k] for k in ('date','period','time','end','timezone','minutes') if k in e}


def order(tasks):
    # Keep manual ordering among ready steps. Never break cycles by guessing.
    pending = {k:t for k,t in tasks.items() if not S.finished(t)}
    known = {k for k,t in tasks.items() if t.get('done')}
    while pending:
        key = next((k for k,t in sorted(pending.items(),key=lambda pair:pair[1].get('priority',4)) if not t.get('branch_pending')
                    and set(t.get('depends',[]))<=known),None)
        if key is None:
            for k,t in pending.items():
                yield k,t,'分支未定、缺少前置或依赖循环'
            break
        yield key,pending.pop(key),None
        known.add(key)


def similar(a,b):
    a,b = ''.join(a.split()),''.join(b.split())
    return a==b or (min(len(a),len(b))>=2 and
                    SequenceMatcher(None,a,b).find_longest_match(0,len(a),0,len(b)).size>=2)


def candidates(events,tasks,t,ctx):
    linked = {x.get('event') for x in tasks.values()}
    linked.update(k for x in tasks.values() for k in x.get('slots',{}).values())
    return [dict(id=k,title=e['title'],experiment=e.get('experiment'),plan=e.get('plan'),
                 samples=e.get('scope',[]),time=times(e))
            for k,e in events.items() if k not in linked and not e.get('cancelled')
            and not e.get('done')
            and e.get('experiment')==ctx['eid'] and e.get('plan')==ctx['plan']
            and e.get('kind') in ('实验计划','待办') and similar(e['title'],t['title'])]


def conditions(tasks,t,sample):
    return [k for k in t.get('depends',[]) if not tasks.get(k,{}).get('done')
            and not (sample and tasks.get(k,{}).get('samples',{}).get(sample)=='完成')]


def schedule(p,ctx,tasks,r,agenda=None):
    zone,busy,missing = calendars(p)
    events = A.items(p) if agenda is None else agenda
    if agenda is not None:
        for key,event in agenda.items():
            if not event.get('cancelled'):
                busy.reserve(event,key)
    first = (interval(r['start'],zone)[0] if r.get('start')
             else half(datetime.now(A.B.tz(zone))))
    rows, writes, groups, ready, affected = [], {}, {}, {}, set()
    blocked = set()
    delay = r.get('delay',{}) if r['kind']=='delay' else {}
    if r['kind']=='delay' and (not delay or not set(delay)<=tasks.keys()):
        raise C.SkillError('请明确延期的工作及最早可安排日期')
    for key,t,error in order(tasks):
        deps = t.get('depends',[])
        if error or blocked.intersection(deps):
            blocked.add(key)
            rows.append(dict(id=key,title=t['title'],review=error or '先核对前置安排',selected=False))
            continue
        samples = [s for s,v in t.get('samples',{}).items() if v=='待执行']
        grouped = bool(t.get('allow_groups') and samples and not t.get('event'))
        scopes = samples if grouped else [None]
        for sample in scopes:
            ref = key if not sample else key+'/'+sample
            event = t.get('slots',{}).get(sample) if sample else t.get('event')
            old = events.get(event) or t.get('legacy_slot') or {}
            cond = conditions(tasks,t,sample)
            row = dict(id=key,ref=ref,title=t['title'],scope=[sample] if sample else samples,
                       depends=deps,verify=cond,original=times(old),selected=False,
                       basis=t.get('basis') or dict(source='context',reason='当前方案或阶段待办'))
            rows.append(row)
            if event in events and events[event].get('experiment')!=ctx['eid']:
                row.update(review='原日程实验编号不符，请核对实验编号和实验目的')
                blocked.add(key)
                continue
            if event and event not in events and not r.get('replaces'):
                row.update(review='日程关联待恢复',event=event)
                blocked.add(key)
                continue
            if not event and (t.get('unscheduled') or events.get(key,{}).get('cancelled')) and ref not in r.get('times',{}):
                row.update(review='原安排已取消，请核对是否另排')
                blocked.add(key)
                continue
            if not old:
                matches = candidates(events,tasks,t,ctx)
                choice = r.get('links',{}).get(ref)
                if (matches or choice) and choice!='new':
                    match = next((x for x in matches if x['id']==choice),None)
                    if not match or match['experiment'] not in (None,ctx['eid']) or match['plan'] not in (None,ctx['plan']):
                        row.update(review='核对归属、范围与时间，选择关联或另建',matches=matches)
                        blocked.add(key)
                        continue
                    event,old = choice,events[choice]
                    row.update(link=choice,original=times(old),selected=True)
            earliest = first
            for dep in cond:
                earliest = max(earliest,ready.get((dep,sample),ready.get((dep,None),first-1))+1)
            if r.get('automatic') and t.get('hold'):
                row.update(review='待前置条件或时间依据')
                blocked.add(key)
                continue
            if r.get('automatic') and old:
                for dep in cond:
                    prior=events.get(tasks[dep].get('event'))
                    if prior and dep in affected:
                        gap=interval(old,zone)[0]-interval(prior,zone)[1]
                        earliest=max(earliest,ready.get((dep,None),first-1)+gap)
            if key in delay:
                earliest = max(earliest,interval(delay[key],zone)[0])
            if key in delay or affected.intersection(deps):
                affected.add(key)
            requested = r.get('times',{}).get(ref)
            if requested:
                requested=A.timing(zone,requested['date'],requested.get('period'),requested.get('time'),
                                   requested.get('end'),requested.get('minutes'))
                earliest = max(earliest,interval(requested,zone)[0])
            lo,hi = interval(old,zone) if old else (None,None)
            change = bool(old and ((key in affected and lo<earliest) or requested and
                          (lo!=earliest or any(requested.get(k)!=old.get(k) for k in ('period','time','end')))))
            if old and not change:
                row.update(event=event,proposed=times(old),reason='保留原安排')
                ready[key,sample] = hi
                if not row.get('link'):
                    continue
                target = old
            else:
                if A.locked(old):
                    row.update(review='日期已锁定，与改期冲突，请先核对',locked=True,
                               event=event,proposed=times(old))
                    blocked.add(key)
                    continue
                if event and sum(x.get('event')==event for x in tasks.values())>1:
                    row.update(review='共用安排需协调',event=event,proposed=times(old))
                    blocked.add(key)
                    continue
                group = (t.get('group'),t.get('stage_key'),sample)
                merge = groups.get(group) if group[0] and not t.get('split') and not old else None
                if merge and merge[0]>=earliest and not requested and not writes[merge[1]].get('time'):
                    index,event = merge
                else:
                    index = earliest
                    ignore = {event} if event else set()
                    exact = requested and requested.get('time') and interval(requested,zone)[0]==index
                    if exact and busy.overlaps(requested,event):
                        index+=1
                        exact=False
                    fixed_half = requested and requested.get('period')
                    while not exact and not fixed_half and (busy[index]-ignore or (
                            r.get('automatic') and not requested and
                            slot(index,zone)['period'] not in r.get('periods',A.PERIODS))):
                        index += 1
                    if (t.get('inherited') or t.get('plan')==key) and not sample and key not in events:
                        event = key
                    event = event or C.sha256_text(ctx['owner']+'/'+ref+'/'+r['action_id'])
                target = slot(index,zone)
                if requested and requested.get('time') and interval(requested,zone)[0]==index:
                    target = A.timing(zone,requested['date'],time=requested['time'],end=requested['end'])
                row.update(event=event,proposed=target,selected=True,
                           reason='延期或前置时间冲突' if change else '最近可用半天')
                if index>earliest and not merge:
                    row['occupied_from'] = slot(earliest,zone)
                if t.get('deadline') and index>=interval(t['deadline'],zone)[0]:
                    row.update(late=True,risk='已晚于截止要求，请协调占用或截止时间',deadline=t['deadline'],
                               selected=ref in r.get('late',[]) and row['selected'])
                if requested and interval(requested,zone)[0]!=index:
                    row.update(alternate=True,risk='指定时间不可用，需确认替代时间',selected=ref in r.get('alternate',[]) and row['selected'])
                if ref in r.get('omit',[]):
                    row['selected']=False
                if not row['selected']:
                    blocked.add(key)
                    continue
                if group[0] and not t.get('split') and not old:
                    groups[group] = (index,event)
                ready[key,sample] = interval(target,zone)[1]
                busy.reserve(target,event)
            if sample:
                t.setdefault('slots',{})[sample] = event
            else:
                t['event'] = event
            item = writes.setdefault(event,{k:v for k,v in old.items() if k not in times(old)})
            item.update(times(target),id=event,experiment=ctx['eid'],plan=ctx['plan'],calendar=ctx['project'],
                        kind=old.get('kind','实验计划'),title=old.get('title',t['title']),sync='pending',
                        time_source=old.get('time_source','manual') if row.get('link') else
                                    'manual' if requested else 'planning')
            if sample:
                item['scope'] = [sample]
            if t.get('stage'):
                item['stage']=t['stage']
            if not old and group[0] and not t.get('split'):
                item['title']=group[0]
        ends = [v for (k,_),v in ready.items() if k==key]
        if ends:
            ready[key,None]=max(ends)
    return dict(rows=rows,missing=missing,coverage='忙闲检查范围不完整' if missing else '已检查登记项目',
                timezone=zone),writes
