"""Verified attachment transfers. No removal until record and receipt both exist."""
from pathlib import Path
import os
import shutil
import tempfile
import uuid
from urllib.parse import quote

import _common as C
import desk_workspace as D

MODES = ('移动','复制','引用')


def stage(path,mode='移动'):
    path = Path(path)
    if mode not in MODES or not path.is_file() or path.is_symlink():
        raise C.SkillError('请提供普通文件与导入方式')
    return dict(id=uuid.uuid4().hex,source=str(path.resolve()),mode=mode,sha256=C.sha256_file(path))


def directory(p,eid):
    return p.experiment_dir(eid)/C.ATTACH_DIR


def index(p,eid):
    return p.experiment_dir(eid)/C.STATE_DIR/'desktop-files.json'


def check(p,files,eid=None):
    import skill_store
    reserved = [p.state,p.experiments,p.root/'skills',p.root/'templates',p.root/'history',
                p.samples,p.primers,p.antibodies,p.storage,skill_store.repository(p),Path(__file__).parents[1]]
    seen = set()
    for item in files:
        src = Path(item['source'])
        if (not src.is_absolute() or src.is_symlink() or not src.is_file()
                or C.sha256_file(src)!=item['sha256'] or item['mode'] not in MODES):
            raise C.SkillError(f'附件来源变化或不可用 {src}')
        if item['mode']=='移动' and (src.name==C.CONFIG_NAME or any(src.resolve().is_relative_to(d.resolve()) for d in reserved)):
            raise C.SkillError('项目管理的原件只能复制或引用')
        if item['mode']=='引用':
            continue
        if src.name.casefold() in seen or item['sha256'] in seen:
            raise C.SkillError('附件名称或内容重复，源文件保留')
        seen.update([src.name.casefold(),item['sha256']])
        if eid:
            folder = directory(p,eid)
            if not folder.resolve().is_relative_to(p.experiment_dir(eid).resolve()):
                raise C.SkillError('附件目录越界')
            for target in folder.glob('*'):
                if target.is_file() and (target.name==src.name or C.sha256_file(target)==item['sha256']):
                    raise C.SkillError(f'已存在同名或相同内容：{target}，保留源件')


def linked(text,files):
    for f in files:
        src = Path(f['source'])
        label = src.name.replace('[','(').replace(']',')')
        url = src.as_uri() if f['mode']=='引用' else quote(C.ATTACH_DIR+'/'+src.name)
        text += f'\n- [{label}](<{url}>)\n'
    return text


def file_path(p,eid,item):
    if item['mode']=='引用':
        return Path(item['source'])
    return directory(p,eid)/Path(item['source']).name


def verified(path,item):
    return path.is_file() and not path.is_symlink() and C.sha256_file(path)==item['sha256']


def finish(p,eid,files,action):
    db = index(p,eid)
    rows = D.read(db,{})
    target_record = p.experiment_dir(eid)/C.RECORD_NAME
    for f in files:
        key = C.safe_id(f['id'])
        src = Path(f['source'])
        target = file_path(p,eid,f)
        if key in rows and rows[key].get('action')!=action:
            raise C.SkillError('导入回执不匹配')
        if not target_record.exists() or linked('',[f]).strip() not in target_record.read_text(encoding='utf-8'):
            raise C.SkillError('记录未关联，保留源件')
        if key not in rows:
            check(p,[f],eid)
            rows[key]=dict(f,status='pending',action=action)
            D.save(db,rows)
        row = rows[key]
        if row['status']=='done':
            if not verified(target,f):
                raise C.SkillError('已登记附件缺失或内容变化')
            continue
        if f['mode']!='引用' and not target.exists():
            if not verified(src,f):
                raise C.SkillError('复制前源件变化')
            target.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as tmp:
                temp = Path(tmp.name)
            try:
                shutil.copyfile(src,temp)
                if not verified(temp,f):
                    raise C.SkillError('临时文件校验失败')
                os.link(temp,target)
            finally:
                temp.unlink(missing_ok=True)
        if not verified(target,f):
            raise C.SkillError('目标校验失败，源文件保留')
        if f['mode']=='移动':
            if not src.exists() and row['status']!='verified':
                raise C.SkillError('未确认移除前源件丢失')
            row['status']='verified'
            D.save(db,rows)
            if src.exists():
                if not verified(src,f) or not verified(target,f) or src.samefile(target):
                    raise C.SkillError('移除前复核失败，保留源文件')
                src.unlink()
        row['status']='done'
        D.save(db,rows)
    return rows


def annotate(p,eid,key,values):
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        db = index(p,eid)
        rows = D.read(db,{})
        item = rows[key]
        for field in ('title','description','sample'):
            if field in values:
                item[field]=values[field]
        if 'source' in values:
            if item['mode']!='引用' or not verified(Path(values['source']),item):
                raise C.SkillError('重连文件与原件不同，请另行复核')
            item['source']=values['source']
        D.save(db,rows)
