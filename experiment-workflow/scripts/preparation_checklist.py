"""Read-only, source-attributed materials for the part of an experiment being planned."""
from __future__ import annotations

import re

import _common as C
import preparation as P
import stage_workflow as S
import workflow as W


CATEGORIES = {'reagent': '试剂', 'consumable': '耗材', 'sample': '样品'}
CATEGORY_PATTERN = '|'.join((*CATEGORIES.values(), '样本'))
CATEGORY_KEYS = {label: key for key, label in CATEGORIES.items()} | {'样本': 'sample'}
EMPTY = {'无', '无需', '无需自备', '无需求', '不适用', 'none', 'not required'}
UNKNOWN = {'待定', '待补', '待确认', '未提供', '待填写', '…', '...', '—', '-', 'tbd', 'unknown'}
FENCE = re.compile(r'^ {0,3}(' + chr(96) + r'{3,}|~{3,})')
HEADING = re.compile(r'^ {0,3}(#{1,6})[ \t]+(.+?)\s*#*$')
LIST_ITEM = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s+(.+)$')
LABEL = re.compile(rf'^(?:所需|准备|自备)?({CATEGORY_PATTERN})(?:清单|列表)?\s*[：:]\s*(.*)$')
NONE = re.compile(rf'^(?:无需(?:自备|准备)?|不需要(?:自备|准备)?)\s*({CATEGORY_PATTERN})[。.]?$')


def _lines(text):
    """Skip fenced schema and example content when reading Markdown prose."""
    fence = None
    for number, line in enumerate(text.splitlines(), start=1):
        if fence:
            if re.fullmatch(r' {0,3}' + re.escape(fence[0]) + r'{' + str(len(fence)) + r',}\s*', line):
                fence = None
        elif match := FENCE.match(line):
            fence = match[1]
        else:
            yield number, line


def _plain(value):
    return re.sub(r'\*\*([^*]+)\*\*', r'\1', value).strip().strip('*' + chr(96)).strip()


def _template_source(template):
    if template.get('source') == 'user':
        return {'source': 'user', 'version': template['version'], 'sha256': template['sha256']}
    return {key: template[key] for key in ('name', 'version', 'source', 'sha256') if key in template}


def _groups(template):
    stages = ((template or {}).get('data') or {}).get('stages', [])
    return {stage['id']: stage for stage in stages}


def _heading_scope(title, stages, parent):
    if not stages:
        return title, None
    ref = re.match(r'^\[([A-Za-z0-9_-]+)(?:/([A-Za-z0-9_-]+))?\]', title)
    if ref and ref[1] in stages and (not ref[2] or ref[2] in {step['id'] for step in stages[ref[1]]['steps']}):
        return ref[1], ref[2]
    matches = [sid for sid, stage in stages.items() if title in (sid, stage['title'])]
    if len(matches) == 1:
        return matches[0], None
    if parent:
        steps = stages[parent[0]]['steps']
        matches = [step['id'] for step in steps if title in (step['id'], step['title'])]
        if len(matches) == 1:
            return parent[0], matches[0]
    return parent


def _row(category, name, stage, step, source, **fields):
    return dict(category=category, name=name, stage=stage, step=step, source=source, **fields)


def _read_prose(text, source, stages):
    rows = []
    headings = []
    for number, line in _lines(text):
        if match := HEADING.match(line):
            title = _plain(match[2])
            level = len(match[1])
            while headings and headings[-1][0] >= level:
                headings.pop()
            parent = headings[-1][1] if headings else None
            category = CATEGORY_KEYS.get(re.sub(r'(?:清单|列表)$', '', title))
            scope = parent if category else _heading_scope(title, stages, parent)
            if not stages and level == 1 and not title.startswith(('阶段', '步骤')):
                scope = parent
            headings.append((level, scope, category))
            continue
        item = LIST_ITEM.match(line)
        value = _plain(item[1] if item else line)
        if match := LABEL.fullmatch(value):
            label, materials = match.groups()
        elif match := NONE.fullmatch(value):
            label, materials = match[1], '无'
        elif item and headings and headings[-1][2]:
            label, materials = CATEGORIES[headings[-1][2]], value
        else:
            continue
        scope = headings[-1][1] if headings else None
        stage, step = scope or (None, None)
        ref = dict(source, line=number)
        for part in re.split(r'[、，；;]|,\s+', materials):
            name = _plain(part)
            state = 'none' if name.casefold() in EMPTY else 'needed'
            if not name or name.casefold() in UNKNOWN:
                state = 'pending'
            rows.append(_row(CATEGORY_KEYS[label], name if state == 'needed' else None,
                             stage, step, ref, status=state))
    return rows


