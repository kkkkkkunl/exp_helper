"""Project-local, independently versioned blank forms and method associations."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import _common as C
import record_format as R


def ref(name, version):
    return {'name': name, 'version': str(version)}


def identity(item):
    return ref(item['name'], item.get('version', 'unspecified'))


def index(p):
    digest = p.cfg.get('template_index')
    if digest:
        if not re.fullmatch('[0-9a-f]{64}', digest):
            raise C.SkillError('模板索引标识无效')
        raw = (p.root / 'templates' / 'indexes' / (digest + '.json')).read_text(encoding='utf-8')
        if C.sha256_text(raw) != digest:
            raise C.SkillError('模板索引校验失败')
        return json.loads(raw)
    db = dict(records=[], methods=[], history=[], receipts={})
    for current in p.cfg.get('method_templates') or []:
        base = p.root / 'templates' / C.sha256_text(current['name'])
        entries = [current]
        for path in base.rglob('pair.json'):
            if not path.resolve().is_relative_to(p.root):
                continue
            old = json.loads(path.read_text(encoding='utf-8'))
            if not old.get('method_hash') and old.get('name') == current['name'] and identity(old) != identity(current):
                entries.append(old)
        for entry in entries:
            key = identity(entry)
            db['methods'].append(dict(key, default=key if entry.get('record_layout') else None))
            if entry.get('record_layout'):
                db['records'].append(dict(key, path=entry['record_layout'], sha256=entry['record_layout_sha256']))
    return db


def lookup(items, key):
    for item in items:
        if identity(item) == key:
            return item
    raise C.SkillError('模板版本不存在或尚未发布')


def read_record(p, db, key):
    if key is None:
        return R.template_text()
    item = lookup(db['records'], key)
    path = (p.root / item['path']).resolve()
    if not path.is_relative_to(p.root) or not path.is_file():
        raise C.SkillError('记录模板不存在或路径无效')
    text = path.read_text(encoding='utf-8')
    if C.sha256_text(text) != item['sha256']:
        raise C.SkillError('配套记录模板校验失败')
    R.render('pending-experiment', template={'record_layout': text})
    return text


def commit(p, db, writes):
    import workflow as W
    raw = C.json_text(db)
    digest = C.sha256_text(raw)
    p.cfg['template_index'] = digest
    index_path = p.root / 'templates' / 'indexes' / (digest + '.json')
    if not index_path.resolve().is_relative_to(p.root):
        raise C.SkillError('模板索引路径超出项目')
    if not writes:
        # A failed association change must never be replayed by a later unrelated save.
        C.atomic_write_text(index_path, raw)
        C.atomic_write_text(p.root / C.CONFIG_NAME, C._yamlish.dumps(p.cfg))
        return
    writes[index_path] = raw
    # Only this final atomic replacement exposes the new versions and links.
    writes[p.root / C.CONFIG_NAME] = C._yamlish.dumps(p.cfg)
    W.action_transaction(p, writes)


def columns(text):
    result = []
    lines = text.splitlines()
    for i, line in enumerate(lines[1:], 1):
        if re.fullmatch(r'\s*\|(?:\s*:?-+:?\s*\|)+\s*', line):
            result.extend(x.strip() for x in lines[i-1].strip().strip('|').split('|') if x.strip())
    return list(dict.fromkeys(result))


def fields(template):
    labels = [f['label'] for s in (template.get('data') or {}).get('stages', [])
              for step in s['steps'] for f in step['fields']]
    for line in re.findall(r'(?m)^\s*(?:-\s*)?(?:待记录项|采集字段|记录字段)[：:]([^\n〔]+)', template['content']):
        labels.extend(x.strip() for x in re.split('[、,，]', line) if x.strip())
    return list(dict.fromkeys(labels))


def difference(template, layout):
    have = columns(layout)
    wanted = fields(template)
    return dict(columns=have, matched=[x for x in wanted if x in have],
                missing=[x for x in wanted if x not in have])


def choose(p, template, key, actions=None):
    layout = read_record(p, index(p), key)
    original = C.sha256_text(layout)
    diff = difference(template, layout)
    extra = []
    if actions is not None and not isinstance(actions, dict):
        raise C.SkillError('栏目处理须为字段映射')
    for label, choice in (actions or {}).items():
        if label not in diff['missing']:
            raise C.SkillError('所选字段已变化，请重新核对')
        if choice == 'add':
            if re.search(r'[|\r\n]', label):
                raise C.SkillError('栏目名称含表格分隔符或换行')
            extra.append(label)
        elif choice != 'ignore' and choice not in ['map:' + x for x in diff['columns']]:
            raise C.SkillError('字段映射目标不存在')
    if extra:
        block = '\n\n| ' + ' | '.join(extra) + ' |\n|' + ' --- |' * len(extra) + '\n\n'
        layout = re.sub(r'(?m)^##[ \t]+结果[ \t]*$', lambda m: m[0] + block, layout, count=1)
    result = dict(template, record_layout=layout, record_layout_sha256=C.sha256_text(layout),
                  record_ref=key or ref('通用记录模板', original), record_source_sha256=original,
                  field_actions=actions or {})
    R.render('pending-experiment', template=result)
    return result


def link(db, method, target):
    old = method['default']
    if old == target:
        return
    db['history'].append(dict(method=identity(method), previous=old, target=target,
                              time=datetime.now(timezone.utc).isoformat()))
    method.update(default=target, revision=method.get('revision', 0) + 1)


def rebind(root, request, save=False):
    import stage_templates as T
    import workflow as W
    p = C.Project(root)
    with C.FileLock(p.state / 'workflow.lock'):
        W.recover_actions(p)
        p = C.Project(root)
        db = index(p)
        method = lookup(db['methods'], request['method'])
        target = request['target']
        if not target:
            raise C.SkillError('请选择已发布的记录表')
        receipt = C.sha256_text(json.dumps(request, sort_keys=True))
        if save and receipt in db['receipts']:
            return dict(db['receipts'][receipt], reused=True)
        try:
            selected = T.select(p, **identity(method))
            previous_columns = columns(selected.get('record_layout', R.template_text()))
        except (C.SkillError, OSError, ValueError) as exc:
            selected = T.select(p, **identity(method), generic_record=True)
            previous_columns = ['原默认表不可用 · ' + str(exc)]
        layout = read_record(p, db, target)
        report = dict(method=identity(method), previous=method['default'], target=target,
                      revision=method.get('revision', 0), impact='仅影响该方法版本以后新建的实验',
                      previous_columns=previous_columns,
                      **difference(selected, layout))
        report['token'] = C.sha256_text(json.dumps(report, sort_keys=True))
        if save:
            if request.get('token') != report['token']:
                raise C.SkillError('默认关联已变化，请重新预览')
            link(db, method, target)
            db['receipts'][receipt] = report
            commit(p, db, {})
        return report


def fresh(p, request):
    import desk_records as E
    selected = E.T.select(p, request['template'], request.get('template_version'),
                          record_ref=request.get('record_ref'),
                          field_actions=request.get('field_actions'), generic_record=request.get('generic_record', False))
    if 'record_layout' not in selected:
        selected = choose(p, selected, None)
    session = E.fresh(p)
    session['entry'] = dict(template=selected['name'], template_version=selected['version'],
                            session_template=selected)
    session['base'] = session['text'] = R.render('pending-experiment', project=p.name, template=selected)
    return session


def library(p):
    import stage_templates as T
    db = index(p)
    methods, records, errors = [], [], []
    for item in db['methods']:
        try:
            selected = T.select(p, **identity(item), generic_record=True)
            methods.append(dict(item, method=selected['content'], format=selected['format'],
                                fields=fields(selected), skill=selected.get('experiment_skill')))
        except (C.SkillError, OSError, ValueError) as exc:
            errors.append(item['name'] + ' · ' + str(exc))
    for item in db['records']:
        try:
            records.append(dict(item, layout=read_record(p, db, identity(item))))
        except (C.SkillError, OSError, ValueError) as exc:
            errors.append(item['name'] + ' · ' + str(exc))
    drafts = []
    for path in (p.state / 'template-drafts').glob('*.json'):
        if path.is_symlink():
            continue
        try:
            draft = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(draft, dict) and draft.get('name'):
                drafts.append(draft)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    return dict(methods=methods, records=records, drafts=drafts, history=db['history'],
                blank=R.template_text(), errors=errors)


def candidate(data):
    kind = data.get('kind')
    if kind not in ('method', 'layout', 'pair') or not isinstance(data.get('name'), str) or not data['name'].strip():
        raise C.SkillError('请填写模板名称并选择用途')
    result = {k: data[k] for k in ('name', 'kind', 'source', 'review', 'imported') if k in data}
    if kind != 'layout':
        for key in ('method', 'format', 'expected_version', 'expected_revision'):
            if key in data:
                result[key] = data[key]
    if kind != 'method':
        for key in ('layout', 'expected_layout_version'):
            if key in data:
                result[key] = data[key]
        if kind == 'pair' and data.get('layout_name'):
            result['layout_name'] = data['layout_name']
    return result


def dispatch(p, request):
    import desk_workspace as D
    import template_publish as P
    import template_review as review
    import workflow as W
    action = request['action']
    if action == 'list':
        return library(p)
    if action in ('publish', 'bind') and (p.state / 'workflow-transaction.json').exists():
        with C.FileLock(p.state / 'workflow.lock'):
            W.recover_actions(p)
            p = C.Project(p.root)
    D.guard(p)
    if action in ('compare', 'bind'):
        return rebind(p.root, request['pair'], action == 'bind')
    data = candidate(request['candidate'])
    kind = data['kind']
    if action == 'draft':
        if data.get('review'):
            data['review'].pop('confirmation', None)
        raw = C.json_text(data)
        path = p.state / 'template-drafts' / (C.sha256_text(raw) + '.json')
        C.atomic_write_text(path, raw)
        return dict(status='draft', id=path.stem)
    if action not in ('review', 'publish'):
        raise C.SkillError('未知模板操作')
    if data.get('imported') and not data.get('source'):
        raise C.SkillError('导入模板须标注来源')
    if kind != 'method':
        if not isinstance(data.get('layout'), str):
            raise C.SkillError('缺少空白记录表')
        R.render('pending-experiment', template={'record_layout': data['layout']})
    report = dict(blockers=[], confirmable=[])
    if kind != 'layout':
        checked = dict(data, layout=data.get('layout', R.template_text()))
        staged = P.validate_content(checked, require_catalog=False)
        if data.get('imported') or review.STEP_SECTION in data['method'] or data.get('review', {}).get('issues'):
            report = review.preview(p.root, data, staged)
            if action == 'publish':
                review.require_confirmation(p.root, data, staged)
    elif data.get('review', {}).get('issues'):
        raise C.SkillError('请先处理记录表中的来源冲突或缺项')
    if action == 'review':
        return report
    return P.register(p.root, data, kind)
