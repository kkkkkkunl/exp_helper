"""Read-only discovery and explicit version transitions."""
import json
import os
import sys
import sqlite3
import re
import uuid
from pathlib import Path
from datetime import date, timedelta
from urllib.parse import quote

import _common as C
import _record_metadata as M
import workflow as W


def read(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else default


def save(path, value):
    C.atomic_write_text(path, C.json_text(value))


def home():
    if sys.platform == 'darwin':
        return Path.home()/'Library/Application Support/Labfolio'
    return Path(os.getenv('LOCALAPPDATA', Path.home())) / 'ExperimentDesk'


def open_item(target):
    if sys.platform == 'darwin':
        import desk_macos
        return desk_macos.open_item(target)
    os.startfile(str(target))


def identity(p):
    return p.source_id()


def bind(p):
    return p.source_id(persist=True)


def create(root):
    root = Path(root).resolve()
    if root.exists() and not root.is_dir():
        raise C.SkillError('该路径不是目录，请重新选择')
    if root.exists() and not os.access(root,os.W_OK):
        raise C.SkillError('目录不可写，请更换位置')
    if root.exists() and any(root.iterdir()):
        raise C.SkillError('请选择空目录，已有项目请使用打开')
    config = Path(__file__).parents[1] / 'assets/experiment-project.template.yaml'
    data = C._yamlish.loads(config.read_text(encoding='utf-8'))
    data['project'] = root.name
    root.mkdir(parents=True, exist_ok=True)
    try:
        with (root / C.CONFIG_NAME).open('x', encoding='utf-8') as stream:
            stream.write(C._yamlish.dumps(data))
    except PermissionError as exc:
        raise C.SkillError('目录不可写，请更换位置') from exc
    p = C.Project(root)
    p.samples.mkdir(exist_ok=True)
    bind(p)
    return p


def guard(p):
    if any(not Path(__file__).with_name(f).is_file() for f in ('progress_planning.py','planning_calendar.py')):
        raise C.SkillError('本地规划能力缺失，当前只读。请恢复兼容版本后查证未提交项')
    if read(p.state/'planning.json',{}).get('version',1)!=1:
        raise C.SkillError('未识别的规划版本，请使用兼容版本核对待处理项')
    if p.cfg.get('version', 4) not in (2, 3, 4):
        raise C.SkillError('项目配置版本未知，只读')
    if C.Project(p.root).cfg != p.cfg:
        raise C.SkillError('配置已变更，请重新接入')
    for journal in (p.state / 'workflow-transaction.json', p.samples / '.transaction.json',
                    p.samples / '.desk-journal.json'):
        if journal.exists():
            raise C.SkillError(f'事务待恢复，暂停写入：{journal}')


def inspect(p):
    report = dict(project=p.name, root=str(p.root), id=identity(p), samples=str(p.samples),
                  knowledge_base=str(p.kb), upgrade={}, errors={}, blocked='')
    try:
        guard(p)
    except (C.SkillError, ValueError, OSError) as exc:
        report['blocked'] = str(exc)
    for path in p.experiments.glob('*/.experiment-workflow/workflow.json'):
        eid = path.parent.parent.name
        try:
            raw = read(path)
            W.peek_state(p, eid)
            if raw.get('version', 2) != W.STATE_VERSION:
                report['upgrade'][eid] = dict(path=str(path), version=raw.get('version', 2),
                                               hash=C.sha256_file(path))
        except (RuntimeError, ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
            report['errors'][eid] = str(exc)
    return report


def migrate(p, preview, backup, confirmed=False):
    if not confirmed or not preview['upgrade']:
        return
    with C.FileLock(p.state / 'workflow.lock'):
        guard(p)
        if inspect(p) != preview:
            raise C.SkillError('迁移范围已变，请重新预览')
        backup = Path(backup).resolve()
        if backup.is_relative_to(p.root):
            raise C.SkillError('请选择独立的备份位置')
        backup.mkdir(parents=True, exist_ok=False)
        writes, manifest = {}, {}
        for eid, info in preview['upgrade'].items():
            path = W.state_path(p, eid)
            copy = backup / (eid + '.json')
            copy.write_bytes(path.read_bytes())
            if C.sha256_file(copy) != info['hash']:
                raise C.SkillError('备份校验失败')
            writes[path] = C.json_text(W.decode_state(read(copy)))
            manifest[eid] = [info['hash'], C.sha256_text(writes[path])]
        save(backup / 'manifest.json', {'project': identity(p), 'files': manifest})
        if inspect(p) != preview:
            raise C.SkillError('备份期间项目发生变化')
        W.action_transaction(p, writes)


def rollback(p, backup):
    with C.FileLock(p.state / 'workflow.lock'):
        guard(p)
        manifest = read(backup / 'manifest.json')
        if manifest['project'] != identity(p):
            raise C.SkillError('备份归属不符')
        writes = {}
        for eid, (before, after) in manifest['files'].items():
            path = W.state_path(p, eid)
            copy = backup / (eid + '.json')
            if C.sha256_file(path) != after or C.sha256_file(copy) != before:
                raise C.SkillError('升级后有新内容或副本异常，请先核对')
            writes[path] = copy.read_bytes().decode('utf-8')
        W.action_transaction(p, writes)


def offline(path):
    return bool(getattr(path.stat(),'st_file_attributes',0) & (0x1000|0x40000|0x400000))


def record_purpose(text):
    lines, fence, found = [], '', False
    for line in text.splitlines():
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})',line)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence):
                fence = ''
        elif not fence and re.match(r'^ {0,3}#{1,6}(?:\s|$)',line):
            if found:
                break
            found = bool(re.fullmatch(r' {0,3}#{1,6}\s+(?:实验)?目的[：:]?\s*#*\s*',line))
            continue
        if found:
            lines.append(line)
    return '\n'.join(lines).strip()


