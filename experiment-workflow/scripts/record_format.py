"""Canonical record structure loaded from the formal record template."""
from __future__ import annotations
import re
from datetime import date
from pathlib import Path
import _common as C
import _record_metadata as metadata

TEMPLATE = Path(__file__).resolve().parents[1] / 'assets' / 'experiment-record.template.md'
TOKEN = re.compile(r'{{([^{}]+)}}')
HEADING = re.compile(r'^(#{1,6})\s+(.+?)\s*$', re.M)
STANDALONE_CALCULATIONS = re.compile(r'^##[ \t]+上样计算[ \t]*\n.*?(?=^#{1,2}[ \t]|\Z)', re.M | re.S)
DAY = re.compile(r'^#### (\d{4}-\d{2}-\d{2})[ \t]*$', re.M)
OPERATION = re.compile(
    r'^<!-- exp-operation:([^\n]+) -->\n(.*?)^  <!-- exp-calculations -->\n.*?^<!-- /exp-operation -->\n?',
    re.M | re.S)


def template_text():
    return TEMPLATE.read_text(encoding='utf-8-sig')


def render(eid, actual_date=None, project=None, purpose=None, reference=None, template=None,
           method=None, results=None, attachments=None):
    values = {'实验编号': eid, '实际实验日期': actual_date or '', '项目名': project or '',
              '目的': purpose or '', '参考方案': reference or '', '实验方法': method or '', '结果': results or '',
              '附件': attachments or '', '模板名': (template or {}).get('name') or '',
              '模板版本': (template or {}).get('version') or '',
              '模板文件': (template or {}).get('source') or ''}
    lines = []
    layout = (template or {}).get('record_layout', template_text())
    for line in layout.splitlines():
        names = TOKEN.findall(line)
        if any(name not in values for name in names):
            raise C.SkillError('正式记录模板存在未知字段：' + '、'.join(n for n in names if n not in values))
        if line.lstrip().startswith('- ') and any(not values[name] for name in names):
            continue
        lines.append(TOKEN.sub(lambda m: str(values[m.group(1)]), line))
    output = '\n'.join(lines).rstrip() + '\n'
    validate(output, eid)
    return output


def is_canonical(text):
    body = metadata.split(text)[1]
    return all(re.search(pattern, body, re.M) for pattern in (
        r'^\|\s*项\s*\|\s*内容\s*\|', r'^###\s+参考方案\s*$', r'^###\s+实验方法\s*$'))


def has_standalone_calculations(text):
    return bool(STANDALONE_CALCULATIONS.search(text or ''))


def operation_date(value):
    if value is None: return None
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value: return value
    except (ValueError, TypeError):
        pass
    raise C.SkillError('操作日期须为 YYYY-MM-DD')


def unresolved(text,previous=None):
    """Workbook filenames are note references, not unfilled business fields."""
    if re.search(r'\bTODO\b',text,re.I):
        return True
    if '{{' not in text:
        return False
    from collections import Counter
    old=Counter(line for line in (previous or '').splitlines() if '{{' in line)
    fence=None
    for line in text.splitlines():
        if fence and line.strip()==fence:
            fence=None
        match=re.fullmatch(r'\s*(```+|~~~+)sheet\s*',line,re.I)
        if match:
            fence=match[1]
        if '{{' not in line:
            continue
        if old[line]:
            old[line]-=1
            continue
        if fence and re.fullmatch(r'\s*filename:\s*.+?\.xlsx["\x27]?\s*',line,re.I) and '{{' not in line.replace('{{title}}',''):
            continue
        return True
    return False


