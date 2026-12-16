"""Offline side-by-side software update. No project, skill or template writes."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
import shutil
import sys
import uuid

import _common as C
import desk_workspace as D

VERSION='1.4.1'


def preview(bundle,projects):
    with ZipFile(bundle) as z:
        info=json.loads(z.read('release.json'))
        if info.get('product')!='ExperimentDesk':
            raise C.SkillError('非工作台发行包')
        files=z.read('program.sha256').decode().splitlines()
        listed={}
        for row in files:
            expected,name=row.split('  ',1)
            path=Path(name)
            if (path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name or path.is_reserved()
                    or not (name.startswith(('runtime/','app/scripts/','app/assets/')) or name in ('ExperimentDesk.exe','Uninstall.exe'))):
                raise C.SkillError('安装包含非程序路径')
            if name in listed or hashlib.sha256(z.read(name)).hexdigest()!=expected:
                raise C.SkillError('程序校验失败 '+name)
            listed[name]=expected
        if set(z.namelist())!=set(listed)|{'release.json','program.sha256'} or 'ExperimentDesk.exe' not in listed:
            raise C.SkillError('发行包清单不完整')
    planning=info.get('planning_version')==1 and all(
        'app/scripts/'+name+'.py' in listed for name in ('desk_planning','progress_planning','planning_calendar'))
    reports=[D.inspect(p) for p in projects]
    for p,report in zip(projects,reports):
        if not planning and (p.state/'planning.json').exists():
            report['blocked']='目标版本缺少兼容规划模块，请保留当前程序核对未完成动作'
    return dict(current=VERSION,candidate=info['version'],sha256=C.sha256_file(bundle),projects=reports,
                compatible=info['state_version']==D.W.STATE_VERSION and not any(r['blocked'] or r['errors'] for r in reports))


def install(bundle,projects,report,home):
    if sys.platform=='darwin':
        raise C.SkillError('Mac 不支持安装 Windows 程序包')
    if not report['compatible'] or preview(bundle,projects)!=report:
        raise C.SkillError('兼容性检查失败或预览已变化')
    target=home/'versions'/uuid.uuid4().hex
    if any(target.resolve().is_relative_to(p.root) for p in projects):
        raise C.SkillError('更新目录与项目重叠')
    target.mkdir(parents=True)
    with ZipFile(bundle) as z:
        for entry in z.namelist():
            dest=target/entry
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(entry) as src,dest.open('xb') as out:
                shutil.copyfileobj(src,out)
    for line in (target/'program.sha256').read_text(encoding='utf-8').splitlines():
        expected,name=line.split('  ',1)
        if C.sha256_file(target/name)!=expected:
            raise C.SkillError('更新校验失败，旧版保留')
    previous=Path(__file__).resolve().parents[2]/'ExperimentDesk.exe'
    D.save(home/'versions.json',dict(current=str(target/'ExperimentDesk.exe'),previous=str(previous)))
    return target


def update_ui(app):
    import os
    from tkinter import filedialog, messagebox
    from desk_editor import choose,review
    i=choose(app,'实验工作台 '+VERSION,['检查本地更新包','打开上一个程序目录'])
    if i==1:
        previous=Path(D.read(app.home/'versions.json',{}).get('previous',''))
        if not previous.is_file():
            raise C.SkillError('无已安装旧版，请使用原启动目录')
        os.startfile(str(previous.parent))
    elif i==0:
        bundle=filedialog.askopenfilename(filetypes=[('便携发行包','*.zip')])
        if bundle:
            report=preview(bundle,app.projects)
            if review(app,'请核对可信发行包哈希 · 安装到独立目录，保留原程序',C.json_text(report)):
                target=install(bundle,app.projects,report,app.home)
                os.startfile(str(target))
