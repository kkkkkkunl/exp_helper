"""Journaled replacement of existing, explicitly selected skill deployments."""
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile

import _common as C
import desk_catalog as R
import desk_workspace as D
import skill_store as S


def unpack(package, stage, names, row):
    with ZipFile(package) as archive:
        total = 0
        for member in archive.infolist():
            name = member.filename
            path = Path(name)
            total += member.file_size
            if (total > 256_000_000 or not path.parts or path.parts[0] not in names or
                    path.as_posix()!=name or '..' in path.parts or ':' in name or
                    any(Path(part).is_reserved() or part.endswith((' ','.')) for part in path.parts)):
                raise ValueError('无效的技能包路径')
            dest = stage/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            with archive.open(member) as src, dest.open('xb') as out:
                shutil.copyfileobj(src,out)
    for name in names:
        meta = S.metadata(stage/name,stage)
        if meta['name']!=name or (names!=R.TRIO and meta['version']!=row['version']):
            raise ValueError('技能身份或版本不一致')
    if R.fingerprint(stage,names)!=row['fingerprint']:
        raise ValueError('技能内容与清单不符')


def lock(base, names):
    return C.FileLock(base/('.experiment-workflow-install.lock' if names==R.TRIO else '.index.lock'))


def marker(base, names):
    return base/('.update-'+names[0]+'.json')


def recovery_ticket(home,base,names):
    key=R.hashlib.sha256(str(marker(base,names)).encode()).hexdigest()
    return home/'update-recovery'/(key+'.json')


def restore(base, names, project, home):
    journal = marker(base,names)
    state = D.read(journal)
    ticket=recovery_ticket(home,base,names)
    if not state:
        ticket.unlink(missing_ok=True)
        return
    if D.read(ticket)!=state:
        raise ValueError('无法核验恢复记录，暂停调用')
    folder = state['folder']
    if not R.re.fullmatch(r'.release-[a-z0-9_]+',folder):
        raise ValueError('恢复目录异常')
    work = base/folder
    if work.resolve()!=work or not work.is_dir():
        raise ValueError('缺少恢复目录')
    if R.fingerprint(work/'backup', names)!=state['before']:
        raise ValueError('备份校验失败，暂停调用')
    for sub in ('backup','old','failed'):
        if (work/sub).resolve()!=work/sub:
            raise ValueError('恢复位置异常')
    for name in sorted(names,key=lambda n:n=='experiment-workflow'):
        old = work/'old'/name
        if old.exists():
            if (base/name).exists():
                (base/name).rename(work/'failed'/name)
            old.rename(base/name)
    if project is not None:
        index = S.read_index(project)
        if index['skills'].get(names[0])!=state['entry']:
            index['skills'][names[0]]=state['entry']
            D.save(base/'index.json',index)
    if R.fingerprint(base,names)!=state['before']:
        raise ValueError('恢复后校验失败，暂停调用')
    journal.unlink()
    ticket.unlink(missing_ok=True)


def replace(base,names,project,entry,digest,row,package,verify,home):
    if not base.is_dir() or base.resolve()!=base:
        raise ValueError('部署位置变化')
    with lock(base,names):
        restore(base,names,project,home)
        verify()
        work = Path(tempfile.mkdtemp(prefix='.release-',dir=base))
        journal = marker(base,names)
        try:
            for sub in ('old','failed','backup','new'):
                (work/sub).mkdir()
            unpack(package,work/'new',names,row)
            for name in names:
                shutil.copytree(base/name,work/'backup'/name)
            if R.fingerprint(work/'backup',names)!=digest:
                raise ValueError('部署备份校验失败')
            verify()
            state=dict(folder=work.name,before=digest,entry=entry)
            ticket=recovery_ticket(home,base,names)
            D.save(ticket,state)
            D.save(journal,state)
            try:
                for name in sorted(names,key=lambda n:n!='experiment-workflow'):
                    (base/name).rename(work/'old'/name)
                for name in sorted(names,key=lambda n:n=='experiment-workflow'):
                    (work/'new'/name).rename(base/name)
                if R.fingerprint(base,names)!=row['fingerprint']:
                    raise ValueError('部署结果校验失败')
                if project is not None:
                    index = S.read_index(project)
                    if index['skills'].get(names[0])!=entry:
                        raise ValueError('登记信息发生变化')
                    fresh = S.metadata(base/names[0],project.root)
                    index['skills'][names[0]]={**entry,**fresh}
                    D.save(base/'index.json',index)
                    if S.read_index(project)!=index:
                        raise ValueError('索引校验失败')
                journal.unlink()
                ticket.unlink(missing_ok=True)
            except Exception:
                restore(base,names,project,home)
                raise
        finally:
            if not journal.exists():
                shutil.rmtree(work,ignore_errors=True)
