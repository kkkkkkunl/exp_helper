"""Prepare and acknowledge an in-conversation experiment materials reminder."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import _common as C
import _preparation_delivery as Delivery
import preparation_checklist as Checklist


def prepare(project, request, *, now=None):
    if request.get('intent') not in ('start', 'continue'):
        return {'status': 'not_triggered'}
    if not any(request.get(key) for key in ('experiment', 'template', 'session_template', 'plan')):
        return {'status': 'needs_plan'}
    eid = request.get('experiment')
    if request['intent'] == 'start' and eid:
        raise C.SkillError('已有编号的实验请按续接流程提醒')
    now = now or C.now_cn()
    day = Delivery.day_at(now)
    if eid:
        shown = Delivery.already_shown(project, eid, day)
    else:
        shown = day in Delivery.session_receipts(request.get('session_deliveries', []), now)
    if shown:
        return {'status': 'shown', 'date': day}
    template, state = Checklist.load_context(project, request)
    checklist = Checklist.build(template, state, request)
    message = Checklist.render(checklist, continuing=request['intent'] == 'continue')
    delivery = Delivery.claim(project, eid, now)
    if delivery['status'] == 'dispatch':
        delivery.update(experiment=eid, checklist=checklist, message=message)
    return delivery


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('command', choices=('prepare', 'receipt'))
    parser.add_argument('--file', required=True)
    args = parser.parse_args()
    try:
        text = (sys.stdin.buffer.read().decode('utf-8-sig') if args.file == '-'
                else Path(args.file).read_text(encoding='utf-8-sig'))
        request = json.loads(text)
        if not isinstance(request, dict):
            raise C.SkillError('准备提醒输入须为 JSON 对象')
        project = C.Project(C.find_project_root(args.project))
        if args.command == 'prepare':
            result = prepare(project, request)
        else:
            result = Delivery.report(project, request.get('experiment'), request['date'],
                                     request['dispatch_id'], request['outcome'])
        C.ok(result=result)
    except (C.SkillError, OSError, ValueError, TypeError, KeyError) as exc:
        C.die(str(exc), code='preparation_reminder_error')


if __name__ == '__main__':
    main()
