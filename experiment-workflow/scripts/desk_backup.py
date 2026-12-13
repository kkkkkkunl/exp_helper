"""Manifested snapshots and isolated restore. Never restore inventory by replay."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import uuid
from zipfile import ZipFile, ZIP_DEFLATED
import re
from urllib.parse import unquote

import _common as C
import desk_workspace as D
import desk_stock as K
import desk_files as F
import workflow as W
import record_history as H


def scope(projects,level='完整备份',selected=(),*,home=None):
    if level not in ('完整备份','实验资料','记录'):
        raise C.SkillError('未知范围')
    sources,missing,roots = {},[],{}
    def collect(folder,prefix):
        if not folder.exists():
            missing.append(prefix)
            return
        paths = [folder] if folder.is_file() else folder.rglob('*')
        for f in paths:
            if f.is_dir() or f.suffix in ('.lock','.tmp','.pyc'):
                continue
            if D.offline(f) or f.is_symlink() or not f.resolve().is_relative_to(folder.resolve()):
                missing.append(str(f))
                continue
            key = prefix if folder.is_file() else prefix+'/'+f.relative_to(folder).as_posix()
            sources[key]=f
    if level=='完整备份' and home is not None:
        resources = Path(home)/'resources.json'
        if resources.exists():
            roots['shared/workspace'] = str(home)
            collect(resources,'shared/workspace/resources.json')
    for p in projects:
        D.guard(p)
        pid = p.source_id()
        base = 'projects/'+pid
        roots[base]=str(p.root)
        if level=='完整备份':
            if p.cfg.get('template_index'):
                import template_center as T
                try:
                    db=T.index(p)
                    for record in db['records']:
                        T.read_record(p,db,T.identity(record))
                    for method in db['methods']:
                        if method.get('default'):
                            T.lookup(db['records'],method['default'])
                except (OSError,ValueError,KeyError,TypeError,C.SkillError) as exc:
                    missing.append(base+' 模板关联校验失败 '+str(exc))
            for path in (p.root/C.CONFIG_NAME,p.state,p.experiments,p.root/'history',p.root/'templates'):
                if path.exists():
                    collect(path,base+'/'+path.name)
            for entry in p.cfg.get('method_templates',[]):
                for k in ('path','record_layout'):
                    if not entry.get(k):
                        continue
                    file = (p.root/entry[k]).resolve()
                    if file.is_relative_to(p.root):
                        collect(file,base+'/'+file.relative_to(p.root).as_posix())
                    else:
                        missing.append(str(file))
            for path in K.paths(p).values():
                key = 'shared/'+C.sha256_text(os.path.normcase(str(path)))
                if key not in roots:
                    roots[key]=str(path)
                    if path.exists():
                        collect(path,key)
                    elif path==p.samples:
                        missing.append(key)
        for row in D.records(p):
            eid = row['eid']
            if level!='完整备份' and (pid,eid) not in selected:
                continue
            folder = p.experiment_dir(eid)
            prefix = base+'/'+C.EXP_DIR+'/'+eid
            if level=='实验资料':
                for path in folder.iterdir():
                    if path.name not in (C.STATE_DIR,'原始输入','归档清单.json'):
                        collect(path,prefix+'/'+path.name)
            if level=='记录':
                collect(folder/C.RECORD_NAME,prefix+'/'+C.RECORD_NAME)
            for ref in re.findall(r'!?\[[^\]]*\]\(<?([^)>]+)>?\)',row['body']):
                if ref.startswith(('http:','https:','file:','#')):
                    continue
                file = (folder/unquote(ref.split('#')[0])).resolve()
                if not file.is_relative_to(folder) or not file.is_file() or D.offline(file):
                    missing.append(prefix+' '+ref)
                elif level=='记录' and file.suffix.lower() in ('.png','.jpg','.gif','.jpeg','.bmp'):
                    collect(file,prefix+'/'+file.relative_to(folder).as_posix())
            if level=='完整备份':
                try:
                    state = W.peek_state(p,eid)
                    H.files(p,eid,state,validate=True)
                    for entry in state.get('inputs',[])+[state.get('record') or {}]:
                        if not entry.get('path') or W.changed(p,entry):
                            missing.append(prefix+' '+str(entry.get('path')))
                    if state.get('archived'):
                        manifest = D.read(folder/'归档清单.json')
                        if not manifest or any(W.changed(p,x) for x in manifest['files']):
                            missing.append(prefix+' 归档清单')
                except (C.SkillError,OSError,ValueError) as exc:
                    missing.append(prefix+' '+str(exc))
            files = D.read(F.index(p,eid),{})
            if level=='完整备份' and any(k not in files for k in D.read(W.state_path(p,eid),{}).get('desktop_attachment_ids',[])):
                missing.append(prefix+' 缺附件登记')
            for item in files.values():
                path = F.file_path(p,eid,item)
                if level=='记录' and path.suffix.lower() not in ('.png','.jpeg','.jpg','.gif','.bmp'):
                    continue
                if item['status']!='done' or not F.verified(path,item):
                    missing.append(prefix+' '+path.name)
                elif item['mode']=='引用':
                    collect(path,prefix+'/外部引用/'+item['id']+'/'+path.name)
                elif level=='记录':
                    collect(path,prefix+'/'+C.ATTACH_DIR+'/'+path.name)
    if not sources:
        raise C.SkillError('所选范围没有可备份的内容')
    return sources,missing,roots


def verify(path):
    with ZipFile(path) as z:
        manifest = json.loads(z.read('manifest.json'))
        if set(z.namelist())!=set(manifest['files'])|{'manifest.json'} or len(z.namelist())!=len(manifest['files'])+1:
            raise C.SkillError('清单与文件不符')
        for name,expected in manifest['files'].items():
            file = Path(name)
            if file.is_absolute() or '..' in file.parts or ':' in name or '\\' in name or file.is_reserved():
                raise C.SkillError('非法快照路径')
            digest = hashlib.sha256()
            with z.open(name) as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):
                    digest.update(chunk)
            if digest.hexdigest()!=expected:
                raise C.SkillError('快照哈希异常 '+name)
    return manifest


def snapshot(projects,folder,level='完整备份',selected=(),*,home=None):
    folder = Path(folder).resolve()
    for p in projects:
        if any(folder.is_relative_to(x) for x in [p.root,*K.paths(p).values()]):
            raise C.SkillError('请选择独立于项目和库存的备份目录')
    sources,missing,roots = scope(projects,level,selected,home=home)
    folder.mkdir(parents=True,exist_ok=True)
    dest = folder/('ExpDesk-'+C.now_cn().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.zip')
    tmp = dest.with_suffix('.partial')
    manifest = dict(level=level,missing=missing,roots=roots if level=='完整备份' else {},
                    files={},created=C.ts_now(),projects=sorted(p.source_id() for p in projects))
    try:
        with ZipFile(tmp,'x',ZIP_DEFLATED) as z:
            for name,file in sources.items():
                manifest['files'][name]=C.sha256_file(file)
                z.write(file,name)
            if any(C.sha256_file(f)!=manifest['files'][k] for k,f in sources.items()):
                raise C.SkillError('快照期间内容变化')
            z.writestr('manifest.json',C.json_text(manifest))
        verify(tmp)
        tmp.rename(dest)
        return dest,manifest
    finally:
        tmp.unlink(missing_ok=True)


def prune(folder,projects,days):
    if days<1:
        raise C.SkillError('保留天数须为正整数')
    ids = sorted(p.source_id() for p in projects)
    retained = False
    for file in sorted(Path(folder).glob('ExpDesk-*.zip'),reverse=True):
        try:
            info = verify(file)
        except Exception:
            continue
        if info.get('projects')!=ids or info['level']!='完整备份' or info['missing']:
            continue
        if retained and file.stat().st_mtime<time.time()-days*86400:
            file.unlink()
        retained = True


def restore_preview(path,projects):
    m = verify(path)
    report = dict(missing=m['missing'],level=m['level'],new=[],changed=[],shared=[])
    for name,expected in m['files'].items():
        if name.startswith('shared/'):
            report['shared'].append(name)
            continue
        for p in projects:
            prefix = 'projects/'+p.source_id()+'/'
            if name.startswith(prefix):
                file = p.root/name[len(prefix):]
                if not file.is_file():
                    report['new'].append(name)
                elif C.sha256_file(file)!=expected:
                    report['changed'].append(name)
    return report


def restore_copy(path,target):
    manifest = verify(path)
    if manifest['missing']:
        raise C.SkillError('快照有缺件，不能作为完整恢复点')
    target = Path(target).resolve()
    target.mkdir(parents=True,exist_ok=False)
    with ZipFile(path) as z:
        for key,expected in manifest['files'].items():
            dest = (target/key).resolve()
            if not dest.is_relative_to(target):
                raise C.SkillError('恢复路径越界')
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(key) as source,dest.open('xb') as out:
                shutil.copyfileobj(source,out)
            if C.sha256_file(dest)!=expected:
                raise C.SkillError('恢复校验失败 '+key)
    D.save(target/'manifest.json',manifest)
    return target


def recycle(p,eid,restore=False):
    original = p.experiment_dir(eid)
    trash = p.state/'trash'/C.safe_id(eid)
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        src,dst = (trash,original) if restore else (original,trash)
        if not src.is_dir() or src.is_symlink() or dst.exists() or not dst.resolve().is_relative_to(p.root):
            raise C.SkillError('来源不可用或恢复目标已存在，保留两份内容')
        dst.parent.mkdir(parents=True,exist_ok=True)
        src.rename(dst)


def historical_text(p,eid,entry):
    state = W.peek_state(p,eid)
    if entry not in state['record_history']:
        raise C.SkillError('未登记的历史版本')
    H.files(p,eid,state,validate=True)
    text = (p.root/entry['path']).read_text(encoding='utf-8')
    for link in entry.get('attachments',[]):
        text = text.replace(link['reference'],link['original'])
    return text
