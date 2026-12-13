"""Authenticated workbench synchronization. Preview and export never call this module."""
import re
import _common as C
import desk_workspace as D
import workflow as W


def important(p, eid, value):
    if type(value) is not bool:
        raise C.SkillError('重要属性须为布尔值')
    path = p.experiment_dir(eid) / C.RECORD_NAME
    state = D.read(W.state_path(p, eid))
    record = state['record']
    text = path.read_bytes().decode('utf8')
    if record.get('stale') or C.sha256_text(text) != record['sha256']:
        raise C.SkillError('原件已变化，请先核对保存')
    header = W.metadata.split(text)[0]
    raw = W.metadata.blocks(header)[1].get('important', '')
    if not re.match(r'^important:[ \t]*(true|false)[ \t]*(?:#.*)?\r?$', raw, re.M):
        raise C.SkillError('请先核对重要属性')
    if W.metadata.importance(text) == value:
        return
    updated = text.replace(header, re.sub(r'(?m)^(important:[ \t]*)(true|false)', 
        lambda m: m[1]+str(value).lower(), header, count=1), 1)
    writes = {path: updated}
    manifest = path.parent / '归档清单.json'
    if state.get('archived'):
        data = D.read(manifest)
        entry, = [item for item in data['files'] if item['path']==record['path']]
        if entry['sha256'] != record['sha256']:
            raise C.SkillError('归档清单与原件不符')
        entry['sha256'] = C.sha256_text(updated)
        writes[manifest] = C.json_text(data)
    state['important'] = value
    record['sha256'] = C.sha256_text(updated)
    writes[W.state_path(p,eid)] = C.json_text(state)
    W.action_transaction(p,writes)


def resume(p, row):
    eid = C.safe_id(row['eid'])
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        saved = D.read(W.state_path(p,eid))
        request = saved.get('archive_request') or {}
        state = W.peek_state(p,eid)
        if saved.get('experiment')!=eid or state['record'].get('stale'):
            return '请核对原件版本'
        observed = state.get('document_flags',{})
        if W.changed(p,state['record']):
            if 'transition' not in observed:
                return '请核对外部修改'
            text=(p.experiment_dir(eid)/C.RECORD_NAME).read_text(encoding='utf8')
            previous=W.metadata.render(text,'in_progress' if observed['transition'] else 'completed',
                                       observed.get('previous_at'))
            if C.sha256_text(previous)!=state['record']['sha256']:
                return '请核对外部修改'
            W.save_state(p,eid,state)
        if request.get('status')=='pending':
            W.maybe_archive(p,eid)


def synchronize(desk):
    warnings = {}
    for key in desk.cfg['roots']:
        try:
            p = desk.project(key)
            D.guard(p)
            for row in D.records(p):
                if row['completed'] is not None and not row['readonly']:
                    try:
                        warnings[key,row['eid']] = resume(p,row)
                    except (OSError,RuntimeError,ValueError,KeyError) as exc:
                        warnings[key,row['eid']] = str(exc)
        except (OSError,RuntimeError,ValueError,KeyError):
            continue
    desk.cache.clear()
    view = desk.snapshot()
    for project in view['projects']:
        for row in project['rows']:
            message = warnings.get((project['id'],row['eid']))
            if message:
                row['warning'] = message
    return view
