"""Pure conversational previews and explicitly confirmed, replay-safe stage actions."""
from __future__ import annotations
import argparse
import sys
sys.dont_write_bytecode = True
import copy
import json
import re
from datetime import date, datetime
from pathlib import Path
import _common as C
import _preparation_delivery as Delivery
import workflow as W
import stage_templates as T
import calendar_bridge as B
import allocate_id as A
import inventory as I
import experiment_skills as E
import record_history as H
import record_format as R


def digest(value): return C.sha256_text(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False))


def _clock_text(value, label):
    clock = str(value).strip()
    if not re.fullmatch(r'[0-9]{1,2}:[0-9]{2}', clock):
        raise C.SkillError(f'{label} 须提供有效的时刻，格式为 HH:mm')
    try:
        return datetime.strptime(clock, '%H:%M').strftime('%H:%M')
    except ValueError as exc:
        raise C.SkillError(f'{label} 时间无效') from exc


def _prepare_relative_time(value, raw_input, label):
    evidence = value.get('time_evidence')
    if not evidence: return
    raw = str(value.get('raw', '')).strip()
    if not raw or raw not in raw_input or not evidence.get('read_at') or evidence.get('estimated') is not True:
        raise C.SkillError(f'{label} 相对时间缺少原话、读取时刻或估计依据')
    timestamp = str(evidence['read_at'])
    if timestamp.endswith('Z'):
        timestamp = timestamp[:-1] + '+00:00'
    try:
        read_at = datetime.fromisoformat(timestamp)
    except ValueError as exc:
        raise C.SkillError(f'{label} 读取时刻无效') from exc
    if read_at.utcoffset() is None:
        raise C.SkillError(f'{label} 读取时刻须包含时区偏移')
    candidate = evidence.get('candidate')
    evidence['candidate'] = (_clock_text(candidate, label) if candidate is not None
                             else read_at.astimezone(C.CN_TZ).strftime('%H:%M'))
    if evidence.get('confirmed') is True:
        _clock_text(value.get('value'), label)
    elif value.get('value') is None:
        value['value'] = evidence['candidate']


def _time_pending(value):
    evidence = value.get('time_evidence')
    return bool(evidence and evidence.get('confirmed') is not True)


def _display_actual_value(item, label):
    if item.get('kind') == 'time' or item.get('time_evidence'):
        return _clock_text(item['value'], label)
    unit = item.get('unit')
    return str(item['value']) + (' ' + str(unit) if unit else '')


def fresh(eid):
    return W.defaults({'version': 4, 'experiment': eid, 'inputs': [], 'record': None, 'analysis': {},
                       'result_tasks': {}, 'inventory': 'unknown', 'inventory_reason': None, 'issues': [],
                       'archived': False, 'archived_at': None, 'record_round': 0})


def receipt_path(p, action_id): return p.state / 'actions' / (C.sha256_text(action_id) + '.json')


def template_for(p, draft, state):
    snapshot = state.get('template_snapshot')
    if snapshot:
        template = T.frozen(p, snapshot)
        if draft.get('template') and draft['template'] != template['name'] and draft['action'] != 'upgrade':
            raise C.SkillError('继续实验不得静默切换模板')
        return template
    if draft.get('plan'):
        plan = draft['plan']
        name = plan if '\n' not in plan and '\r' not in plan else '用户提供的方案'
        return {'name': name, 'format': 'plain', 'version': 'user-provided',
                'source': 'user', 'content': plan, 'sha256': C.sha256_text(plan), 'data': None}
    # Old ordinary records do not acquire a staged template from a changed project default.
    if draft.get('blank') and not draft.get('template'): return None
    if draft.get('experiment') and not draft.get('template'): return None
    if draft.get('session_template') is not None:
        template = copy.deepcopy(draft['session_template'])
        if (not isinstance(template, dict) or template.get('name') != draft.get('template') or
                template.get('version') != str(draft.get('template_version')) or
                not isinstance(template.get('content'), str) or
                C.sha256_text(template['content']) != template.get('sha256')):
            raise C.SkillError('会话模板内容或版本不一致')
        if template.get('format') == 'staged':
            if T.parse_content(template['content']) != template.get('data'):
                raise C.SkillError('会话阶段模板解析内容不一致')
        elif template.get('format') != 'plain':
            raise C.SkillError('会话模板格式无效')
        if 'record_layout' in template:
            layout = template['record_layout']
            if not isinstance(layout, str) or C.sha256_text(layout) != template.get('record_layout_sha256'):
                raise C.SkillError('会话配套记录模板校验失败')
            R.render('pending-experiment', template=template)
        return template
    selected = T.select(p, draft.get('template'), draft.get('template_version'),
                        record_ref=draft.get('record_ref'), field_actions=draft.get('field_actions'),
                        generic_record=draft.get('generic_record', False))
    if selected and 'record_layout' not in selected:
        import template_center
        selected = template_center.choose(p, selected, None)
    return selected


def _stages(template): return {s['id']: s for s in ((template or {}).get('data') or {}).get('stages', [])}


def _sample_ids(draft, state):
    result = set(state.get('stage_progress', {}))
    for raw in draft.get('samples', []): result.add(raw if isinstance(raw, str) else raw['id'])
    result.update(op['sample'] for op in draft.get('operations', []))
    result.update(item['sample'] for item in draft.get('calculations', []))
    return sorted(result)