def _mentions(mentions, text, source, stages, *, plan=False):
    """Check optional interpretations of prose against an identifiable original excerpt."""
    rows = []
    for mention in mentions:
        category, status = mention['category'], mention.get('status', 'needed')
        if category not in CATEGORIES or status not in ('needed', 'none', 'pending'):
            raise C.SkillError('准备条目的物料类别或状态无效')
        quote, number = mention.get('quote'), mention.get('line')
        if not isinstance(quote, str) or not quote.strip():
            raise C.SkillError('准备条目需要可核对的原文摘录')
        lines = [i for i, line in _lines(text) if quote in line and (number is None or number == i)]
        if len(lines) != 1:
            raise C.SkillError('准备条目的原文不存在或归属不唯一，请提供对应行号')
        stage, step = mention.get('stage'), mention.get('step')
        if stages and (stage is not None and stage not in stages or step is not None and
                       (stage is None or step not in {s['id'] for s in stages[stage]['steps']})):
            raise C.SkillError('准备条目的阶段或步骤不在所选流程中')
        name = mention.get('name')
        if status == 'needed' and (not isinstance(name, str) or not name.strip() or name not in quote):
            raise C.SkillError('准备物料名称须出现于对应原文')
        replacement = mention.get('replaces') if plan else None
        rows.append(_row(category, name if status == 'needed' else None, stage, step,
                         dict(source, line=lines[0]), status=status, replaces=replacement))
    return rows


def _catalog_rows(template, prose, source):
    content = template['content']
    if not C.marked_blocks(content, P.MARKER):
        return []
    try:
        catalog = P.catalog(content, required=True)
    except C.SkillError as exc:
        return [_row('reagent', None, None, None, source, status='pending', reason=str(exc))]
    if not catalog:
        return [_row('reagent', None, None, None, source, status='none', common=True)]
    rows = []
    for ident, entry in catalog.items():
        matches = [row for row in prose if row['category'] == 'reagent' and row['name'] == entry['name']
                   and row['stage'] is not None]
        if matches:
            for row in matches:
                rows.append(dict(row, id=ident, source=dict(source, id=ident, line=row['source']['line'])))
        else:
            rows.append(_row('reagent', entry['name'], None, None, dict(source, id=ident),
                             status='needed', id=ident))
    return rows


def _apply_plan(base, changes):
    rows, replacements = [], {}
    for row in changes:
        target = row.get('replaces')
        if target is None:
            rows.append(row)
            continue
        matches = [i for i, old in enumerate(base) if old['category'] == row['category']
                   and old['status'] == 'needed' and (old['stage'], old['step']) == (row['stage'], row['step'])
                   and target in (old.get('id'), old['name'])]
        if len(matches) != 1:
            rows.append(dict(row, status='pending', reason='替换对象待确认'))
            continue
        replacements.setdefault(matches[0], []).append(row)
    for index, row in enumerate(base):
        options = replacements.get(index)
        if options and len({(item['name'], item['status']) for item in options}) == 1:
            rows.extend(options)
        elif options:
            rows.extend(dict(item, status='pending', reason='同一物料有多个替换条目') for item in options)
        else:
            rows.append(row)
    return rows


def _dedupe(rows):
    unique = {}
    for row in rows:
        key = (row['category'], row['name'], row['stage'], row['step'], row['status'],
               row.get('common'), row.get('reason'))
        if key not in unique:
            unique[key] = {**row, 'sources': []}
        for source in row.get('sources', [row['source']]):
            if source not in unique[key]['sources']:
                unique[key]['sources'].append(source)
    return list(unique.values())


def _materials(template, request, stages):
    template_source = {'kind': 'template', **_template_source(template)} if template else None
    plan_source = {'kind': 'plan'}
    text = (template or {}).get('content', '')
    plan_text = request.get('plan', '')
    if template_source and template_source.get('source') == 'user':
        template_source = plan_source
        if text == plan_text:
            text = ''
    prose = _read_prose(text, template_source, stages)
    prose = _merge_mentions(prose, _mentions(request.get('template_mentions', []), text, template_source, stages))
    base = _dedupe([*_catalog_rows(dict(content=text), prose, template_source), *prose])
    plan_mentions = _mentions(request.get('plan_mentions', []), plan_text, plan_source, stages, plan=True)
    rows = _apply_plan(base, _merge_mentions(_read_prose(plan_text, plan_source, stages), plan_mentions))
    for sample in request.get('samples', []):
        name = sample.get('id') or sample.get('name')
        if not isinstance(name, str) or not name.strip():
            raise C.SkillError('所选样品须有编号或名称')
        rows.append(_row('sample', name, sample.get('stage'), sample.get('step'),
                         {'kind': 'sample', 'name': name}, status='needed',
                         common=sample.get('stage') is None))
    return _dedupe(rows)


