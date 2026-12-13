"""Administrative animal register and date-only local calendar."""
from datetime import date, timedelta
from graphlib import TopologicalSorter, CycleError
import _common as C
from desk_stock import digest


def ids(raw):
    return list(dict.fromkeys(C.safe_id(x.strip()) for x in raw.replace('，',',').split(',') if x.strip()))


def number(value):
    if not str(value).isdigit() or not 0 <= int(value) <= 999999:
        raise C.SkillError('请填写非负整数')
    return int(value)


def order(edges):
    try:
        return list(TopologicalSorter(edges).static_order())
    except CycleError:
        raise C.SkillError('关系不能成环') from None


def register(data,a):
    animals,lots = data['animals'],data['litters']
    key = C.safe_id(a['id'])
    action = a['action']
    project = a['project']
    links = dict(project=project,experiment=a.get('experiment',''),sample=a.get('sample',''))
    if action=='litter':
        total = number(a['total'])
        lot = dict(id=key,total=total,**links)
        if not total or lots.setdefault(key,lot)!=lot:
            raise C.SkillError('数量应为正数，已有窝次不能覆盖')
    elif action=='batch':
        lot = lots[key]
        batch = ids(a['numbers'])
        if not batch:
            raise C.SkillError('缺少个体编号')
        for sid in batch:
            row = animals.setdefault(sid,dict(id=sid,litter=key,parents=[],history=[],**links))
            if row['litter']!=key:
                raise C.SkillError('个体编号已属于其他窝次')
        if sum(x['litter']==key for x in animals.values())>lot['total']:
            raise C.SkillError('编号数量超过登记总数')
    elif action=='profile':
        row = animals[key]
        parents = ids(a.get('parents',','.join(row['parents'])))
        if len(parents)>2 or set(parents)-animals.keys():
            raise C.SkillError('请填写已登记的亲本编号，未知留空')
        row['parents'] = parents
        order({k:v['parents'] for k,v in animals.items()})
        for field in ('strain','sex','birth','genotype','status','experiment','sample','cage'):
            if field in a:
                if field=='birth' and a[field]:
                    date.fromisoformat(a[field])
                row[field] = a[field]
        if not row['history'] or row['history'][-1]['cage']!=row.get('cage','') or any(
                row['history'][-1][k]!=row.get(k,'') for k in ('experiment','sample')):
            row['history'].append(dict(at=C.ts_now(),project=project,cage=row.get('cage',''),
                                       previous=row['history'][-1]['cage'] if row['history'] else '',
                                       experiment=row.get('experiment',''),sample=row.get('sample','')))
    else:
        raise C.SkillError('未知登记操作')


def move(events,key,target):
    root = events[key]
    day = date.fromisoformat
    delta = (day(target)-day(root['date'])).days
    if not delta:
        return
    if root['locked'] or root['done']:
        raise C.SkillError('已锁定或已发生，不能改期')
    root['date'] = target
    root['conflict'] = ''
    for parent in root['after']:
        root['after'][parent] = (day(target)-day(events[parent]['date'])).days
    if delta<0:
        return
    moved = {key}
    for sid in order({k:v['after'] for k,v in events.items()}):
        row = events[sid]
        parents = moved.intersection(row['after'])
        if not parents or row['done']:
            continue
        due = min(day(row['date'])+timedelta(days=delta),
                  max(day(events[p]['date'])+timedelta(days=row['after'][p]) for p in parents))
        if due<=day(row['date']):
            continue
        if row['locked']:
            row['conflict'] = '日期已锁定，依赖要求顺延至 '+str(due)
            continue
        row.update(date=str(due),conflict='')
        moved.add(sid)


def calendar(data,a):
    events,rules = data['events'],data['rules']
    key = C.safe_id(a['id'])
    action = a['action']
    if action=='rule':
        rule = dict(id=key,trigger=a['trigger'].strip(),title=a['title'].strip(),
                    days=number(a['days']),mode=a.get('mode','auto'))
        if not rule['title'] or not rule['trigger'] or rule['mode'] not in ('auto','preview'):
            raise C.SkillError('请检查规则名称、触发类型和写入模式')
        rules[key] = rule
    elif action=='event':
        day = date.fromisoformat(a['date'])
        members = ids(a.get('members',''))
        parents = ids(a.get('after',''))
        if set(members)-data['animals'].keys() or any(
                p not in events or events[p]['preview'] or events[p]['cancelled'] for p in parents):
            raise C.SkillError('请核对个体和已确认的前置事项')
        trigger = a['trigger'].strip()
        if not trigger or not a['title'].strip():
            raise C.SkillError('缺少事件名称或类型')
        event = dict(id=key,date=str(day),trigger=trigger,title=a['title'],members=members,
                     project=a['project'],experiment=a.get('experiment',''),sample=a.get('sample',''),
                     after={p:(day-date.fromisoformat(events[p]['date'])).days for p in parents},
                     locked=False,done=a.get('done') is True,preview=False,cancelled=False)
        token = digest(event)
        event['token'] = token
        if events.setdefault(key,event).get('token')!=token:
            raise C.SkillError('事件编号已使用')
        for rule in rules.values():
            if rule['trigger']==trigger:
                sid = 'auto_'+digest([key,rule['id']])
                due = date.fromisoformat(events[key]['date'])+timedelta(days=rule['days'])
                events.setdefault(sid,dict(event,id=sid,rule=rule['id'],title=rule['title'],
                                           date=str(due),preview=rule['mode']=='preview',done=False,
                                           after={key:rule['days']},token=None))
    elif action=='move':
        move(events,key,a['date'])
    elif action in ('confirm','cancel'):
        row = events[key]
        if row['preview']:
            row.update(preview=False,cancelled=action=='cancel')
    elif action=='lock':
        events[key]['locked'] = a['locked'] is True
        if not events[key]['locked']:
            events[key]['conflict'] = ''
            for parent in events[key]['after']:
                events[key]['after'][parent] = (date.fromisoformat(events[key]['date'])-
                                                date.fromisoformat(events[parent]['date'])).days
    elif action=='done' and not events[key]['preview']:
        events[key]['done'] = True
    else:
        raise C.SkillError('未知日程操作')
