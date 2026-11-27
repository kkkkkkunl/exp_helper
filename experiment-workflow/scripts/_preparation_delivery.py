"""Store checklist delivery independently from experimental records and progress."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from uuid import uuid4

import _common as C


LEASE_DURATION = timedelta(minutes=2)


def day_at(now):
    return now.astimezone(C.CN_TZ).date().isoformat()


def _receipt(day, dispatch_id):
    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
        raise C.SkillError('提醒日期须为 YYYY-MM-DD')
    if not isinstance(dispatch_id, str) or not re.fullmatch(r'[a-f0-9]{32}', dispatch_id):
        raise C.SkillError('提醒凭据须使用原发送标识')
    return dict(date=day, dispatch_id=dispatch_id)


def session_receipts(receipts, now):
    if not isinstance(receipts, list):
        raise C.SkillError('会话提醒凭据须为列表')
    result = {}
    for item in receipts:
        receipt = _receipt(item['date'], item['dispatch_id'])
        day = receipt['date']
        if day > day_at(now):
            raise C.SkillError('会话提醒日期晚于当前北京时间日期')
        result.setdefault(day, receipt)
    return result


def _path(project, experiment, day):
    return project.state / 'preparation-reminders' / C.safe_id(experiment) / (day + '.json')


def _read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}


def _write(path, data):
    C.atomic_write_text(path, C.json_text(data))


def first_save_writes(project, experiment, receipts):
    return {_path(project, experiment, day): C.json_text(dict(receipt, status='shown'))
            for day, receipt in receipts.items()}


def claim(project, experiment, now):
    day = day_at(now)
    receipt = _receipt(day, uuid4().hex)
    if not experiment:
        return dict(status='dispatch', **receipt)
    path = _path(project, experiment, day)
    with C.FileLock(path.with_suffix('.lock')):
        previous = _read(path)
        if previous.get('status') == 'shown':
            return dict(status='shown', date=day)
        if previous.get('status') == 'dispatching':
            expires_at = datetime.fromisoformat(previous['expires_at'])
            if expires_at > now:
                return dict(status='awaiting_delivery', date=day, expires_at=previous['expires_at'])
        _write(path, dict(receipt, status='dispatching', expires_at=(now + LEASE_DURATION).isoformat()))
    return dict(status='dispatch', **receipt)


def report(project, experiment, day, dispatch_id, outcome):
    receipt = _receipt(day, dispatch_id)
    if outcome not in ('submitted', 'failed'):
        raise C.SkillError('提醒交付结果须为 submitted 或 failed')
    status = 'shown' if outcome == 'submitted' else 'failed'
    if not experiment:
        return dict(receipt, status=status)
    path = _path(project, experiment, day)
    with C.FileLock(path.with_suffix('.lock')):
        prior = _read(path)
        if prior.get('dispatch_id') != dispatch_id:
            raise C.SkillError('提醒发送标识已过期或不存在，请沿用本次有效标识')
        if prior.get('status') == 'shown':
            return dict(receipt, status='shown')
        if prior.get('status') != 'dispatching':
            if outcome == 'failed' and prior.get('status') == 'failed':
                return dict(receipt, status='failed')
            raise C.SkillError('本次提醒未处于发送中')
        _write(path, dict(receipt, status=status))
    return dict(receipt, status=status)


def already_shown(project, experiment, day):
    return _read(_path(project, experiment, day)).get('status') == 'shown'