def validate(text, eid, *, allow_standalone=False, previous=None):
    header, body = metadata.split(text)
    if not header:
        raise C.SkillError('新记录缺少模板元信息')
    props = metadata.blocks(header)[1]
    for key in ('completed', 'completed_at', 'important'):
        if key not in props: raise C.SkillError(f'新记录缺少元信息 {key}')
    if unresolved(text,previous):
        raise C.SkillError('正式记录不能包含模板占位符或 TODO')
    required = [(len(m.group(1)), m.group(2)) for m in HEADING.finditer(metadata.split(template_text())[1])
                if len(m.group(1)) > 1]
    headings = [(len(m.group(1)), m.group(2)) for m in HEADING.finditer(body)]
    if not headings or headings[0] != (1, eid) or sum(level == 1 for level, _ in headings) != 1:
        raise C.SkillError(f'新记录首标题须为 # {eid}')
    expected_top = [name for level, name in required if level == 2]
    top = [(index, name) for index, (level, name) in enumerate(headings) if level == 2]
    top_names = [name for _, name in top]
    legacy_top = expected_top[:2] + ['上样计算'] + expected_top[2:]
    if not allow_standalone and any(name == '上样计算' for _, name in headings):
        raise C.SkillError('上样计算须作为条目紧跟当天对应操作')
    if top_names not in (expected_top, legacy_top):
        raise C.SkillError('新记录顶层章节缺失、层级或顺序错误：应为 ' + ' → '.join(expected_top))
    current_method = False
    for index, (level, name) in enumerate(headings[1:], 1):
        if level <= 3:
            current_method = level == 3 and name == '实验方法'
        elif level == 4 and current_method and DAY.fullmatch('#### ' + name):
            operation_date(name)
        else:
            raise C.SkillError(f'新记录标题层级错误：{name}')
        if level == 3:
            parent = next((n for j, n in reversed(top) if j < index), None)
            if parent is None: raise C.SkillError(f'子章节缺少顶层章节：{name}')
    plan_start = next(i for i, name in top if name == '实验方案')
    plan_end = next((i for i, name in top if i > plan_start), len(headings))
    plan_children = [name for level, name in headings[plan_start+1:plan_end] if level == 3]
    expected_children = [name for level, name in required if level == 3]
    positions = [plan_children.index(name) if name in plan_children else -1 for name in expected_children]
    if any(i < 0 for i in positions) or positions != sorted(positions):
        raise C.SkillError('实验方案缺少必需子章节，或参考方案／实验方法层级与顺序错误')
    for name in expected_children:
        if plan_children.count(name) != 1: raise C.SkillError(f'实验方案子章节重复：{name}')
    expected_rows = [re.match(r'^\|\s*([^|]+?)\s*\|', line).group(1).strip()
                     for line in metadata.split(template_text())[1].splitlines()
                     if re.match(r'^\|\s*[^|]+?\s*\|', line) and not line.startswith('|---')]
    first_section = re.search(r'^##\s+', body, re.M)
    table_area = body[:first_section.start()] if first_section else body
    table_lines = [line.strip() for line in table_area.splitlines() if line.lstrip().startswith('|')]
    rows = [re.match(r'^\|\s*([^|]+?)\s*\|', line).group(1).strip()
            for line in table_lines if re.match(r'^\|\s*[^|]+?\s*\|', line) and not line.startswith('|---')]
    if (len(table_lines) < len(expected_rows) + 1 or
            not re.fullmatch(r'\|\s*:?-{3,}:?\s*\|\s*:?-{3,}:?\s*\|', table_lines[1]) or
            rows[:len(expected_rows)] != expected_rows):
        raise C.SkillError('新记录基本信息表缺失或行序错误')
    return True


def _method_range(text):
    """Find the method body without crossing a sibling heading."""
    heading = re.search(r'^### 实验方法[ \t]*\n', text, re.M)
    level = 3
    if not heading:
        heading = re.search(r'^## 实验方案[ \t]*\n', text, re.M)
        level = 2
    if not heading: raise C.SkillError('记录缺少实验方法位置')
    start = heading.end()
    following = next((m for m in HEADING.finditer(text, start) if len(m.group(1)) <= level), None)
    return start, following.start() if following else len(text)