def _record_operation(draft, state, changes, operation, text, *, attempt=1, adopt=None):
    identity = {field: C.safe_id(operation.get(field, '')) for field in ('sample', 'stage', 'step')}
    identity['attempt'] = attempt
    key = C.safe_id(operation.get('operation_id') or 'op-' + digest(identity))
    operations = state.setdefault('record_operations', {})
    previous = operations.get(key, {})
    if previous and any(previous.get(field) != value for field, value in identity.items()):
        raise C.SkillError('操作标识已用于另一项操作')
    correcting = draft['action'] == 'correct'
    if 'text' in operation and previous.get('text', text) != text and not correcting:
        raise C.SkillError('已记录的实际操作变化须明确更正')
    actual_date = R.operation_date(operation.get('actual_date', previous.get('date') or draft.get('actual_date')))
    if actual_date is None:
        actual_date = previous.get('date')
    if previous.get('date') and previous['date'] != actual_date and not correcting:
        raise C.SkillError('同一操作的日期变更需明确更正，多次操作须使用各自标识或尝试')
    if not previous or not previous.get('executed') or previous['date'] != actual_date or correcting:
        operations[key] = dict(identity, date=actual_date, executed=True, text=text)
        changes[key] = {'text': text, 'date': actual_date,
                        'move': bool(previous and previous['date'] != actual_date),
                        'previous_date': previous.get('date'), 'same_text': previous.get('text') == text,
                        'correction': correcting, 'adopt': adopt}
    return key


def _linked_calculations(draft, state):
    operations = state.get('record_operations', {})
    calculations = state['calculations']
    links = state.setdefault('calculation_operations', {})
    explicit = draft.get('calculation_links', {})
    if not isinstance(explicit, dict) or any(key not in calculations for key in explicit):
        raise C.SkillError('计算归属须引用已有计算标识')
    by_operation = {}
    for key, item in calculations.items():
        identity = (item['sample'], item['stage'], item['step'])
        selected = explicit.get(key, links.get(key, item.get('operation_id')))
        if selected is not None:
            selected = C.safe_id(selected)
            target = operations.get(selected)
            if key in explicit and target is None:
                raise C.SkillError('计算归属须引用实际操作标识')
            if target and (*identity, item['attempt']) != (target['sample'], target['stage'], target['step'], target['attempt']):
                raise C.SkillError('计算与对应操作的样品、阶段、步骤或尝试不一致')
            if key in explicit:
                links[key] = selected
        else:
            matches = [op_id for op_id, op in operations.items() if op['executed'] and
                       (op['sample'], op['stage'], op['step'], op['attempt']) == (*identity, item['attempt'])]
            selected = matches[0] if len(matches) == 1 else None
            target = operations.get(selected)
        if target and target['executed'] and target['date']:
            links[key] = selected
            by_operation[selected] = by_operation.get(selected, '') + E.render_inline(key, item)
    return by_operation


def _advance(p, draft, state, template, sample_data, operation_changes):
    stages = _stages(template)
    lines, conditions = [], []
    branches = state.setdefault('branches', {})
    for sid, target in draft.get('branches', {}).items():
        if sid not in stages or target not in stages[sid]['next']: raise C.SkillError('分支不在模板允许路径中')
        branches[sid] = target
    adjustment = draft.get('adjustment')
    if adjustment and (adjustment.get('confirmed') is not True or not adjustment.get('reason')):
        raise C.SkillError('超模板调整须明确确认及理由')
    if draft.get('entry'):
        definition = stages.get(draft['entry'])
        if not definition or not definition['entry']: raise C.SkillError('无效初始入口')
        for sample in sample_data:
            if not state['stage_progress'].get(sample):
                state['stage_progress'][sample] = {definition['id']: {'attempt': 1, 'steps': {},
                    'input': copy.deepcopy(sample_data[sample].get('produced_by'))}}
                origin = sample_data[sample].get('produced_by')
                lines.append(f'- 输入样品 [[{sample}]]' + (f'；来源实验 [[{origin["experiment"]}]]；来源阶段 {origin["stage"]}' if origin else ''))
    for retry in draft.get('retry', []):
        sid, stage_id = retry['sample'], retry['stage']
        progress = state['stage_progress'].get(sid, {}).get(stage_id)
        if not progress or not retry.get('reason'): raise C.SkillError('重做须有原尝试和理由')
        state['attempts'].append({'sample': sid, 'stage': stage_id, 'previous': copy.deepcopy(progress), 'reason': retry['reason']})
        state['stage_progress'][sid][stage_id] = {'attempt': progress['attempt'] + 1, 'steps': {}}
    for op in draft.get('operations', []):
        sample, stage_id, step_id = op['sample'], op['stage'], op['step']
        definition = stages.get(stage_id)
        if not definition: raise C.SkillError(f'未知阶段 {stage_id}')
        step = next((s for s in definition['steps'] if s['id'] == step_id), None)
        if not step: raise C.SkillError(f'未知步骤 {step_id}')
        if not isinstance(op.get('executed'), bool): raise C.SkillError('须明确步骤是否实际执行')
        progress = state['stage_progress'].setdefault(sample, {})
        if stage_id not in progress:
            if not progress:
                if not definition['entry'] and not adjustment: raise C.SkillError('该阶段不是允许的初始入口')
                if draft.get('entry') and draft['entry'] != stage_id: raise C.SkillError('操作阶段与所选入口不符')
            else:
                predecessors = [s for s in stages.values() if stage_id in s['next'] and s['id'] in progress]
                ready = [s for s in predecessors if all(progress[s['id']]['steps'].get(x['id'], {}).get('complete') for x in s['steps'])
                         and (len(s['next']) == 1 or branches.get(s['id']) == stage_id)]
                if not ready and not adjustment: raise C.SkillError('前序步骤尚未满足，或分支尚未明确选择')
            progress[stage_id] = {'attempt': 1, 'steps': {}, 'input': copy.deepcopy(sample_data[sample].get('produced_by'))}
        current = progress[stage_id]
        material = sample_data[sample]
        unmet = [key for key in definition['requires'] if material.get(key) is None]
        if definition['input_types'] and material.get('material_type') not in definition['input_types']:
            unmet.append('material_type')
        if material.get('status') in ('discarded', 'depleted'): unmet.append('available_sample')
        if current.get('needs_review'): unmet.append('source_review')
        current['conditions'] = unmet
        conditions.extend(f'{sample}/{stage_id}: {key}' for key in unmet)
        values, missing = T.values(p, step, op.get('values', {}), op.get('confirmed_fields', []))
        for fid, value in list(values.items()):
            if _time_pending(value):
                values.pop(fid); missing.append(fid)
        old = current['steps'].get(step_id)
        info = {'executed': op['executed'], 'values': values, 'missing': missing,
                'complete': op['executed'] and not missing, 'source': draft['action_id']}
        if old and old.get('executed') and (old['values'] != values or not op['executed']):
            if draft['action'] != 'correct' or not draft.get('reason'):
                raise C.SkillError('已执行事实变化须使用 correct 并说明依据')
            state['corrections'].append({'sample': sample, 'stage': stage_id, 'step': step_id,
                                         'before': old, 'after': info, 'reason': draft['reason'], 'source': draft['action_id']})
            state['review_links'].append({'samples': [sample], 'stage': stage_id, 'reason': draft['reason']})
        current['steps'][step_id] = info
        explicit_operation = 'operation_id' in op or 'actual_date' in op
        if op['executed'] and (not old or old.get('values') != values or not old.get('executed') or
                               draft.get('retry') or old.get('operation_id') or explicit_operation):
            rendered = []
            for key, value in values.items():
                label = next(f['label'] for f in step['fields'] if f['id'] == key)
                status = {'unmeasured': '未测定', 'not_applicable': '不适用'}.get(value.get('status'))
                actual = status or _display_actual_value(value, label)
                rendered.append(f'{label}｜{actual}')
            line = f'- {definition["title"]} / {step["title"]}；样品 [[{sample}]]；' + '；'.join(rendered)
            operation = dict(op)
            if old and old.get('operation_id'):
                operation.setdefault('operation_id', old['operation_id'])
            info['operation_id'] = _record_operation(
                draft, state, operation_changes, operation, line,
                attempt=current['attempt'], adopt=line if old and old.get('executed') and not old.get('operation_id') else None)
        elif not op['executed'] and old and old.get('operation_id'):
            info['operation_id'] = old['operation_id']
            state['record_operations'][old['operation_id']]['executed'] = False
    for review in draft.get('resolve_reviews', []):
        if review.get('confirmed') is not True or not review.get('reason'): raise C.SkillError('复核完成须明确确认及依据')
        progress = state['stage_progress'].get(review['sample'], {}).get(review['stage'])
        if not progress: raise C.SkillError('复核对象不存在')
        definition = stages[review['stage']]
        for step in definition['steps']:
            if step['id'] in progress['steps']:
                info = progress['steps'][step['id']]
                actual = copy.deepcopy(info['values'])
                for value in actual.values(): value['source'] = 'user'
                checked, missing = T.values(p, step, actual)
                if missing: raise C.SkillError('新模板必填数据仍缺失，不能结束复核')
                info.update(values=checked, missing=[], needs_review=False, complete=info['executed'])
        progress['needs_review'] = False
        state.setdefault('reviews', []).append(copy.deepcopy(review))
    if adjustment: state.setdefault('adjustments', []).append(copy.deepcopy(adjustment))
    return lines, conditions


