"""Trusted local entry point. Model proposals never select policy or project."""
import argparse
import json
import re
import sys

import _common as C
import desk_workspace as D
import workflow as W


def enabled(p):
    value = D.read(p.state/'conversation-settings.json', {}).get('enabled', True)
    if type(value) is not bool:
        raise C.SkillError('自动管理开关无效，请核对项目设置')
    return value


def policy(p, message, *, related=False, readonly=False, scope='all'):
    if scope not in ('all', 'record', 'schedule'):
        raise C.SkillError('未知授权范围')
    if not related or not message.strip():
        return 'ignored'
    if readonly or re.search('只读|仅查看|只看|只预览|先预览|禁止写入|不要写入|不落盘', message):
        return 'readonly'
    if not enabled(p):
        return 'disabled'
    schedule = scope == 'schedule' or re.search('只排期|仅排期|只安排日历', message)
    record = scope == 'record' or re.search('只存记录|仅存记录|只保存记录|不排期', message)
    if record and schedule:
        return 'readonly'
    if re.search('(?:不(?:要|用|许)?|禁止|别|暂缓)保存', message):
        if not schedule or '保存实验事实' not in message:
            return 'readonly'
    return 'record' if record else 'schedule' if schedule else 'all'


def dispatch(p, operation='status', *, message='', related=False, readonly=False,
             scope='all', value=None, **kw):
    if operation in ('context','apply'):
        import conversation_actions as actions
        if not enabled(p):
            return dict(status='disabled')
        D.guard(p)
        if operation=='context':
            return actions.context(p, **kw)
        if readonly:
            return dict(status='readonly')
        if scope!='all':
            proposal=kw.get('proposal',{})
            if scope not in ('record','schedule') or proposal.get('scope',scope)!=scope:
                return dict(status='readonly')
            kw['proposal']=dict(proposal,scope=scope)
        return actions.apply(p,message,**kw)
    if operation == 'status':
        return dict(enabled=enabled(p))
    if operation == 'setting':
        if readonly or type(value) is not bool:
            raise C.SkillError('需要明确的开关操作')
        with C.FileLock(p.state/'workflow.lock'):
            D.guard(p)
            W.action_transaction(p, {p.state/'conversation-settings.json': C.json_text(dict(enabled=value))})
        return dict(enabled=value)
    if operation != 'turn':
        raise C.SkillError('未知本地操作')
    access = policy(p, message, related=related, readonly=readonly, scope=scope)
    return dict(status=access)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', required=True)
    args = parser.parse_args()
    try:
        C.emit(dispatch(C.Project(args.project), **json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))))
    except (C.SkillError, OSError, ValueError, TypeError) as exc:
        C.die(str(exc))
