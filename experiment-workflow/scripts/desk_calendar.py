"""Local schedules use project wall time. View precision never mutates events."""
from datetime import date, datetime, timedelta
import uuid
import calendar
import _common as C
import calendar_bridge as B
import desk_workspace as D

KINDS = ('实验计划','会议','采购','仪器预约')
PERIODS = ('上午','下午')


def items(p):
    return D.read(p.state/'agenda.json',{})


def locked(item):
    return item.get('locked') is True


def window(day,mode):
    if mode=='月':
        return [d for week in calendar.Calendar().monthdatescalendar(day.year,day.month) for d in week]
    if mode=='周':
        day -= timedelta(days=day.weekday())
    return [day+timedelta(days=i) for i in range(7 if mode=='周' else 1)]


def timing(zone,day,period=None,time=None,end=None,minutes=None):
    B.tz(zone)
    start_day = date.fromisoformat(day)
    if minutes not in (None,''):
        if end or not time or period or not str(minutes).isdigit() or int(minutes)<=0:
            raise C.SkillError('请填写开始时间，并选择结束时间或正整数分钟数')
        end=(datetime.fromisoformat(day+'T'+time)+timedelta(minutes=int(minutes))).isoformat(timespec='minutes')
    if period in PERIODS and not time and not end:
        return dict(date=day,period=period,timezone=zone)
    if period or not time or not end:
        raise C.SkillError('请选择上午、下午或完整起止时刻')
    start = datetime.fromisoformat(day+'T'+time)
    finish = datetime.fromisoformat(end if 'T' in end else day+'T'+end)
    if start.tzinfo or finish.tzinfo or finish<=start or start.date()!=start_day:
        raise C.SkillError('请按项目时区填写起止时刻，跨日请给出结束日期')
    return dict(date=day,time=time,end=finish.isoformat(timespec='minutes'),timezone=zone)


def put(p,title,kind,slot,previous=None,experiment=None,stage=None,key=None):
    if not title.strip() or kind not in KINDS:
        raise C.SkillError('缺少标题或类型无效')
    if kind=='实验计划':
        previous_eid=(previous or {}).get('experiment')
        D.require_eid(p,experiment or previous_eid)
        if previous_eid and experiment and previous_eid!=experiment:
            raise C.SkillError('原日程与目标实验编号不一致')
    if experiment:
        state = D.W.peek_state(p,experiment)
        if stage and stage not in state['followups']:
            raise C.SkillError('找不到该阶段待办')
    previous = previous or {}
    uid = previous.get('id') or key or uuid.uuid4().hex
    if stage:
        uid = C.sha256_text(f'{experiment}/{stage}')
    fields = timing(p.cfg.get('timezone','Asia/Shanghai'),slot['date'],slot.get('period'),slot.get('time'),slot.get('end'),slot.get('minutes'))
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        all_items = items(p)
        current = all_items.get(uid,{})
        if locked(current) and fields['date'] != current['date']:
            raise C.SkillError('日期已锁定，请先解锁')
        item = {k:v for k,v in previous.items() if k not in ('date','period','time','end','timezone')}
        item.update(fields,id=uid,title=title.strip(),kind=kind,calendar=D.identity(p),time_source='manual',
                    experiment=experiment or previous.get('experiment'),stage=stage or previous.get('stage'))
        if current and dict(item,sync=current.get('sync'))==current:
            return current
        if current!=previous:
            raise C.SkillError('排期已变化，请刷新')
        if current:
            import desk_steps as S
            S.shift(all_items,S.load(p),uid,S.slot_start(fields)-S.slot_start(current),project=p)
        item['sync'] = 'pending'
        all_items[uid] = item
        D.save(p.state/'agenda.json',all_items)
        return item


def move(p,item,target):
    shift = target-date.fromisoformat(item['date'])
    slot = dict(item,date=target.isoformat())
    if item.get('end'):
        slot['end'] = (datetime.fromisoformat(item['end'])+shift).isoformat(timespec='minutes')
    return put(p,item['title'],item['kind'],slot,item)