def prompts(state, template, sample_data):
    out = []
    for sample, stages in state['stage_progress'].items():
        for sid, progress in stages.items():
            definition = T.stage(template, sid)
            material = sample_data[sample]
            conditions = [k for k in definition['requires'] if material.get(k) is None]
            if definition['input_types'] and material.get('material_type') not in definition['input_types']:
                conditions.append('material_type')
            if progress.get('needs_review'): conditions.append('source_review')
            if material.get('status') in ('discarded', 'depleted'): conditions.append('available_sample')
            if conditions:
                out.append({'sample': sample, 'stage': sid, 'conditions': conditions}); continue
            for step in definition['steps']:
                info = progress['steps'].get(step['id'], {})
                if not info.get('complete'):
                    fields = [dict(f, needs_confirmation=True) for f in step['fields']
                              if f['id'] not in info.get('values', {})]
                    out.append({'sample': sample, 'stage': sid, 'step': step['id'], 'title': step['title'],
                                'fields': fields, 'executed': info.get('executed', False)})
                    break
            else:
                if definition['next']:
                    out.append({'sample': sample, 'stage': sid, 'choose_next_stage': definition['next'],
                                'guidance': '核对或选择下一阶段的实际输入样品，不把来源样品自动当作新产物'})
    return out


def question_plan(stage_prompts, conflicts=(), actual_values=(), operations=()):
    """Current blocking questions for the host UI; later steps stay deferred."""
    questions = []
    for item in conflicts:
        if item.get('resolved') is True: continue
        field = str(item.get('field', '')).strip()
        values = item.get('values', [])
        if not field or not isinstance(values, list): raise C.SkillError('冲突须列明字段和候选值')
        options = [str(value) for value in values if str(value).strip()]
        questions.append({'kind': 'choice' if 2 <= len(options) <= 3 else 'text', 'field': field,
                          'title': f'{field} 有冲突，请确认实际值' + (f'（已给出：{"、".join(options)}）' if len(options) > 3 else ''),
                          'options': options if 2 <= len(options) <= 3 else []})
    for item in actual_values:
        evidence = item.get('time_evidence') or {}
        if evidence and evidence.get('confirmed') is not True:
            candidate = evidence.get('candidate')
            questions.append({'kind': 'choice' if candidate else 'text', 'field': item.get('label'),
                              'title': f'请确认{item.get("label")}的北京时间',
                              'options': [candidate] if candidate else []})
    for op in operations:
        for field, value in op.get('values', {}).items():
            evidence = value.get('time_evidence') if isinstance(value, dict) else None
            if evidence and evidence.get('confirmed') is not True:
                candidate = evidence.get('candidate')
                questions.append({'kind': 'choice' if candidate else 'text', 'field': field,
                                  'title': f'请确认{field}的北京时间',
                                  'options': [candidate] if candidate else []})
    for prompt in stage_prompts:
        prefix = '/'.join(str(prompt.get(key)) for key in ('sample', 'stage', 'step') if prompt.get(key))
        for condition in prompt.get('conditions', []):
            questions.append({'kind': 'text', 'field': condition, 'title': f'{prefix}：请核对 {condition}', 'options': []})
        if prompt.get('choose_next_stage'):
            questions.append({'kind': 'choice', 'field': 'next_stage',
                              'title': f'{prefix}：请选择实际后续阶段', 'options': prompt['choose_next_stage']})
        for field in prompt.get('fields', []):
            if field.get('required'):
                questions.append({'kind': 'text', 'field': field['id'],
                                  'title': f'{prefix}：请提供{field["label"]}', 'options': []})
    unique, seen = [], set()
    for question in questions:
        key = (question['field'], question['title'])
        if key not in seen: unique.append(question); seen.add(key)
    return {'questions': unique[:3], 'remaining': len(unique) - min(len(unique), 3),
            'fallback': [f'{i}. {q["title"]}' for i, q in enumerate(unique[:3], 1)]}


