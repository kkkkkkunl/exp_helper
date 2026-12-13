"""Native editor sessions. Persist only local recovery data before confirmation."""
import difflib
import re
import uuid
from pathlib import Path

import _common as C
import _record_metadata as M
import desk_workspace as D
import record_format as R
import stage_templates as T
import stage_workflow as S
import workflow as W
import desk_files as F


def merge(base, local, remote, decide=None):
    """Group overlapping line edits, including same-position insertions."""
    if base == remote or local == remote:
        return local
    if base == local:
        return remote
    original = base.splitlines(True)
    edits = []
    for side, version in enumerate((local, remote)):
        lines = version.splitlines(True)
        matcher = difflib.SequenceMatcher(None, original, lines, autojunk=False)
        for kind, i, j, a, b in matcher.get_opcodes():
            if kind != 'equal':
                edits.append((i,j,side,lines[a:b]))
    groups = []
    for edit in sorted(edits):
        i,j = edit[:2]
        if not groups or (i >= groups[-1][1] and i != groups[-1][0]):
            groups.append([i,j,[]])
        group = groups[-1]
        group[1] = max(group[1],j)
        group[2].append(edit)
    result = original[:]
    for i,j,changes in reversed(groups):
        variants = [original[i:j],original[i:j]]
        for a,b,side,lines in reversed(changes):
            variants[side][a-i:b-i] = lines
        left,right = variants
        if left == right or right == original[i:j]:
            value = left
        elif left == original[i:j]:
            value = right
        else:
            choice = decide(''.join(left),''.join(right)) if decide else None
            if choice is None:
                raise C.SkillError('同一位置有冲突，保留草稿和磁盘原件')
            value = left if choice else right
        result[i:j] = value
    return ''.join(result)


def sections(text):
    """Offsets isolate form edits from all other original Markdown."""
    matches = list(re.finditer(r'^#{1,4} +(.+)$',text,re.M))
    for i,m in enumerate(matches):
        end = matches[i+1].start() if i+1<len(matches) else len(text)
        start = m.end()+1
        if i and start<=end:
            yield m[1],start,end


def references(source):
    """Only expose explicit reference lines. Never copy actual operations."""
    block = re.search(r'^### 参考方案[ \t]*\n(.*?)(?=^#{1,3} |\Z)',source,re.M|re.S)
    if block:
        for line in block[1].splitlines():
            if line.strip() and not re.search(r'[\[\]<>]|https?:|模板|附件|消耗|实验编号|\d{8}-\d{6}',line):
                yield line


def fresh(p, template=None, version=None, reference=()):
    selected = T.select(p, template, version) if template else None
    text = R.render('pending-experiment', project=p.name, template=selected, reference='\n'.join(reference))
    entry = dict(template=template,template_version=selected['version']) if selected else {'blank':True}
    return dict(id=uuid.uuid4().hex,project=D.identity(p),root=str(p.root),experiment=None,
                base=text,text=text,entry=entry,base_hash=None)


def snapshot(path):
    raw = path.read_bytes()
    import hashlib
    return raw.decode('utf-8-sig').replace('\r\n','\n'),hashlib.sha256(raw).hexdigest()


def open_existing(p,eid):
    path = p.experiment_dir(eid)/C.RECORD_NAME
    text,digest = snapshot(path)
    return dict(id=uuid.uuid4().hex,project=D.identity(p),root=str(p.root),experiment=eid,
                base=text,text=text,entry={},base_hash=digest)


def reconcile(p,session,decide=None):
    if not session['experiment']:
        return False
    path = p.experiment_dir(session['experiment'])/C.RECORD_NAME
    disk,digest = snapshot(path)
    if session['base_hash']==digest:
        return False
    text = merge(session['base'],session['text'],disk,decide)
    if C.sha256_file(path)!=digest:
        raise C.SkillError('合并期间文件再次变化，请重新核对')
    session.update(base=disk,base_hash=digest,text=text)
    return True


def recovery(home,session):
    return home/'drafts'/(C.safe_id(session['id'])+'.json')


def draft(p,session,action='confirm'):
    if D.identity(p)!=session['project'] or str(p.root)!=session['root']:
        raise C.SkillError('草稿归属不一致')
    text = session['text']
    eid = session['experiment']
    files = session.get('files',[])
    if files:
        F.check(p,files,eid)
        text = F.linked(text,files)
    data = dict(session['entry'], action=action, action_id=session['id'], raw_input=text,
                edited_record=text, experiment=eid, base_hash=session['base_hash'],desktop_files=files,
                important=M.importance(text))
    actual = W.actual_date_from_record(text)
    if actual:
        data['actual_date'] = actual
    elif re.search(r'^\|\s*实际(?:实验)?日期\s*\|\s*[^|\s]',text,re.M):
        raise C.SkillError('请核对实际实验日期')
    def completed(value):
        props = M.blocks(M.split(value)[0])[1]
        return C._yamlish.loads(props.get('completed','completed: false'))['completed']
    value = completed(text)
    if type(value) is not bool:
        raise C.SkillError('完成属性应为 true 或 false')
    if value!=completed(session['base']):
        data['completed'] = value
    if eid and W.result_section(text)!=W.result_section(session['base']):
        tasks = list(W.peek_state(p,eid)['result_tasks'])
        if len(tasks)<=1:
            data['affects_results'] = tasks
    if action=='final_results':
        result = W.result_section(text)
        content = re.sub(r'<!--.*?-->|^#+ [^\n]*$', '', result, flags=re.S|re.M).strip()
        if not content or re.fullmatch(r'(?:待补充|待填写|待整理|暂无|未填写|[-—\s]+)', content):
            raise C.SkillError('请先填写最终结果')
        data.update(submission_kind='final',results=[{'id':'desktop-result','text':result}])
    return data


def preview(p,data):
    D.guard(p)
    if data.get('experiment'):
        path = W.state_path(p,data['experiment'])
        if D.read(path,{}).get('version')!=W.STATE_VERSION:
            raise C.SkillError('状态不兼容，请检查迁移预览')
    return S.preview(p,data)


def commit(p,data,token,inventory_hash=None):
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        if not S.receipt_path(p,data['action_id']).exists():
            if preview(p,data)['preview_hash']!=token:
                raise C.SkillError('预览已失效，请重新核对')
        files = data.get('desktop_files',[])
        if files and not S.receipt_path(p,data['action_id']).exists():
            F.check(p,files,data.get('experiment'))
        receipt = S.save(p,data,token,'桌面用户确认',inventory_hash)
        if files:
            F.finish(p,receipt['experiment'],files,data['action_id'])
            state = W.maybe_archive(p,receipt['experiment'])
            receipt['archived']=state['archived']
        return receipt