def append_method(text, addition):
    if not addition: return text
    start, end = _method_range(text)
    body = text[start:end]
    first_day = DAY.search(body)
    offset = first_day.start() if first_day else len(body)
    before = body[:offset].strip('\n')
    updated = '\n' + '\n'.join(part for part in (before, addition) if part) + '\n\n'
    return text[:start] + updated + body[offset:] + text[end:]


def _operation_block(key, text):
    lines = text.strip().splitlines()
    first = lines[0] if lines[0].startswith('- ') else '- ' + lines[0]
    body = '\n'.join([first] + ['  ' + line for line in lines[1:]])
    return f'<!-- exp-operation:{key} -->\n{body}\n  <!-- exp-calculations -->\n<!-- /exp-operation -->\n'


def _operation_update(key, change, previous):
    text = change['text']
    if not change.get('correction'):
        if previous and change.get('same_text'):
            return previous.group(0)
        return _operation_block(key, text)
    lines = text.strip().splitlines()
    correction = ['- 更正记载：' + lines[0].removeprefix('- ')] + lines[1:]
    if previous is None:
        return _operation_block(key, '\n'.join(correction))
    prior = previous.group(2).rstrip('\n')
    if prior.endswith('\n'.join('  ' + line for line in correction)):
        return previous.group(0)
    addition = ''.join('  ' + line + '\n' for line in correction)
    return (f'<!-- exp-operation:{key} -->\n{prior}\n{addition}'
            '  <!-- exp-calculations -->\n<!-- /exp-operation -->\n')


def _insert_on_day(body, day, block):
    days = list(DAY.finditer(body))
    for i, heading in enumerate(days):
        if heading.group(1) == day:
            end = days[i + 1].start() if i + 1 < len(days) else len(body)
            return body[:end].rstrip() + '\n\n' + block + '\n' + body[end:]
        if day is None or heading.group(1) > day:
            end = heading.start()
            break
    else:
        end = len(body)
    title = f'#### {day}\n\n' if day else ''
    before = body[:end].rstrip()
    return (before + '\n\n' if before else '\n') + title + block + '\n' + body[end:]


def write_operations(text, changes, calculations):
    if not changes and not calculations and '<!-- exp-operation:' not in text: return text
    start, end = _method_range(text)
    body = text[start:end]
    for key, change in changes.items():
        previous = next((m for m in OPERATION.finditer(body) if m.group(1) == key), None)
        block = _operation_update(key, change, previous)
        if previous and not change['move']:
            body = body[:previous.start()] + block + body[previous.end():]
            continue
        if previous:
            body = body[:previous.start()] + body[previous.end():]
            day = change.get('previous_date')
            if day:
                empty_day = r'^#### ' + re.escape(day) + r'[ \t]*\n\s*(?=^#### |\Z)'
                body = re.sub(empty_day, '', body, count=1, flags=re.M)
        elif change.get('adopt'):
            old_line = re.compile(r'^' + re.escape(change['adopt']) + r'[ \t]*\n?', re.M)
            occurrences = list(old_line.finditer(body))
            if len(occurrences) == 1:
                start_line, end_line = occurrences[0].span()
                body = body[:start_line] + body[end_line:]
        body = _insert_on_day(body, change['date'], block)

    def attach(match):
        key, content = match.groups()
        items = calculations.get(key, '')
        return (f'<!-- exp-operation:{key} -->\n{content}  <!-- exp-calculations -->\n'
                f'{items}<!-- /exp-operation -->\n')

    return text[:start] + OPERATION.sub(attach, body) + text[end:]


def update_standalone_calculations(text, previous, current, changed):
    """Continue the old layout while preserving hand-edited entries."""
    import experiment_skills as skills
    match = STANDALONE_CALCULATIONS.search(text)
    section = match.group(0).rstrip()
    for key in changed:
        new = skills.render_legacy_entry(key, current[key]).rstrip()
        old = skills.render_legacy_entry(key, previous[key]).rstrip() if key in previous else None
        if old and old in section:
            section = section.replace(old, new, 1)
        elif not re.search(r'^### ' + re.escape(key) + r'[（\s]', section, re.M):
            section += '\n\n' + new
    return text[:match.start()] + section + '\n\n' + text[match.end():]