def actual_lines(draft, state):
    lines, pending = [], []
    for item in draft.get('actual_values', []):
        if not isinstance(item, dict) or item.get('source') != 'user':
            raise C.SkillError('单项实际值须来自用户提供或确认')
        label, raw = str(item.get('label', '')).strip(), str(item.get('raw', '')).strip()
        value = item.get('value')
        if not label or not raw or raw not in draft['raw_input'] or value is None or '\n' in label:
            raise C.SkillError('单项实际值缺少标签、原话或已确认值')
        if _time_pending(item):
            pending.append(label); continue
        display = _display_actual_value(item, label)
        lines.append(f'{label}｜{display}')
        if not any(x.get('action_id') == draft['action_id'] and x.get('label') == label
                   for x in state.setdefault('actual_values', [])):
            state['actual_values'].append(dict(item, action_id=draft['action_id']))
    return lines, pending


def refresh_followups(state, eid, template, entry=None):
    stages = _stages(template)
    if not stages: return
    grouped = {}
    for sample, progress in state['stage_progress'].items():
        roots = list(progress) or ([entry] if entry else [])
        visited = set()
        def walk(sid):
            if sid in visited: return
            visited.add(sid); definition = stages[sid]
            info = progress.get(sid, {}).get('steps', {})
            remaining = [f'{sample}: {step["title"]}' for step in definition['steps'] if not info.get(step['id'], {}).get('executed')]
            missing = [f'{sample}/{step}: {field}' for step, value in info.items() for field in value.get('missing', [])]
            group = grouped.setdefault(sid, {'samples': [], 'remaining': [], 'missing': []})
            group['samples'].append(sample); group['remaining'].extend(remaining); group['missing'].extend(missing)
            nxt = definition['next']
            if len(nxt) > 1:
                choice = state.get('branches', {}).get(sid)
                if choice:
                    inherited = any(choice in other and (other[choice].get('input') or {}).get('stage') == sid and
                                    sample in (other[choice].get('input') or {}).get('inputs', [])
                                    for other in state['stage_progress'].values())
                    if not inherited: walk(choice)
                else: group['missing'].append('需选择后续分支：' + '、'.join(nxt))
            elif nxt:
                inherited = any(nxt[0] in other and (other[nxt[0]].get('input') or {}).get('stage') == sid and
                                sample in (other[nxt[0]].get('input') or {}).get('inputs', [])
                                for other in state['stage_progress'].values())
                if not inherited: walk(nxt[0])
        for sid in roots: walk(sid)
    existing_stages = {x['stage'] for x in state['followups'].values()}
    for sid, group in grouped.items():
        if group['remaining'] or group['missing'] or sid in existing_stages:
            B.enqueue(state, eid, sid, stages[sid]['title'], group['samples'], group['remaining'], group['missing'])


def _insert(text, heading, addition):
    if not addition: return text
    if heading not in text: raise C.SkillError(f'记录缺少 {heading}')
    start = text.index(heading) + len(heading)
    match = re.search(r'^## ', text[start:], re.M)
    end = start + match.start() if match else len(text)
    return text[:end].rstrip() + '\n' + addition + '\n\n' + text[end:]


def _results(p, draft, state, record, eid):
    results = draft.get('results', [])
    if not isinstance(results, list): raise C.SkillError('results 须为结果数组')
    if draft['action'] == 'final_results' and results:
        # Explicit submissions supersede the record-wide checkbox snapshot.
        for key, task in list(state['result_tasks'].items()):
            if task.get('source') == 'checkbox':
                state.setdefault('result_history', []).append(state['result_tasks'].pop(key))
    seen = set()
    for item in results:
        key = C.safe_id(item['id'])
        if key in seen: raise C.SkillError('结果任务 ID 重复')
        seen.add(key)
        text = item.get('text', '').strip()
        files = item.get('files', [])
        if text and text not in draft['raw_input']: raise C.SkillError('结果文字须可在本次原话中追溯')
        file_entries = []
        for raw in files:
            path = W.local_path(p, raw).resolve()
            if not path.is_relative_to(p.experiment_dir(eid)) or not path.is_file():
                raise C.SkillError('结果附件须先按附件规则归入本实验')
            file_entries.extend(W.snapshot_files([path], p))
        section = W.result_section(record)
        additions = []
        if text and text not in section: additions.append(text)
        for f in file_entries:
            path = W.local_path(p, f['path'])
            if path.name not in section: additions.append(f'- [{path.name}]({path.relative_to(p.experiment_dir(eid)).as_posix()})')
        record = _insert(record, '## 结果', '\n'.join(additions))
        complete = bool(text or files) and not item.get('missing')
        task = {'status': 'completed' if complete else 'pending', 'files': file_entries, 'analysis_tasks': [],
                'completed_at': C.ts_now() if complete else None, 'missing': list(item.get('missing', []))}
        if text:
            task['text_evidence'] = {'text': text, 'request_id': draft.get('request_id', draft['action_id']),
                                     'sha256': C.sha256_text(text), 'source_sha256': C.sha256_text(draft['raw_input'])}
        state['result_tasks'][key] = task
    if draft['action'] == 'final_results':
        if draft.get('submission_kind') != 'final': raise C.SkillError('最终结果动作须有明确 final 意图，不能仅由关键词推断')
        scope = draft.get('result_scope') or list(state['result_tasks'])
        if set(state['result_tasks']) - set(scope): raise C.SkillError('已有请求结果尚在范围外，需先明确处理，不能静默丢弃')
        complete = bool(scope) and all(state['result_tasks'].get(k, {}).get('status') == 'completed' for k in scope)
        prior = state.get('archive_request')
        if prior:
            state.setdefault('archive_history', []).append(prior)
        state['archive_request'] = {'status': 'pending', 'request_id': draft['action_id'], 'scope': scope,
                                    'reason': None if complete else '结果范围或必要信息待补'}
    return record


