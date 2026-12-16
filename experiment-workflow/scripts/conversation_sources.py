"""Project-only discovery. Call under workflow.lock with a durable consumer."""
import os
from pathlib import Path
import re

import _common as C
import desk_calendar as A
import desk_files as F
import desk_workspace as D
import workflow as W

EXCLUDE = re.compile(r'(^[.~]|备份|模板|历史|副本|参考|文献|输出|归档|backup|history|template|archive|output|\.bak\b)', re.I)
DOCUMENT = re.compile('方案|计划|记录|待办|增补|protocol|plan|todo', re.I)
ERRORS = (OSError, ValueError, RuntimeError, KeyError, TypeError, C.SkillError)


def files(p, errors):
    def issue(exc):
        errors[str(exc.filename)] = str(exc)

    for root, dirs, names in os.walk(p.root, onerror=issue):
        base = Path(root)

        def allowed(name):
            path = base/name
            return (not EXCLUDE.search(name) and path.resolve() == path and
                    name not in ('skills','node_modules') and path != p.kb and not (path/C.CONFIG_NAME).is_file())

        dirs[:] = [name for name in dirs if allowed(name)]
        for name in names:
            if name=='AGENTS.md' or not allowed(name):
                continue
            path = base/name
            parts = path.relative_to(p.root).parts
            eid = parts[1] if len(parts) >= 3 and parts[0] == C.EXP_DIR else None
            if C.ATTACH_DIR in parts or C.RESULT_DIR in parts or re.search('原始数据|分析结果', str(path.relative_to(p.root))):
                yield path, eid, 'match'
            elif DOCUMENT.search('/'.join(parts)) and path.suffix.lower() in (
                    '.md','.txt','.docx','.pdf','.xlsx','.csv','.pptx'):
                yield path, eid, 'document'


def inspect_changes(p, consume, commit=True):
    index = p.state/'conversation-sources.json'
    known = D.read(index, {})
    updated = dict(known)
    errors, changed, inactive = {}, [], set()
    paths = list(files(p, errors))
    present = {path.relative_to(p.root).as_posix() for path, _, _ in paths}
    states = {}
    for path, eid, kind in paths:
        key = path.relative_to(p.root).as_posix()
        try:
            if eid and eid not in states:
                state_path = W.state_path(p, C.safe_id(eid))
                record = p.experiment_dir(eid)/C.RECORD_NAME
                if state_path.is_file() or record.is_file():
                    if not record.is_file() or record.resolve()!=record or state_path.resolve()!=state_path:
                        raise C.SkillError('实验原件不可用')
                    signature = [C.sha256_file(record), C.sha256_file(state_path)]
                    old = known.get('@'+eid, {})
                    if old.get('signature') != signature:
                        state = W.peek_state(p,eid)
                        ended = state.get('archived') or state['execution']['status']=='ended'
                        old = dict(signature=signature, ended=bool(ended))
                        updated['@'+eid] = old
                    if old['ended']:
                        inactive.add(eid)
                    states[eid] = signature
                else:
                    states[eid] = None
            if eid in inactive:
                continue
            if D.offline(path):
                raise C.SkillError('网盘占位，待下载')
            digest = C.sha256_file(path)
            version = dict(hash=digest, owner=eid, state=states.get(eid) if path.name==C.RECORD_NAME else None)
            previous = known.get(key, {})
            if not previous:
                moved = [v for k,v in known.items() if k not in present and v.get('hash')==digest
                         and v.get('owner')==eid and 'source' in v]
                if len(moved)==1:
                    previous = moved[0]
            source = previous.get('source', C.sha256_text(key))
            version['source'] = source
            if known.get(key)==version:
                continue
            data = dict(kind=kind, source=source, eid=eid, name=path.name)
            if kind=='document':
                info = F.read_material(dict(path=str(path),hash=digest))
                if info.get('truncated') or not info.get('content','').strip():
                    raise C.SkillError('来源未完整读取')
                data['text'] = info['content']
                if path.name == C.RECORD_NAME and states.get(eid):
                    data['followups'] = W.peek_state(p,eid)['followups']
            consume(data)
            updated[key] = version
            changed.append(key)
        except ERRORS as exc:
            errors[key] = str(exc)
    for uid, event in A.items(p).items():
        if (event.get('experiment') or event.get('cancelled') or event.get('done')
                or event.get('kind')!='实验计划' or event.get('plan',uid)!=uid):
            continue
        key = 'plan/'+uid
        version = dict(event=C.sha256_text(C.json_text(event)))
        if known.get(key)!=version:
            try:
                consume(dict(kind='plan', plan=uid, source=key, event=event))
                updated[key] = version
                changed.append(key)
            except ERRORS as exc:
                errors[key] = str(exc)
    if not errors:
        for key in known:
            if not key.startswith(('@','plan/')) and key not in present:
                updated.pop(key,None)
    if commit and updated != known:
        W.action_transaction(p,{index:C.json_text(updated)})
    return dict(changed=changed, errors=errors)