def _merge_mentions(prose, mentions):
    addressed = {(row['source']['line'], row['category'], row['name']) for row in mentions}
    return [row for row in prose if (row['source']['line'], row['category'], row['name']) not in addressed] + mentions


def load_context(project, request):
    if eid := request.get('experiment'):
        state = W.peek_state(project, eid)
        template = S.template_for(project, {'experiment': eid, 'action': 'continue'}, state)
    else:
        state = {'stage_progress': request.get('session_progress', {})}
        selection = {k: request[k] for k in ('template', 'template_version', 'session_template') if k in request}
        if not selection and request.get('plan'):
            selection['plan'] = request['plan']
        template = S.template_for(project, selection | {'action': 'continue'}, state)
    return template, state


def _initial_scope(stages, request):
    sid = request.get('entry') or next((key for key, value in stages.items() if value['entry']), None)
    if sid not in stages or not stages[sid]['entry']:
        raise C.SkillError('准备清单需要合法的实验入口')
    selected, pending = {}, []
    while sid:
        selected[sid] = {step['id'] for step in stages[sid]['steps']}
        choices = stages[sid]['next']
        branch = request.get('branches', {}).get(sid)
        if branch is not None and branch not in choices:
            raise C.SkillError(f'{sid} 的准备清单分支不在所选方法中')
        if len(choices) > 1 and branch is None:
            pending.append(f'{stages[sid]["title"]}之后采用哪个分支待确认')
            break
        sid = branch or (choices[0] if choices else None)
    return selected, pending


def _unfinished(stages, progress, branches):
    """Find the next unexecuted step for each saved sample, including paused steps."""
    for sid, stage in stages.items():
        if sid not in progress:
            continue
        executed = progress[sid].get('steps', {})
        if next_step := next((step['id'] for step in stage['steps']
                              if not executed.get(step['id'], {}).get('executed')), None):
            yield sid, next_step
            continue
        successors = stage['next']
        successor = branches.get(sid) or (successors[0] if len(successors) == 1 else None)
        if successor and successor in successors and successor not in progress:
            yield successor, stages[successor]['steps'][0]['id']


def _continue_scope(stages, state, request):
    selected = {}
    progress = state.get('stage_progress', {})
    branches = {**state.get('branches', {}), **request.get('branches', {})}
    steps = request.get('steps') or []
    inferred = not steps and request.get('scope_confirmed') is not True
    if inferred and stages:
        steps = [dict(stage=sid, step=step, sample=sample)
                 for sample, stage_progress in progress.items()
                 for sid, step in _unfinished(stages, stage_progress, branches)]
        if not steps and not progress:
            entry = request.get('entry')
            if entry in stages and stages[entry]['entry']:
                steps = [dict(stage=entry, step=stages[entry]['steps'][0]['id'])]
    for step in steps:
        sid, step_id = step['stage'], step.get('step')
        if not isinstance(sid, str) or not sid.strip():
            raise C.SkillError('拟执行步骤须有明确的阶段或分组')
        if stages and (sid not in stages or step_id not in {item['id'] for item in stages[sid]['steps']}):
            raise C.SkillError('拟执行步骤不在所选方法中')
        candidates = [sample_progress[sid] for sample, sample_progress in progress.items()
                      if sid in sample_progress and (not step.get('sample') or sample == step['sample'])]
        if candidates and all(item['steps'].get(step_id, {}).get('executed') for item in candidates):
            if step.get('retry') is not True:
                continue
        selected.setdefault(sid, set()).add(step_id)
    pending = [] if request.get('scope_confirmed') is True else ['本次续接的其余执行范围待确认']
    return selected, pending