def preview(p, draft):
    if not isinstance(draft, dict) or draft.get('action') not in ('confirm', 'pause', 'final_results', 'correct', 'upgrade'):
        raise C.SkillError('保存动作须为 confirm/pause/final_results/correct/upgrade')
    if not isinstance(draft.get('action_id'), str) or not draft['action_id'].strip() or not draft.get('raw_input'):
        raise C.SkillError('动作需要稳定 action_id 和用户原话 raw_input')
    preparation_deliveries = Delivery.session_receipts(draft.get('preparation_deliveries', []), C.now_cn())
    if preparation_deliveries and draft.get('experiment'):
        raise C.SkillError('会话准备提醒凭据仅随本实验首次保存关联')
    input_draft = draft
    draft = copy.deepcopy(draft)
    for item in draft.get('actual_values', []):
        if isinstance(item, dict):
            _prepare_relative_time(item, draft['raw_input'], item.get('label', '单项实际值'))
    for operation in draft.get('operations', []):
        supplied = operation.get('values', {})
        if isinstance(supplied, dict):
            for field, item in supplied.items():
                if isinstance(item, dict):
                    _prepare_relative_time(item, draft['raw_input'], field)
    for conflict in draft.get('conflicts', []):
        if conflict.get('resolved') is True and not str(conflict.get('value', '')).strip():
            raise C.SkillError('冲突标记为已解决时须给出经确认的实际值')
    eid = draft.get('experiment') or 'pending-experiment'
    state = W.peek_state(p, eid) if draft.get('experiment') else fresh(eid)
    state_before = copy.deepcopy(state)
    if draft.get('agenda_id'):
        import desk_calendar
        desk_calendar.check_plan(p,draft)
    for conflict in draft.get('conflicts', []):
        if conflict.get('resolved') is True:
            state.setdefault('input_resolutions', []).append(dict(conflict, action_id=draft['action_id']))
    template = template_for(p, draft, state)
    actual_date = draft.get('actual_date', state.get('actual_date'))
    if actual_date:
        try: date.fromisoformat(actual_date)
        except (ValueError, TypeError) as exc: raise C.SkillError('实际日期须为 YYYY-MM-DD') from exc
        state['actual_date'] = actual_date
    sample_data, sample_hashes = {}, {}
    if (p.samples / '.transaction.json').exists(): raise C.SkillError('库存事务待恢复，不能预览未完成台账')
    for sid in _sample_ids(draft, state):
        path, data, _ = C.load_sample(p, sid)
        sample_data[sid] = data; sample_hashes[sid] = C.sha256_file(path)
    old_record = p.experiment_dir(eid) / C.RECORD_NAME
    is_new = not old_record.is_file()
    text = old_record.read_text(encoding='utf-8') if not is_new else R.render(
        eid, actual_date=actual_date, project=p.root.name, purpose=draft.get('purpose'), template=template)
    old_layout = not is_new and R.has_standalone_calculations(text)
    if 'edited_record' in draft:
        if not is_new and C.sha256_file(old_record) != draft.get('base_hash'):
            raise C.SkillError('记录已更新，请重新合并')
        text = draft['edited_record']
        if not isinstance(text, str) or not text.strip() or eid not in text:
            raise C.SkillError('记录缺少实验编号或正文')
        if not is_new and not R.is_canonical(old_record.read_text(encoding='utf-8')) and R.is_canonical(text):
            raise C.SkillError('请先通过原工作流预览并确认旧布局迁移')
        if not all(h in text for h in ('## 目的','## 实验方案','## 结果','## 附件')):
            raise C.SkillError('记录缺少必要章节')
    if template and not state_before.get('template_snapshot') and not is_new:
        text = _insert(text, '## 实验方案', f'参考模板：{template["name"]}；版本：{template["version"]}；来源：{template["source"]}')
    if draft.get('actual_date') and state_before.get('actual_date') != actual_date:
        lines = []
        for line in text.splitlines(keepends=True):
            if re.match(r'^实际(?:实验)?日期[：:]', line):
                line = f'实际实验日期：{actual_date}\n'
            elif re.match(r'^\|\s*实际(?:实验)?日期\s*\|', line):
                cells = line.split('|'); cells[2] = ' ' + actual_date + ' '; line = '|'.join(cells)
            lines.append(line)
        text = ''.join(lines)
    template_upgrade = None
    if draft['action'] == 'upgrade':
        target = T.select(p, draft.get('target_template'), draft.get('target_template_version'))
        if not template or not target:
            raise C.SkillError('升级须明确原方法及目标方法')
        if template['format'] == target['format'] == 'plain':
            mapped = state['stage_progress']
        else:
            if not draft.get('mapping'): raise C.SkillError('升级须提供阶段和步骤映射')
            stages = draft['mapping'].get('stages', {})
            steps = draft['mapping'].get('steps', {})
            mapped = T.upgrade_preview(state, template, target, stages, steps)['mapped']
            for item in list(state['calculations'].values()) + list(state['record_operations'].values()):
                old_stage = item['stage']
                item['stage'] = stages.get(old_stage, old_stage)
                item['step'] = steps.get(f'{old_stage}/{item["step"]}', item['step'])
        template_upgrade = E.formula_upgrade(state, template, target)
        state.setdefault('template_history', []).append({'snapshot': state.get('template_snapshot'), 'progress': copy.deepcopy(state['stage_progress'])})
        state['stage_progress'] = mapped; template = target
        state['template_snapshot'] = None
    operation_changes = {}
    method_lines, conditions = (_advance(p, draft, state, template, sample_data, operation_changes)
                                if template and template['format'] == 'staged' else ([], []))
    if draft.get('operations') and (not template or template['format'] != 'staged'):
        raise C.SkillError('阶段操作需要显式选择阶段模板；普通记录可提供 method_text')
    value_lines, pending_times = actual_lines(draft, state)
    method_lines.extend(value_lines)
    if draft.get('method_text'): method_lines.append(draft['method_text'])
    for operation in draft.get('method_operations', []):
        value = operation.get('text')
        attempt = operation.get('attempt', 1)
        if not isinstance(value, str) or not value.strip() or type(attempt) is not int or attempt < 1:
            raise C.SkillError('操作须提供实际内容，尝试号须为正整数')
        if operation.get('executed', True) is not True:
            raise C.SkillError('method_operations 只接受实际操作')
        _record_operation(draft, state, operation_changes, operation, value, attempt=attempt)
    text = R.append_method(text, '\n'.join(method_lines))
    computed = E.prepare(p, draft, state, template, template_upgrade)
    if template and template['format'] == 'staged':
        for calculation in state['calculations'].values():
            definition = T.stage(template, calculation['stage'])
            if not any(step['id'] == calculation['step'] for step in definition['steps']):
                raise C.SkillError('计算关联了未知模板步骤')
    inline = _linked_calculations(draft, state)
    text = R.write_operations(text, operation_changes, {} if old_layout else inline)
    if old_layout and computed['changed']:
        text = R.update_standalone_calculations(text, state_before['calculations'], state['calculations'], computed['changed'])
    if draft['action'] == 'pause':
        state['segments'].append({'action_id': draft['action_id'], 'status': 'completed', 'steps': copy.deepcopy(draft.get('operations', []))})
    if draft['action'] == 'pause' or state['followups']:
        refresh_followups(state, eid, template, draft.get('entry'))
    text = _results(p, draft, state, text, eid)
    if 'edited_record' in draft and not is_new:
        old_text = old_record.read_text(encoding='utf-8')
        if W.result_section(old_text) != W.result_section(draft['edited_record']):
            for task_id in draft.get('affects_results', []):
                if task_id in state['result_tasks'] and task_id not in {r['id'] for r in draft.get('results', [])}:
                    W.invalidate_results(state, [task_id])
    if 'important' in draft:
        if not isinstance(draft['important'], bool): raise C.SkillError('important 须为布尔值')
        state['important'] = draft['important']
    elif old_record.is_file(): state['important'] = W.metadata.importance(old_record.read_text(encoding='utf-8'))
    status, at = W.document_properties(state, old_record.read_text(encoding='utf-8')
                                       if old_record.is_file() else None, draft.get('completed'))
    text = W.metadata.render(text, status, at, previous=old_record.read_text(encoding='utf-8') if old_record.is_file() else None,
                             important=state.get('important'))
    previous=old_record.read_text(encoding='utf-8') if not is_new else None
    if is_new or R.is_canonical(previous):
        R.validate(text, eid, allow_standalone=old_layout and not is_new,previous=previous)
        state['record_format'] = 'canonical'
    if R.unresolved(text,previous): raise C.SkillError('正式记录不能包含模板占位符或 TODO')
    if draft['action'] == 'correct' and not draft.get('reason'): raise C.SkillError('更正缺少依据')
    if W.result_section(text) != (W.result_section(old_record.read_text(encoding='utf-8')) if old_record.is_file() else ''):
        affected = draft.get('affects_results')
        old_tasks = (set(state_before['result_tasks']) & set(state['result_tasks'])) - {r['id'] for r in draft.get('results', [])}
        if old_tasks and affected is None: raise C.SkillError('结果章节变动须明确 affects_results（无影响时显式 []）')
        for task_id in affected or []:
            if task_id in old_tasks: W.invalidate_results(state, [task_id])
    inventory_plan = None
    if draft.get('inventory_items'):
        inventory_plan = I.preview_plan(p, eid, draft['inventory_items'], require_experiment=bool(draft.get('experiment')))
    # Bind the complete current state, record, sample snapshots, template content and action.
    token = digest({'draft': input_draft, 'state': state_before, 'record': C.sha256_file(old_record) if old_record.is_file() else None,
                    'samples': sample_hashes, 'template': (template or {}).get('sha256'),
                    'record_layout': (template or {}).get('record_layout_sha256'),
                    'record_ref': (template or {}).get('record_ref'),
                    'inventory': inventory_plan['hash'] if inventory_plan else None,
                    'skill': (computed['package'] or {}).get('sha256'), 'calculations': state['calculations']})
    stage_prompts = prompts(state, template, sample_data) if template and template['format'] == 'staged' else []
    questions = question_plan(stage_prompts, draft.get('conflicts', []), draft.get('actual_values', []), draft.get('operations', []))
    return {'preview_hash': token, 'record': text, 'state': state, 'template': template,
            'completion_conflict': state['document_flags']['conflict'],
            'skill': computed['resolution'], 'skill_upgrade': computed['upgrade'], 'template_upgrade': template_upgrade,
            'calculations': list(state['calculations'].values()), '_skill_package': computed['package'],
            '_preparation_deliveries': preparation_deliveries,
            'inventory': inventory_plan, 'conditions': conditions,
            'next_action': 'resolve_conditions' if conditions or questions['questions'] else 'review_and_confirm',
            'prompts': stage_prompts, 'questions': questions, 'pending_times': pending_times,
            'remaining': list(state['followups'].values())}