def needs_migration(text):
    return not is_canonical(text) or has_standalone_calculations(text)


def _migrate_calculations(text, section, selected, state):
    import experiment_skills as skills
    body_start, body_end = _method_range(text)
    body = text[body_start:body_end]
    original = section.split('\n', 1)[1].strip()
    headings = list(re.finditer(r'^### ([^\n]+)$', original, re.M))
    prefix = original[:headings[0].start()].strip() if headings else original
    standard_intro = '以下为计算用量；实际执行与实际用量另见实验方法。'
    unresolved = [{'id': None, 'text': prefix}] if prefix and prefix != standard_intro else []
    mapping, known, seen = {}, {}, set()
    for i, heading in enumerate(headings):
        key = heading.group(1).split('（', 1)[0].strip()
        raw = original[heading.start():headings[i + 1].start() if i + 1 < len(headings) else len(original)].strip()
        item = state.get('calculations', {}).get(key)
        operation_id = state.get('calculation_operations', {}).get(key)
        operation = state.get('record_operations', {}).get(operation_id, {})
        target = selected.get(key)
        if key in seen and target:
            raise C.SkillError('旧计算标识重复，须先核对原文')
        seen.add(key)
        if target is not None:
            if not isinstance(target, dict) or not isinstance(target.get('operation'), str):
                raise C.SkillError('迁移归属须提供实验方法中的一行操作原文')
            day = operation_date(target.get('actual_date'))
            line = target['operation']
            if not day or not line.strip() or '\n' in line or line.lstrip().startswith(('#', '<!--')):
                raise C.SkillError('迁移归属须提供已确认的操作日期和单行操作原文')
            # A preserved operation may receive more than one legacy calculation.
            op_key = 'migrated-' + C.sha256_text(day + '\n' + line)
            retained = next((m for m in OPERATION.finditer(body) if m.group(1) == op_key), None)
            if not retained:
                occurrences = list(re.finditer(r'^' + re.escape(line) + r'$\n?', body, re.M))
                if len(occurrences) != 1:
                    raise C.SkillError('实验方法中无法唯一定位所确认的操作原文')
                start, end = occurrences[0].span()
                if any(m.start() <= start < m.end() for m in OPERATION.finditer(body)):
                    raise C.SkillError('所选操作已具备结构化归属，请先核对旧章节和内部记录')
                body = _insert_on_day(body[:start] + body[end:], day, _operation_block(op_key, line))
            details = raw.splitlines()[1:]
            inline = f'  - **上样计算（{key}）**\n' + ''.join('    ' + part + '\n' for part in details)
            block = next(m for m in OPERATION.finditer(body) if m.group(1) == op_key)
            updated = block.group(0).replace('  <!-- exp-calculations -->', inline + '  <!-- exp-calculations -->', 1)
            body = body[:block.start()] + updated + body[block.end():]
            mapping[key] = {'actual_date': day, 'operation': line}
        elif (item and operation.get('executed') and operation.get('date') and
              raw == skills.render_legacy_entry(key, item) and
              any(m.group(1) == operation_id for m in OPERATION.finditer(body))):
            known[operation_id] = known.get(operation_id, '') + skills.render_inline(key, item)
            mapping[key] = {'actual_date': operation['date'], 'operation_id': operation_id}
        else:
            unresolved.append({'id': key, 'text': raw})
    if set(selected) - seen:
        raise C.SkillError('迁移归属引用了不存在的旧计算标识')
    text = text[:body_start] + body + text[body_end:]
    return write_operations(text, {}, known), mapping, unresolved


