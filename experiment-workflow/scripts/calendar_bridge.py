"""Host calendar action protocol. This module never calls a remote service itself."""
from __future__ import annotations
import argparse
import copy
import json
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path
import _common as C
import workflow as W

CAPABILITIES = {'create', 'read', 'find', 'update'}


def validate_config(cfg):
    if not isinstance(cfg, dict): return ['calendar 须为映射']
    errors = []
    if set(cfg) - {'provider', 'calendar_id', 'capabilities', 'timezone', 'status'}:
        errors.append('日历配置仅保存服务和能力，不接受凭据或未知字段')
    if cfg.get('status') == 'ready' and (not isinstance(cfg.get('provider'), str) or not cfg.get('provider') or
                                        not isinstance(cfg.get('calendar_id'), str) or not cfg.get('calendar_id') or
                                        not CAPABILITIES.issubset(set(cfg.get('capabilities') or []))):
        errors.append('日历连接缺少目标或 create/read/find/update 能力')
    try: tz(cfg.get('timezone', 'Asia/Shanghai'))
    except C.SkillError as exc: errors.append(str(exc))
    return errors


def tz(name):
    if name == 'Asia/Shanghai': return timezone(timedelta(hours=8))
    if name in ('UTC', 'Etc/UTC'): return timezone.utc
    try: return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise C.SkillError(f'时区不可用：{name}；请由宿主配置有效 IANA 时区') from exc


def binding(p):
    path = p.state / 'calendar.json'
    cfg = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else p.cfg.get('calendar') or {}
    cfg = dict(cfg)
    cfg.setdefault('timezone', p.cfg.get('timezone', 'Asia/Shanghai'))
    problems = validate_config(cfg)
    if problems: raise C.SkillError('；'.join(problems))
    return cfg


def onboarding(p):
    cfg = binding(p)
    return {'status': cfg.get('status', 'needs_setup'),
            'next_action': None if cfg.get('status') in ('ready','local') else 'choose_calendar_and_connect',
            'required_capabilities': sorted(CAPABILITIES),
            'guidance': '首次初始化可选择仅本地，或询问服务与目标日历，通过对应插件/MCP 完成连接和能力验证'}


def configure(p, provider, calendar_id, capabilities, time_zone='Asia/Shanghai'):
    if provider=='local':
        tz(time_zone)
        C.atomic_write_text(p.state/'calendar.json',C.json_text({'status':'local','timezone':time_zone}))
        return onboarding(p)
    cfg = {'provider': provider, 'calendar_id': calendar_id, 'capabilities': list(capabilities),
           'timezone': time_zone, 'status': 'ready'}
    problems = validate_config(cfg)
    if problems: raise C.SkillError('；'.join(problems))
    C.atomic_write_text(p.state / 'calendar.json', C.json_text(cfg))
    return onboarding(p)


def schedule_value(schedule, time_zone):
    schedule = schedule or {}
    if schedule.get('period'):
        if schedule['period'] not in ('上午','下午') or any(schedule.get(k) for k in ('time','end','minutes')):
            raise C.SkillError('请选择半天或精确时段')
        if not schedule.get('date'):
            return None,['date']
        from desk_calendar import timing
        return timing(time_zone,schedule['date'],schedule['period']),[]
    if schedule.get('end'):
        missing=[k for k in ('date','time') if not schedule.get(k)]
        if missing:
            return None,missing
        from desk_calendar import timing
        precise=timing(time_zone,schedule['date'],time=schedule['time'],end=schedule['end'],minutes=schedule.get('minutes'))
        zone=tz(time_zone)
        return dict(start=datetime.fromisoformat(precise['date']+'T'+precise['time']).replace(tzinfo=zone).isoformat(),
                    end=datetime.fromisoformat(precise['end']).replace(tzinfo=zone).isoformat(),timezone=time_zone),[]
    missing = [key for key in ('date', 'time', 'minutes') if schedule.get(key) is None or schedule.get(key) == '']
    if missing: return None, missing
    minutes = schedule['minutes']
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not math.isfinite(minutes) or minutes <= 0:
        raise C.SkillError('预计时长必须为正的有限分钟数')
    try:
        start = datetime.fromisoformat(f'{schedule["date"]}T{schedule["time"]}')
        if start.tzinfo is not None: raise ValueError('请使用本地日期时间并提供项目时区')
        start = start.replace(tzinfo=tz(time_zone))
    except (ValueError, TypeError) as exc: raise C.SkillError(f'排期日期或时间不合法：{exc}') from exc
    return {'start': start.isoformat(), 'end': (start + timedelta(minutes=minutes)).isoformat(),
            'timezone': time_zone}, []


def marker(followup_id): return 'experiment-workflow:' + followup_id