def save(p, draft, preview_hash, confirmed_by, inventory_hash=None, *, planning_writes=None):
    if not confirmed_by or not confirmed_by.strip(): raise C.SkillError('保存须记录明确确认来源')
    action_id = draft.get('action_id', '')
    path = receipt_path(p, action_id)
    W.recover_actions(p)
    if path.exists():
        receipt = json.loads(path.read_text(encoding='utf-8'))
        if receipt['draft_hash'] != digest(draft): raise C.SkillError('同动作标识不能重解释为其他操作')
        return continue_action(p, receipt)
    prepared = preview(p, draft)
    pending_operation_times = any(isinstance(value, dict) and _time_pending(value)
                                  for op in draft.get('operations', []) for value in op.get('values', {}).values())
    if any(item.get('resolved') is not True for item in draft.get('conflicts', [])) or prepared['pending_times'] or pending_operation_times:
        raise C.SkillError('阻断性冲突或相对时间尚未确认，不能保存为事实')
    if prepared['preview_hash'] != preview_hash: raise C.SkillError('预览后记录、样品或模板发生变化，请重读并确认')
    if inventory_hash is not None and (not prepared['inventory'] or prepared['inventory']['hash'] != inventory_hash):
        raise C.SkillError('库存确认与已展示清单不符')
    eid = draft.get('experiment') or A.allocate_experiment(p, reservation_key=action_id)
    state = prepared['state']; state['experiment'] = eid
    for attachment in draft.get('desktop_files',[]):
        state.setdefault('desktop_attachment_ids',[]).append(C.safe_id(attachment['id']))
    state['template_snapshot'] = T.freeze(p, eid, prepared['template'])
    skill_writes = {}
    if prepared['_skill_package']:
        state['skill_snapshot'], skill_writes = E.snapshot_writes(p, eid, prepared['_skill_package'])
    text = prepared['record']
    if not draft.get('experiment'):
        text = text.replace('pending-experiment', eid)
    if state.get('record_format') == 'canonical':
        current=p.experiment_dir(eid)/C.RECORD_NAME
        R.validate(text, eid, allow_standalone=R.has_standalone_calculations(text),
                   previous=current.read_text(encoding='utf-8') if current.is_file() else None)
    # New follow-up identity must use the allocated experiment id, not preview placeholder.
    if not draft.get('experiment'):
        state['followups'] = {}
        if draft['action'] == 'pause': refresh_followups(state, eid, prepared['template'], draft.get('entry'))
    request_id = draft.get('request_id', action_id)
    raw_path = p.experiment_dir(eid) / '原始输入' / (C.sha256_text(request_id) + '.txt')
    registry_path = p.state / 'requests.json'
    registry = json.loads(registry_path.read_text(encoding='utf-8')) if registry_path.is_file() else {}
    source_entry = {'experiment': eid, 'sha256': C.sha256_text(draft['raw_input'])}
    if request_id in registry and registry[request_id] != source_entry: raise C.SkillError('请求标识已用于不同内容或实验')
    registry[request_id] = source_entry
    if not any(x['request_id'] == request_id for x in state['inputs']):
        state['inputs'].append({'request_id': request_id, 'path': W.stored_path(p, raw_path), 'sha256': source_entry['sha256']})
    # A metadata-only editor save does not start a new inventory review.
    flags = state['document_flags']
    only_choice = (draft.get('experiment') and 'completed' in draft and draft['action'] == 'confirm'
                   and not any(draft.get(k) for k in ('inventory_items', 'inventory_review', 'operations',
                               'desktop_files', 'results', 'calculations', 'calculation_links'))
                   and text == W.metadata.render(
                       (p.experiment_dir(eid) / C.RECORD_NAME).read_text(encoding='utf-8'),
                       'completed' if flags['last'] else 'in_progress', flags['at'],
                       important=state.get('important')))
    if not only_choice:
        state['record_round'] += 1
    if draft.get('inventory_items'):
        state['inventory'] = 'required'
        plan_path = I.plan_path(p, eid)
        state['inventory_previous_plan'] = C.sha256_file(plan_path) if plan_path.exists() else None
    elif (draft.get('inventory_review') or {}).get('mode') == 'none' and draft['inventory_review'].get('reason'):
        state.update(inventory='none', inventory_reason=draft['inventory_review']['reason'], inventory_review_round=state['record_round'])
    elif not only_choice and not ((draft.get('calculations') or draft.get('calculation_links')) and
              draft['action'] != 'final_results' and
              not any(draft.get(key) for key in ('operations', 'method_operations', 'method_text',
                                                'actual_values', 'results', 'inventory_review'))):
        state['inventory'] = 'review_pending'
    state['record'] = {'path': f'实验/{eid}/{C.RECORD_NAME}', 'sha256': C.sha256_text(text),
                       'results_hash': C.sha256_text(W.result_section(text)), 'stale': False}
    state.update(updated=C.ts_now(), archived=False, archived_at=None)
    state['confirmations'].append({'action_id': action_id, 'preview_hash': preview_hash, 'confirmed_by': confirmed_by,
                                   'inventory_hash': inventory_hash})
    state['actions'][action_id] = {'status': 'record_saved', 'round': state['record_round']}
    receipt = {'action_id': action_id, 'experiment': eid, 'draft_hash': digest(draft), 'draft': draft,
               'inventory_authorized': inventory_hash is not None, 'confirmed_by': confirmed_by,
               'inventory_snapshots': (prepared['inventory'] or {}).get('snapshots'),
               'status': 'record_saved' if draft.get('inventory_items') else 'done'}
    target = p.experiment_dir(eid) / C.RECORD_NAME
    writes = H.prepare(p, eid, state, target.read_text(encoding='utf-8') if target.exists() else None,
                       text, action_id, draft.get('reason') or (draft.get('skill_upgrade') or {}).get('reason') or draft['raw_input'])
    writes.update(skill_writes)
    if draft.get('agenda_id'):
        import desk_calendar
        agenda = desk_calendar.check_plan(p,draft)
        import desk_steps
        writes.update(desk_steps.bind_plan(p,agenda,draft['agenda_id'],eid))
    writes.update(Delivery.first_save_writes(p, eid, prepared['_preparation_deliveries']))
    W.finish_choice(state)
    writes.update({raw_path: draft['raw_input'], target: text, W.state_path(p, eid): C.json_text(state),
                   registry_path: C.json_text(registry), path: C.json_text(receipt)})
    manifest = p.experiment_dir(eid) / '归档清单.json'
    if manifest.exists(): writes[p.experiment_dir(eid) / C.STATE_DIR / 'archive-history' / (C.sha256_file(manifest) + '.json')] = manifest.read_text(encoding='utf-8')
    if draft['action'] == 'correct':
        import lineage
        changed_samples = sorted({op['sample'] for op in draft.get('operations', [])})
        writes[p.state / 'review-notices' / (C.sha256_text(action_id) + '.json')] = C.json_text({
            'id': action_id, 'samples': changed_samples, 'affected': lineage.affected_work(p, changed_samples), 'reason': draft['reason']})
    if 'edited_record' in draft and (C.sha256_file(target) if target.exists() else None) != draft.get('base_hash'):
        raise C.SkillError('提交期间文档已变化，请重新合并')
    if planning_writes:
        # The authorised steps and recovery receipt must survive the first record commit.
        writes.update(planning_writes(eid, state, writes))
    W.action_transaction(p, writes, deletes=[manifest] if manifest.exists() else [])
    return continue_action(p, receipt)