def migration_preview(p, eid, calculation_map=None, state=None):
    """Preview a lossless mapping of a known legacy section layout."""
    path = p.experiment_dir(eid) / C.RECORD_NAME
    if not path.is_file(): raise C.SkillError('旧记录不存在')
    old = path.read_text(encoding='utf-8')
    standalone = STANDALONE_CALCULATIONS.search(old)
    if not needs_migration(old): raise C.SkillError('记录已经采用正式模板结构')
    if not isinstance(calculation_map, (dict, type(None))):
        raise C.SkillError('计算迁移归属须为 JSON 对象')
    if calculation_map and not standalone:
        raise C.SkillError('旧记录没有独立计算章节可供迁移')
    if is_canonical(old):
        candidate = old[:standalone.start()] + old[standalone.end():]
    else:
        candidate = _migrate_legacy_structure(p, eid, old)
    assignments, unmatched = {}, []
    if standalone:
        candidate, assignments, unmatched = _migrate_calculations(
            candidate, standalone.group(0), calculation_map or {}, state or {})
    validate(candidate, eid)
    source_hash = C.sha256_text(old)
    preview_hash = C.sha256_text(source_hash + '\n' + candidate)
    return {'record': candidate, 'source_hash': source_hash, 'preview_hash': preview_hash,
            'mapping': {'目的': '目的', '实验方案': '参考方案／实验方法', '结果': '结果', '附件': '附件',
                        '上样计算': assignments if standalone else None},
            'unmatched_calculations': unmatched}


def _migrate_legacy_structure(p, eid, old):
    body = metadata.split(old)[1]
    headings = list(re.finditer(r'^##\s+(.+?)\s*$\n?', body, re.M))
    if not headings: raise C.SkillError('旧记录没有可映射的章节')
    names = [m.group(1).strip() for m in headings]
    if len(names) != len(set(names)): raise C.SkillError('旧记录章节重复，须先明确归属')
    preamble = body[:headings[0].start()]
    preamble = re.sub(r'^#\s+' + re.escape(eid) + r'\s*$', '', preamble, flags=re.M)
    preamble = re.sub(r'^实际(?:实验)?日期[：:]\s*\d{4}-\d{2}-\d{2}\s*$', '', preamble, flags=re.M)
    if preamble.strip(): raise C.SkillError('旧记录开头有未归属内容，须先明确迁移位置')
    content = {m.group(1).strip(): body[m.end():headings[i+1].start() if i+1 < len(headings) else len(body)].strip()
               for i, m in enumerate(headings)}
    required = ('目的', '实验方案', '结果', '附件')
    missing = [name for name in required if name not in content]
    extras = [name for name in content if name not in required and name != '上样计算']
    if missing or extras:
        raise C.SkillError('旧记录迁移须先核对章节归属；缺少：' + '、'.join(missing) + '；未映射：' + '、'.join(extras))
    plan = content['实验方案']
    child = list(re.finditer(r'^###\s+(.+?)\s*$\n?', plan, re.M))
    if child:
        prefix = plan[:child[0].start()].strip()
        if prefix: raise C.SkillError('旧实验方案有未归属的前置文字，须先明确迁移位置')
        parts = {m.group(1).strip(): plan[m.end():child[i+1].start() if i+1 < len(child) else len(plan)].strip()
                 for i, m in enumerate(child)}
        if set(parts) - {'参考方案', '实验方法'}:
            raise C.SkillError('旧实验方案有未归属的子章节，须先明确迁移位置')
        reference, method = parts.get('参考方案', ''), parts.get('实验方法', '')
    else:
        reference, method = '', plan
    candidate = render(eid, actual_date=_legacy_date(body), project=p.root.name,
                       purpose=content['目的'], reference=reference, method=method,
                       results=content['结果'], attachments=content['附件'])
    header = metadata.split(old)[0]
    if header:
        old_props = C._yamlish.loads(header)
        candidate = metadata.render(candidate, 'completed' if old_props.get('completed') else 'in_progress',
                                    old_props.get('completed_at'), previous=old, important=metadata.importance(old))
    return candidate


def _legacy_date(body):
    match = re.search(r'^实际(?:实验)?日期[：:]\s*(\d{4}-\d{2}-\d{2})\s*$', body, re.M)
    return match.group(1) if match else None