def experiment_choices(p, ids=None):
    """Display only the recorded purpose, never infer it from a title."""
    if ids is None:
        ids=sorted((f.parent.name for f in p.experiments.glob('*/'+C.RECORD_NAME)), reverse=True)
    rows=[]
    for eid in dict.fromkeys(ids):
        try:
            path=p.experiment_dir(C.safe_id(eid))/C.RECORD_NAME
            if not path.is_file() or path.resolve()!=path or offline(path):
                continue
            purpose=record_purpose(path.read_text(encoding='utf8'))
        except (OSError,ValueError,C.SkillError):
            continue
        rows.append(dict(eid=eid,purpose=purpose or '实验目的未记录'))
    return rows


def require_eid(p,eid):
    if p.cfg.get('require_experiment_id') and not eid:
        raise C.SkillError('请先按实验编号和实验目的确认实验，再安排日程')


def records(p):
    report = inspect(p)
    for path in p.experiments.glob('*/' + C.RECORD_NAME):
        eid = path.parent.name
        issue = report['blocked'] or report['errors'].get(eid, '')
        if eid in report['upgrade']:
            issue = '旧版状态，需先预览迁移'
        props, text, state = {}, '', {}
        try:
            if offline(path):
                raise C.SkillError('网盘占位，待下载')
            text = path.read_text(encoding='utf-8')
            if not issue and W.state_path(p, eid).is_file():
                state = W.peek_state(p, eid)
            elif not issue:
                issue = '缺少工作流状态'
            blocks = M.blocks(M.split(text)[0])[1]
            for key in ('completed', 'important', 'tags', 'title', 'experiment_title', 'type', 'samples'):
                if key in blocks:
                    try:
                        props[key] = C._yamlish.loads(blocks[key])[key]
                    except (ValueError, RuntimeError, KeyError, TypeError):
                        continue
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
            issue = str(exc)
        flags = [props.get(k) if type(props.get(k)) is bool else None for k in ('completed', 'important')]
        warning = ' · '.join(filter(None, [issue, '请核对完成或重要属性' if None in flags else '',
                             '存在冲突副本' if len(list(path.parent.glob('实验记录*.md'))) > 1 else '']))
        purpose = record_purpose(text)
        yield dict(project=identity(p), root=str(p.root), name=p.name, eid=eid, path=str(path),
                   explicit_title=props.get('experiment_title') or props.get('title'),
                   title=props.get('experiment_title') or props.get('title') or eid, purpose=purpose,
                   actual=W.actual_date_from_record(text) or state.get('actual_date') or '',
                   updated=path.stat().st_mtime if path.exists() else 0, tags=str(props.get('tags', '')),
                   kind=props.get('type') or state.get('experiment_type') or '',
                   samples=str(props.get('samples', '')) + str(list(state.get('stage_progress', {}))),
                   completed=flags[0], important=flags[1], warning=warning, readonly=issue,
                   todo=list(state.get('followups', {}).values()),
                   body=text, attachments=[f.name for f in (path.parent / C.ATTACH_DIR).rglob('*') if f.is_file()])