def continue_action(p, receipt):
    eid, draft = receipt['experiment'], receipt['draft']
    if draft.get('inventory_items') and receipt['status'] == 'record_saved':
        try:
            plan = I.build_plan(p, eid, draft['inventory_items'], receipt.get('inventory_snapshots'))
        except C.SkillError as exc:
            receipt.update(status='inventory_needs_review', reason=str(exc), inventory_authorized=False)
            C.atomic_write_text(receipt_path(p, receipt['action_id']), C.json_text(receipt))
            state = W.maybe_archive(p, eid)
            return {'experiment': eid, 'status': receipt['status'], 'reason': receipt['reason'],
                    'record_round': state['record_round'], 'inventory': state['inventory'], 'archived': state['archived']}
        if receipt['inventory_authorized']:
            I.commit(p, eid, plan['hash'], receipt['confirmed_by'])
            receipt['status'] = 'done'
        else: receipt['status'] = 'awaiting_inventory'
        receipt['plan_hash'] = plan['hash']
        C.atomic_write_text(receipt_path(p, receipt['action_id']), C.json_text(receipt))
    elif receipt['status'] in ('awaiting_inventory', 'inventory_needs_review'):
        path = I.plan_path(p, eid)
        plan = C._yamlish.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        completed_events = {h.get('key'): h for _, f, _ in C.iter_samples(p) for h in f.get('history', [])}
        all_done = all(completed_events.get(I.idempotency_key(eid, raw, p), {}).get('fingerprint') == I.event_fingerprint(raw)
                       for raw in draft['inventory_items'])
        if plan.get('status') == 'committed' and all_done:
            receipt['status'] = 'done'
            C.atomic_write_text(receipt_path(p, receipt['action_id']), C.json_text(receipt))
    state = W.maybe_archive(p, eid)
    return {'experiment': eid, 'action_id': receipt['action_id'], 'status': receipt['status'],
            'record_round': state['record_round'], 'inventory': state['inventory'],
            'plan_hash': receipt.get('plan_hash'), 'archived': state['archived'], 'execution': state['execution'],
            'archive_request': state.get('archive_request'), 'followups': list(state['followups'].values())}