def cancel(p,item):
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        events = items(p)
        if events.get(item['id'])!=item:
            raise C.SkillError('事项已变化')
        events[item['id']]['cancelled'] = True
        D.save(p.state/'agenda.json',events)


def start(p,item,home):
    import desk_records as E
    item = items(p)[item['id']]
    if item.get('cancelled') or item['kind']!='实验计划':
        raise C.SkillError('该事项不能开始实验')
    if item.get('experiment'):
        return E.open_existing(p,item['experiment'])
    item=items(p).get(item.get('plan'),item)
    s = E.fresh(p,item.get('template'),item.get('template_version'))
    s['id'] = C.sha256_text(D.identity(p)+'/'+item['id'])
    path = E.recovery(home,s)
    if path.exists():
        return D.read(path)
    s['entry']['agenda_id'] = item['id']
    s['text'] = s['text'].replace('## 目的\n','## 目的\n'+item['title']+'\n',1)
    D.save(path,s)
    return s


def check_plan(p,data):
    events = items(p)
    item = events.get(data['agenda_id'])
    if not item or item.get('cancelled') or item.get('experiment') or item['kind']!='实验计划':
        raise C.SkillError('实验计划已关联、取消或不可用，请重新打开')
    return events


def sync_status(p,item):
    if item.get('period'):
        return '仅本地 · 半天无明确时刻，可编辑为小时后再同步'
    cfg = B.binding(p)
    if cfg.get('status')!='ready':
        return '仅本地' if cfg.get('status')=='local' else '未连接 · 请在宿主中选择日历'
    return item.get('sync','pending')


def _times(item):
    return {k:item[k] for k in ('date','time','end','timezone')}


def bind_existing(p,uid,remote_id,reply):
    """Explicit host-only adoption of a verified event. No remote writes."""
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        events=items(p)
        item=events[uid]
        cfg=B.binding(p)
        binding=[cfg.get('provider'),cfg.get('calendar_id')]
        event=reply.get('event') or {}
        if (cfg.get('status')!='ready' or binding!=[reply.get('provider'),reply.get('calendar_id')]
                or item.get('binding',binding)!=binding or item.get('calendar')!=D.identity(p)):
            raise C.SkillError('请核对项目和目标日历')
        if (reply.get('ok') is not True or not reply.get('tool_call_id')
                or not isinstance(remote_id,str) or not remote_id.strip() or event.get('id')!=remote_id
                or event.get('cancelled') is not False):
            raise C.SkillError('须提供指定事件的有效读取回执')
        if (item.get('period') or item.get('cancelled') or item.get('inflight')
                or item.get('remote_id',remote_id)!=remote_id):
            raise C.SkillError('请核对本地时段、同步状态及已有绑定')
        if any(k!=uid and e.get('binding',binding)==binding and e.get('remote_id')==remote_id
               for k,e in events.items()):
            raise C.SkillError('远端事件已关联其他日程')
        when=_times(item)
        if event.get('timing')!=when:
            raise C.SkillError('远端时间与本地排期不一致，请核对')
        result=dict(status='synced',remote_id=remote_id)
        if item.get('remote_id')==remote_id and item.get('baseline')==when and item.get('sync')=='synced':
            return result
        item.pop('absent',None)
        item.pop('checked',None)
        item.update(binding=binding,remote_id=remote_id,baseline=when,sync='synced')
        item.setdefault('receipts',[]).append(dict(operation='bind_existing',tool_call_id=reply['tool_call_id'],
            remote_id=remote_id,subject=event.get('subject'),timing=when,status='synced',at=C.ts_now()))
        D.save(p.state/'agenda.json',events)
        return result