def event_body(eid, item):
    rows = [marker(item['id']), f'实验：{eid}', f'阶段：{item["stage"]}',
            '样品：' + '、'.join(item['samples']), '记录：' + item['record'], '后续内容：']
    rows.extend('- ' + text for text in item.get('remaining', []))
    rows.extend('- 待补：' + text for text in item.get('missing', []))
    return '\n'.join(rows)


def enqueue(state, eid, stage_id, title, samples, remaining, missing=()):
    # Stable stage identity; sample membership changes update the existing item.
    fid = C.sha256_text(f'{eid}:{stage_id}')[:24]
    old = state['followups'].get(fid, {})
    item = {**old, 'id': fid, 'stage': stage_id, 'title': title, 'samples': sorted(set(samples)),
            'remaining': list(remaining), 'missing': list(missing),
            'record': f'实验/{eid}/{C.RECORD_NAME}', 'completed': not remaining and not missing}
    if not item['completed']:
        item.pop('completed_at',None)
    elif not old.get('completed'):
        item['completed_at']=C.ts_now()
    revision = C.sha256_text(C.json_text({k: item[k] for k in ('samples', 'remaining', 'missing', 'completed')}))
    if revision != old.get('revision'):
        item.update(revision=revision, sync_status='pending', read_revision=None)
    state['followups'][fid] = item
    return item


def prepare(p, eid, fid, schedule=None):
    state = W.read_state(p, eid)
    item = state['followups'].get(fid)
    if not item: raise C.SkillError('未知日历待办')
    cfg = binding(p)
    if item.get('inflight'):
        return {'status':'awaiting_receipt','request':item['inflight']}
    import desk_calendar as A
    import desk_workspace as D
    key=C.sha256_text(eid+'/'+fid)
    agenda=A.items(p)
    previous=agenda.get(key,{})
    zone=p.cfg.get('timezone','Asia/Shanghai')
    current={k:previous[k] for k in ('date','time','end','period') if k in previous} or item.get('schedule',{})
    if schedule:
        if A.locked(previous) and schedule.get('date',previous['date'])!=previous['date']:
            return dict(status='needs_review',reason='日期已锁定，请先解锁',schedule=current)
        if schedule.get('period') or schedule.get('time'):
            if current.get('period') and schedule.get('time') and schedule.get('convert') is not True:
                return dict(status='needs_review',reason='需要用户同意将半天转换为具体时段')
            current={'date':current.get('date')}
        current={**current,**schedule}
    times,missing=schedule_value(current,zone)
    if schedule and times:
        D.guard(p)
        slot=A.timing(zone,current['date'],current.get('period'),current.get('time'),current.get('end'),current.get('minutes'))
        entry={k:v for k,v in previous.items() if k not in ('date','period','time','end')}
        entry.update(slot,id=key,experiment=eid,stage=fid,title=item['title'],kind='实验计划',
                     calendar=D.identity(p),time_source='manual',sync='pending')
        agenda[key]=entry
        item.update(schedule=slot,sync_status='pending')
        W.action_transaction(p,{p.state/'agenda.json':C.json_text(agenda),W.state_path(p,eid):C.json_text(state)})
    if times and times.get('period'):
        return dict(status='local',followup=fid,schedule=times,
                    external='等待用户同意转换时段' if cfg.get('status')=='ready' else '未同步')
    if cfg.get('status') == 'local':
        return dict(status='needs_schedule',missing=missing) if missing else dict(status='local',schedule=times)
    if cfg.get('status') != 'ready':
        return {**onboarding(p), 'followup': item}
    bound = item.get('binding')
    current_binding = [cfg['provider'], cfg['calendar_id']]
    if bound and bound != current_binding:
        return {'status': 'needs_review', 'reason': '待办属于另一日历，须明确迁移后再同步'}
    if item.get('remote_id'):
        if item.get('sync_status') == 'synced': return {'status': 'synced', 'remote_id': item['remote_id']}
        if item.get('sync_status') == 'missing_remote': return {'status': 'needs_review', 'reason': '远端事项已删除，未自动重建'}
        op = 'update' if item.get('read_revision') == item['revision'] else 'read'
    else:
        if item.get('sync_status') == 'uncertain' or not item.get('lookup_complete'):
            op = 'find'
        else:
            op = 'create'
    if not item.get('remote_id') and missing:
        item['sync_status'] = 'needs_schedule'
        W.save_state(p, eid, state, invalidate_archive=False)
        return {'status': 'needs_schedule', 'missing': missing, 'followup': fid}
    payload = {'marker': marker(fid)}
    if op in ('read', 'update'): payload['id'] = item['remote_id']
    if op in ('create', 'update'):
        subject = item.get('remote', {}).get('subject') or f'{eid} {item["title"]}'
        if item['completed'] and not subject.startswith('[已完成]'): subject = '[已完成] ' + subject
        if not item['completed'] and subject.startswith('[已完成] '): subject = subject[len('[已完成] '):]
        payload.update(subject=subject, body=event_body(eid, item))
        if op == 'create': payload.update(times)
        # Updating a description deliberately omits start/end, preserving manual scheduling.
    request = {'id': C.sha256_text(C.json_text([fid, item['revision'], op, payload])), 'operation': op, 'revision': item['revision'],
               'provider': cfg['provider'], 'calendar_id': cfg['calendar_id'], 'payload': payload}
    item.update(inflight=request, binding=current_binding, sync_status='inflight')
    W.save_state(p, eid, state, invalidate_archive=False)
    return {'status': 'dispatch', 'request': request}