def _groups_for_rows(rows, stages, selected, continuing):
    labels = dict.fromkeys(selected or {})
    for row in rows:
        sid, step = row['stage'], row['step']
        if sid is None:
            continue
        if selected is None or sid in selected and (step is None or step in selected[sid] or None in selected[sid]):
            labels.setdefault(sid, None)
    result = {}
    for sid in labels:
        applicable = [r for r in rows if r['stage'] == sid and (
            selected is None or r['step'] is None or r['step'] in selected[sid] or None in selected[sid])]
        applicable.extend(r for r in rows if r.get('common') and r['status'] == 'none')
        groups = {key: [r for r in applicable if r['category'] == key] for key in CATEGORIES}
        result[sid] = dict(stage=sid, label=stages.get(sid, {}).get('title', sid),
                           categories={key: _category(items) for key, items in groups.items()})
    general = [row for row in rows if row['stage'] is None and
               (row.get('common') or not continuing) and not (row.get('common') and row['status'] == 'none' and result)]
    if general or not result:
        groups = {key: [r for r in general if r['category'] == key] for key in CATEGORIES}
        result[None] = dict(stage=None, label='通用与归属待确认' if result else '准备事项',
                            categories={key: _category(items) for key, items in groups.items()})
    return list(result.values())


def _category(rows):
    items = [row for row in rows if row['status'] == 'needed']
    absent = [row for row in rows if row['status'] == 'none']
    pending = [row for row in rows if row['status'] == 'pending']
    if items and absent and any(negative.get('common') or
                                (negative['stage'], negative['step']) == (item['stage'], item['step'])
                                for negative in absent for item in items):
        state = 'conflict'
    elif pending or not rows:
        state = 'pending'
    else:
        state = 'needed' if items else 'none'
    return dict(status=state, items=items, exclusions=absent, pending=pending)


def build(template, state, request):
    stages = _groups(template)
    continuing = request['intent'] == 'continue'
    if continuing:
        selected, pending = _continue_scope(stages, state, request)
        if not request.get('samples'):
            samples = {(step['sample'], step['stage']) for step in request.get('steps', [])
                       if step.get('sample') and step.get('step') in selected.get(step['stage'], ())}
            if not request.get('steps'):
                branches = state.get('branches', {}) | request.get('branches', {})
                samples = {(sample, sid) for sample, progress in state.get('stage_progress', {}).items()
                           for sid, step in _unfinished(stages, progress, branches)
                           if sid in progress and step in selected.get(sid, ())}
            request = request | {'samples': [dict(id=sample, stage=sid) for sample, sid in sorted(samples)]}
    else:
        selected, pending = _initial_scope(stages, request) if stages else (None, [])
    rows = _materials(template, request, stages)
    if any(row['stage'] is None and not row.get('common') for row in rows):
        pending.append('部分条目的适用阶段或步骤待确认')
    return dict(template=_template_source(template) if template else None, groups=_groups_for_rows(
        rows, stages, selected, continuing), scope_pending=pending,
        steps={sid: {step['id']: step['title'] for step in stage['steps']} for sid, stage in stages.items()})


def _escape(value):
    return re.sub(r'([\\\[\]<>*_])', r'\\\1', ' '.join(str(value).split()))


def _reference(source):
    kind = source['kind']
    if kind == 'template':
        label = f'方法 {source["name"]} {source["version"]}'
    elif kind == 'sample':
        label = '本次已选样品'
    else:
        label = '本次方案'
    if 'id' in source:
        label += f' · {source["id"]}'
    if 'line' in source:
        label += f' · 第 {source["line"]} 行'
    return _escape(label)


def render(checklist, *, continuing):
    heading = '跨天续接准备清单' if continuing else '实验前准备清单'
    lines = [f'## {heading}', '']
    for group in checklist['groups']:
        lines.extend((f'### {_escape(group["label"])}', ''))
        steps = checklist['steps'].get(group['stage'], {})
        for key, category in group['categories'].items():
            lines.append(f'- **{CATEGORIES[key]}**')
            for row in category['items'] + category['exclusions']:
                name = _escape(row['name']) if row['name'] else '无需求'
                if row['step']:
                    name = _escape(steps.get(row['step'], row['step'])) + ' · ' + name
                refs = '、'.join(_reference(source) for source in row['sources'])
                lines.append(f'  - {name}（{refs}）')
            if category['status'] in ('pending', 'conflict'):
                reasons = {row.get('reason') for row in category['pending']} - {None}
                message = '来源有冲突，待确认' if category['status'] == 'conflict' else '待确认'
                if reasons:
                    message += ' · ' + '、'.join(_escape(reason) for reason in sorted(reasons))
                lines.append(f'  - {message}')
        lines.append('')
    for message in checklist['scope_pending']:
        lines.append(f'- **待确认** · {_escape(message)}')
    return '\n'.join(lines).strip() + '\n'