def resume(p, eid):
    state = W.peek_state(p, eid)
    ended = state['execution']['status'] == 'ended'
    template = T.frozen(p, state['template_snapshot']) if state['template_snapshot'] else None
    sample_data = {sid: C.load_sample(p, sid)[1] for sid in state['stage_progress']}
    skill = E.activate(p, state.get('experiment_type'), template, started=True, state=state)
    return {'state': state, 'template': template, 'followups': list(state['followups'].values()),
            'skill': {k: v for k, v in skill.items() if k != 'package'},
            'calculations': list(state.get('calculations', {}).values()),
            'prompts': prompts(state, template, sample_data) if template and template['format'] == 'staged' else [],
            'guidance': ('实验已完成。保留未执行步骤和待办，按明确请求补录或整理结果。' if ended else
                         '依据已保存步骤和样品继续条件提示下一步；日历排期不是实际执行证据')}


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--project', required=True)
    sub = parser.add_subparsers(dest='command', required=True)
    for cmd in ('preview', 'save'):
        arg = sub.add_parser(cmd); arg.add_argument('--file', required=True)
        if cmd == 'save':
            arg.add_argument('--preview-hash', required=True); arg.add_argument('--confirmed-by', required=True)
            arg.add_argument('--inventory-hash')
    arg = sub.add_parser('resume'); arg.add_argument('--experiment', required=True)
    args = parser.parse_args()
    try:
        p = C.Project(args.project)
        if args.command == 'resume': result = resume(p, args.experiment)
        else:
            data = json.loads(sys.stdin.buffer.read().decode('utf-8-sig') if args.file == '-' else Path(args.file).read_text(encoding='utf-8'))
            if args.command == 'preview': result = preview(p, data)
            else:
                with C.FileLock(p.state / 'workflow.lock'):
                    result = save(p, data, args.preview_hash, args.confirmed_by, args.inventory_hash)
        C.ok(result={k: v for k, v in result.items() if not k.startswith('_')})
    except (C.SkillError, ValueError, OSError, KeyError, TypeError) as exc: C.die(str(exc), code='stage_error')


if __name__ == '__main__': main()