def request(p,uid,decision=None):
    """Host calls once per operation. Never infer a remote receipt from local files."""
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        events = items(p)
        item = events[uid]
        cfg = B.binding(p)
        if item.get('cancelled') or item.get('period') or cfg.get('status')!='ready':
            return {'status':'local','reason':sync_status(p,item)}
        binding = [cfg['provider'],cfg['calendar_id']]
        if item.get('binding',binding)!=binding:
            raise C.SkillError('事项已绑定其他日历')
        old = item.get('inflight')
        if old:
            return {'status':'awaiting_receipt','request_id':old['id']}
        marker = B.marker(C.sha256_text(item['calendar']+'/'+uid))
        payload = dict(marker=marker)
        local = _times(item)
        if not item.get('remote_id'):
            op = 'create' if item.pop('absent',False) else 'find'
        else:
            payload['id'] = item['remote_id']
            op = 'read'
            remote = item.get('checked')
            if remote:
                previous = item.get('baseline')
                if locked(item) and remote['date'] != local['date'] and decision != 'local':
                    return {'status':'conflict','remote':remote,'local':local,'locked':True}
                if remote!=local and remote!=previous and local!=previous and decision not in ('remote','local'):
                    return {'status':'conflict','remote':remote,'local':local}
                if remote==local or decision=='remote' or (local==previous and decision!='local'):
                    item.update(remote,baseline=remote,sync='synced')
                    item.pop('checked')
                    D.save(p.state/'agenda.json',events)
                    return {'status':'synced','remote_id':item['remote_id']}
                op = 'update'
                payload['expected'] = item.pop('checked')
        if op in ('create','update'):
            payload['timing'] = local
            if op=='create':
                payload.update(subject=item['title'],body=marker)
        req = dict(id=uuid.uuid4().hex,operation=op,provider=binding[0],calendar_id=binding[1],payload=payload)
        item.update(binding=binding,inflight=req,sync='inflight')
        D.save(p.state/'agenda.json',events)
        return {'status':'dispatch','request':req}


def receipt(p,uid,reply):
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        events = items(p)
        item = events[uid]
        req = item.get('inflight')
        if not req or reply.get('request_id')!=req['id'] or not reply.get('tool_call_id'):
            raise C.SkillError('须提供与当前日历动作匹配的宿主回执')
        op = req['operation']
        item.pop('inflight')
        item['sync'] = 'pending'
        if reply.get('ok') is not True:
            item.pop('checked',None)
            item.pop('absent',None)
            item['sync'] = 'uncertain'
        elif op=='find':
            hits = reply.get('matches')
            if not reply.get('lookup_complete') or not isinstance(hits,list) or len(hits)>1:
                raise C.SkillError('须完整查重并核对唯一匹配')
            if hits:
                if not hits[0].get('id') or req['payload']['marker'] not in hits[0].get('body',''):
                    raise C.SkillError('匹配项缺少原始标识')
                item['remote_id'] = hits[0]['id']
            else:
                item['absent'] = True
        else:
            event = reply['event']
            if not event.get('id') or event['id']!=item.get('remote_id',event['id']):
                raise C.SkillError('远端标识不一致')
            slot = event['timing']
            when = timing(item['timezone'],slot['date'],time=slot['time'],end=slot['end'])
            if slot.get('timezone')!=item['timezone']:
                raise C.SkillError('须先换算为项目时区')
            if op=='read':
                item['checked'] = when
            else:
                if when!=req['payload']['timing'] or req['payload']['marker'] not in event.get('body',''):
                    raise C.SkillError('回读标识或时刻与请求不一致')
                item.update(remote_id=event['id'],baseline=when)
                if not item.get('period') and _times(item)==when:
                    item['sync']='synced'
        item.setdefault('receipts',[]).append(dict(request_id=req['id'],operation=op,
            tool_call_id=reply['tool_call_id'],status=item['sync'],at=C.ts_now()))
        D.save(p.state/'agenda.json',events)
        return {'status':item['sync'],'remote_id':item.get('remote_id')}


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description='供已连接的日历宿主调用')
    parser.add_argument('project')
    parser.add_argument('event')
    parser.add_argument('--receipt',type=C.Path)
    parser.add_argument('--decision',choices=['local','remote'])
    parser.add_argument('--bind-existing',metavar='REMOTE_ID')
    args = parser.parse_args()
    project = C.Project(args.project)
    if args.bind_existing is not None:
        if not args.receipt or args.decision:
            parser.error('--bind-existing 仅接受已有事件的读取回执')
        C.emit(bind_existing(project,args.event,args.bind_existing,D.read(args.receipt)))
    else:
        C.emit(receipt(project,args.event,D.read(args.receipt)) if args.receipt else
               request(project,args.event,args.decision))