def counts(rows):
    return [len(rows), sum(r['completed'] is False for r in rows),
            sum(r['important'] is True for r in rows), sum(r['completed'] is True for r in rows)]


def rebuild(db, projects):
    data = [r for p in projects for r in records(p)]
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    try:
        with conn:
            conn.execute('CREATE TABLE IF NOT EXISTS records(data TEXT, words TEXT)')
            conn.execute('DELETE FROM records')
            conn.executemany('INSERT INTO records VALUES(?,?)',
                             [(C.json_text(r), C.json_text(r).casefold()) for r in data])
    finally:
        conn.close()


def search(db, query='', today=None, **filters):
    today = today or C.now_cn().date()
    conn = sqlite3.connect(db)
    try:
        rows = [json.loads(x[0]) for x in conn.execute(
            'SELECT data FROM records WHERE instr(words,?)>0', (query.casefold(),))]
    finally:
        conn.close()
    for key, value in filters.items():
        if value in ('', None):
            continue
        if key in ('project', 'completed', 'important'):
            rows = [r for r in rows if r[key] == value]
        if key in ('tags', 'kind', 'samples'):
            rows = [r for r in rows if value.casefold() in r[key].casefold()]
        if key in ('start', 'days'):
            start = (today - timedelta(days=int(value)-1)).isoformat() if key == 'days' else value
            rows = [r for r in rows if r['actual'] >= start and (key != 'days' or r['actual'] <= today.isoformat())]
        if key == 'end':
            rows = [r for r in rows if r['actual'] and r['actual'] <= value]
    return sorted(rows, key=lambda r: (r['completed'] is not True, r['important'] is True if filters.get('sort') == '重要' else False,
                  r['updated'] if filters.get('sort') != '实际日期' else r['actual'], r['eid']), reverse=True)


def locate(path, mode):
    path = Path(path)
    if not path.is_file():
        raise C.SkillError('原路径不可用，请核对同步状态')
    if mode == 'Obsidian':
        return 'obsidian://open?path=' + quote(str(path.resolve()), safe='')
    return str(path.parent if mode == '目录' else path)


def dashboard(projects, rows):
    todo, schedule, alerts, seen = [], [], [], set()
    import desk_steps
    projects, rows = list(projects), list(rows)
    for row in rows:
        for item in row['todo']:
            if item.get('id') or item.get('completed'):
                continue
            label = f"{row['name']}  {row['eid']}  {item['title']}  " + '、'.join(item.get('samples', []))
            todo.append(label)
            slot = item.get('schedule') or {}
            if slot.get('date'):
                schedule.append(f"{slot['date']} {slot.get('time') or slot.get('period','')}  {label}")
    for p in projects:
        current = [dict(r,todo=[n for n in r['todo'] if n.get('id')]) for r in rows if r['project']==identity(p)]
        agenda = read(p.state/'agenda.json',{})
        view = desk_steps.public(p,current)
        def progress(item):
            related = [t for t in view['tasks'] if desk_steps.related(t,item)]
            if not related:
                return ''
            n = sum(bool(t.get('done')) for t in related)
            return f" {n}/{len(related)} ({100*n/len(related):.1f}%)"
        for task in view['tasks']:
            if desk_steps.finished(task):
                continue
            label = f"{p.name}  {task.get('eid') or ''}  {task['title']}  "+task.get('status_label','')
            todo.append(label+progress(task))
            if not task.get('event') and task.get('due') and task['id'] not in agenda:
                schedule.append(f"{task['due']}  {label}")
        for item in view['events']:
            title = item['title']+progress(dict(item,eid=item.get('experiment')))
            schedule.append(f"{item['date']} {item.get('time') or item.get('period','')}  {p.name}  {title}  {item.get('status_label','')}")
        if p.samples in seen:
            continue
        seen.add(p.samples)
        try:
            guard(p)
            import desk_stock
            for (kind,sid),sample in desk_stock.containers(p).items():
                flags = desk_stock.alerts(sample)
                if flags!=['在库']:
                    alerts.append(f"{p.name}  {kind}  {sid}  "+' · '.join(flags))
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            alerts.append(f'{p.name}  无法核对库存：{exc}')
    today = C.now_cn().date().isoformat()
    return {'待办':todo, '近期安排':sorted(s for s in schedule if s[:10] >= today or '占位已过期' in s), '库存预警':alerts}