def receipt(p, eid, fid, response):
    state = W.read_state(p, eid); item = state['followups'].get(fid)
    if not item: raise C.SkillError('未知待办')
    req = item.get('inflight')
    if not req:
        if response.get('request_id') == item.get('last_receipt'): return {'status': item['sync_status'], 'noop': True}
        raise C.SkillError('没有匹配的远端动作')
    if response.get('request_id') != req['id'] or not response.get('tool_call_id'):
        raise C.SkillError('收据须引用原请求及实际宿主工具调用')
    op = req['operation']
    if response.get('ok') is not True:
        item['sync_status'] = 'uncertain' if op == 'create' else 'pending'
        item['error'] = response.get('error') or '远端操作失败'
        if op == 'create': item['lookup_complete'] = False
    elif op == 'find':
        matches = response.get('matches')
        if not isinstance(matches, list) or response.get('lookup_complete') is not True:
            raise C.SkillError('查找收据须明确完整查询结果；不确定时不得重复创建')
        if len(matches) > 1: raise C.SkillError('远端匹配多条事项，须用户核对')
        if matches:
            event = matches[0]
            if not event.get('id') or marker(fid) not in event.get('body', ''):
                raise C.SkillError('远端匹配缺少稳定标识')
            item.update(remote_id=event['id'], remote=event)
        item.update(lookup_complete=True, sync_status='pending')
    elif op == 'read':
        event = response.get('event')
        if event is None and response.get('not_found') is True:
            item['sync_status'] = 'missing_remote'
        elif not isinstance(event, dict) or event.get('id') != item.get('remote_id'):
            raise C.SkillError('读取返回了错误事项')
        else: item.update(remote=event, read_revision=item['revision'], sync_status='pending')
    else:
        event = response.get('event') or {}
        if not event.get('id') or (op == 'update' and event['id'] != item.get('remote_id')):
            raise C.SkillError('写入收据缺少正确远端事项 ID')
        if marker(fid) not in event.get('body', ''): raise C.SkillError('写入回核缺少待办标识')
        if event.get('body') != req['payload']['body']: raise C.SkillError('远端正文未反映本次更新')
        if event.get('subject') != req['payload']['subject']: raise C.SkillError('远端标题未反映本次完成标识或更新')
        item.update(remote_id=event['id'], remote=event,
                    sync_status='synced' if req['revision'] == item['revision'] else 'pending', error=None)
    item.update(inflight=None, last_receipt=req['id'])
    item.setdefault('receipts', []).append({'request_id': req['id'], 'tool_call_id': response['tool_call_id'],
                                           'ok': response.get('ok'), 'at': C.ts_now()})
    W.save_state(p, eid, state, invalidate_archive=False)
    return {'status': item['sync_status'], 'remote_id': item.get('remote_id')}


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--project', required=True)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('onboarding')
    conf = sub.add_parser('configure'); conf.add_argument('--file', required=True)
    for cmd in ('prepare', 'receipt'):
        arg = sub.add_parser(cmd); arg.add_argument('--experiment', required=True)
        arg.add_argument('--followup', required=True); arg.add_argument('--file', required=cmd == 'receipt')
    args = parser.parse_args()
    try:
        p = C.Project(args.project)
        with C.FileLock(p.state / 'workflow.lock'):
            W.recover_actions(p)
            data = json.loads(Path(args.file).read_text(encoding='utf-8')) if getattr(args, 'file', None) else None
            if args.command == 'onboarding': result = onboarding(p)
            elif args.command == 'configure': result = configure(p, **data)
            elif args.command == 'prepare': result = prepare(p, args.experiment, args.followup, data)
            else: result = receipt(p, args.experiment, args.followup, data)
            C.ok(result=result)
    except (C.SkillError, ValueError, OSError, KeyError, TypeError) as exc: C.die(str(exc), code='calendar_error')


if __name__ == '__main__': main()
