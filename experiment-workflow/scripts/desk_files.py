"""Verified attachment transfers. No removal until record and receipt both exist."""
from pathlib import Path
import os
import shutil
import tempfile
import uuid
import re
import subprocess
import sys
import zipfile
import xml.etree.ElementTree as ET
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


def finish(p,eid,files,action,*,standalone=False):
    db = index(p,eid)
    rows = D.read(db,{})
    target_record = p.experiment_dir(eid)/C.RECORD_NAME
    for f in files:
        key = C.safe_id(f['id'])
        src = Path(f['source'])
        target = file_path(p,eid,f)
        if key in rows and (rows[key].get('action')!=action or
                            any(rows[key].get(k)!=v for k,v in f.items())):
            raise C.SkillError('导入回执不匹配')
        if not target_record.is_file() or (not standalone and linked('',[f]).strip() not in target_record.read_text(encoding='utf-8')):
            raise C.SkillError('记录未关联，保留源件')
        if key not in rows:
            check(p,[f],eid)
            rows[key]=dict(f,status='pending',action=action)
            D.save(db,rows)
        row = rows[key]
        if row['status']=='done':
            if not verified(target,f) or (standalone and row.get('association')!=[D.identity(p),eid]):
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
        if standalone:
            row['association']=[D.identity(p),eid]
            D.save(db,rows)
            if D.read(db,{}).get(key)!=row or not target_record.is_file():
                raise C.SkillError('附件关联未确认，保留源件')
        if f['mode']=='移动':
            if not src.exists() and row['status']!='verified':
                raise C.SkillError('未确认移除前源件丢失')
            row['status']='verified'
            D.save(db,rows)
            if src.exists():
                if (not verified(src,f) or not verified(target,f) or src.samefile(target)
                        or D.read(db,{}).get(key)!=row or not target_record.is_file()
                        or (not standalone and linked('',[f]).strip() not in target_record.read_text(encoding='utf-8'))
                        or (standalone and (C.sha256_file(target_record)!=f['record_hash']
                            or source_identity(src)!=f['identity']))):
                    raise C.SkillError('移除前复核失败，保留源文件')
                src.unlink()
        row['status']='done'
        D.save(db,rows)
    return rows


# Trusted instrument adapters receive bytes only. Never discover code in uploads.
READERS = {}
LIMIT = 10_000_000


def source_identity(path):
    st = path.stat()
    return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]


def office(raw,ext):
    import io
    pattern = {'.docx':r'word/document.xml','.pptx':r'ppt/slides/slide\d+\.xml',
               '.xlsx':r'xl/(sharedStrings|worksheets/sheet\d+)\.xml'}[ext]
    lines,strings = [],[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        parts = [i for i in z.infolist() if re.fullmatch(pattern,i.filename)]
        if sum(i.file_size for i in parts)>LIMIT*3:
            raise ValueError('解压内容过大')
        for info in sorted(parts,key=lambda i: (not i.filename.endswith('sharedStrings.xml'),
                                                int((re.findall(r'\d+',i.filename) or [0])[0]))):
            data = z.read(info)
            if b'<!' in data or b'\0' in data:
                raise ValueError('不支持的 XML')
            root = ET.fromstring(data)
            for node in root.iter():
                node.tag = node.tag.split('}')[-1]
            def words(n):
                return ''.join(t.text or '' for t in n.iter('t'))
            if info.filename.endswith('sharedStrings.xml'):
                strings = [words(n) for n in root.iter('si')]
            elif ext=='.xlsx':
                for row in root.iter('row'):
                    values=[]
                    for cell in row.findall('c'):
                        v=cell.findtext('v') or words(cell)
                        values.append(strings[int(v)] if cell.get('t')=='s' else v)
                    lines.append(' | '.join(values))
            else:
                for block in root.iter():
                    if block.tag=='tr':
                        lines.append('| '+' | '.join(words(c) for c in block.findall('tc'))+' |')
                        for para in block.iter('p'):
                            para.tag='included'
                    elif block.tag=='p':
                        lines.append(words(block))
            if sum(map(len,lines))>LIMIT:
                raise ValueError('文本过大')
    return '\n'.join(lines)


def inspect_file(path):
    ext=path.suffix.lower()
    try:
        if path.stat().st_size>LIMIT:
            raise ValueError('超过本机读取上限')
        raw=path.read_bytes()
        if ext in READERS:
            text=READERS[ext](raw)
        elif ext in ('.txt','.md','.csv'):
            text=raw.decode('utf-8-sig')
        elif ext in ('.docx','.xlsx','.pptx'):
            text=office(raw,ext)
        elif ext=='.pdf' and raw.startswith(b'%PDF-'):
            try:
                runtime=Path(__file__).resolve().parents[1]/'assets/workbench/pdf-runtime.zip'
                if C.sha256_file(runtime)!='214015fe5a99c3f29372a60f8061227437bf2bb46fd9fe17bdf47e32659c4dd7':
                    raise ValueError('PDF 组件校验失败')
                proc=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('desk_pdf_text.py')),
                                     str(runtime)],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                    timeout=25,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                text=proc.stdout.decode('utf8') if proc.returncode==0 else ''
                if text.strip():
                    return dict(status='已提取内容',content=text[:100000],truncated=len(text)>100000)
            except (OSError,subprocess.TimeoutExpired):
                pass
            return dict(status='仅能预览',content='',preview='application/pdf')
        elif ext in ('.jpg','.jpeg','.png','.tiff','.tif'):
            import imghdr
            kind='jpeg' if raw.startswith(b'\xff\xd8\xff') else imghdr.what(None,raw)
            if kind not in ('png','jpeg','tiff'):
                raise ValueError('图像格式错误')
            return dict(status='仅能预览',content='',preview='image/'+kind)
        else:
            raise ValueError('暂不支持此格式')
        if not text.strip():
            raise ValueError('未找到文本')
        return dict(status='已提取内容',content=text[:100000],truncated=len(text)>100000)
    except Exception as exc:
        reason=str(exc) if type(exc) is ValueError else '格式损坏、编码不符或解析器不可用'
        return dict(status='无法解析',content='',reason=reason)


def material(path,space,eid='',upload=False):
    item=stage(path)
    src=Path(item['source'])
    return dict(id=item['id'],path=str(src),hash=item['sha256'],identity=source_identity(src),
                source=list(dict.fromkeys([space,*space.split('/'),'file:'+item['sha256']])),
                target=eid,upload=upload,mode='移动')


def read_material(item):
    path=Path(item['path'])
    if not verified(path,dict(sha256=item['hash'])):
        raise C.SkillError('原件缺失或已变化，请重新选择')
    info=inspect_file(path)
    if C.sha256_file(path)!=item['hash']:
        raise C.SkillError('读取中原件发生变化')
    return info


def model_files(chat,model,policy):
    import desk_assistant as AI
    result=[]
    for f in chat['files']:
        if model and not model['local'] and not AI.allowed(f['source'],policy):
            result.append(f)
            continue
        info=read_material(f)
        if info['content']:
            result.append(dict(source=f['source'],content=info['content']))
    return dict(chat,files=result)


def record_path(p,eid):
    folder=p.experiment_dir(C.safe_id(eid))
    record=folder/C.RECORD_NAME
    if (not record.is_file() or folder.name!=record.resolve().parent.name or
            any(x.resolve()!=x.absolute() for x in (folder,record,index(p,eid),directory(p,eid)))):
        raise C.SkillError('实验或附件路径不可用')
    return record


def save_material(p,item,home,roots=()):
    eid=item['target']
    mode=item['mode']
    if not eid:
        raise C.SkillError('请先正式保存实验并明确选择目标')
    if mode not in MODES or (item.get('upload',True) and mode!='复制'):
        raise C.SkillError('无法核验来源路径，请选择复制，源件保留')
    key=item['id']
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        record=record_path(p,eid)
        import workflow as W
        if W.peek_state(p,eid).get('experiment')!=eid:
            raise C.SkillError('目标实验身份不一致')
        report=D.inspect(p)
        if report['blocked'] or eid in report['errors'] or eid in report['upgrade']:
            raise C.SkillError('目标实验仅可读取')
        src=Path(item['path'])
        protected=[home]+[Path(root) for root in roots if Path(root).resolve()!=p.root.resolve()]
        if mode=='移动' and any(src.resolve().is_relative_to(root.resolve()) for root in protected):
            raise C.SkillError('受管文件只能复制或引用')
        if not item.get('identity'):
            raise C.SkillError('原件身份不可核验，请重新选择')
        f=dict(id=key,source=str(src),mode=mode,sha256=item['hash'],
               identity=item['identity'],record_hash=C.sha256_file(record))
        rows=D.read(index(p,eid),{})
        if key not in rows:
            if source_identity(src)!=item['identity']:
                raise C.SkillError('源件身份变化')
            for row in rows.values():
                if row['sha256']==f['sha256'] or Path(row['source']).name.casefold()==src.name.casefold():
                    raise C.SkillError('已登记同名或相同内容，保留源件')
            if mode=='引用':
                for other in directory(p,eid).glob('*'):
                    if other.name.casefold()==src.name.casefold() or (other.is_file() and C.sha256_file(other)==f['sha256']):
                        raise C.SkillError('附件目录存在同名或相同内容，保留源件')
        finish(p,eid,[f],'assistant-'+key,standalone=True)
        item.update(saved=True,path=str(file_path(p,eid,f)))


def locate(path,digest,operation):
    if not verified(path,dict(sha256=digest)):
        raise C.SkillError('原件缺失或已变化，请重新定位')
    if sys.platform == 'darwin':
        import desk_macos
        if operation=='folder':
            return desk_macos.open_item(path,'-R')
        if operation=='choose':
            app=desk_macos.choose('app','选择打开原件的应用')
            if app:
                return desk_macos.open_item(path,'-a',app)
            raise C.SkillError('已取消选择')
        raise C.SkillError('未知文件操作')
    if os.name!='nt':
        raise C.SkillError('当前系统不支持 Windows 文件菜单')
    if operation=='folder':
        subprocess.Popen(['explorer.exe','/select,',str(path)])
    elif operation=='choose':
        import ctypes
        class OpenAs(ctypes.Structure):
            _fields_=[('file',ctypes.c_wchar_p),('cls',ctypes.c_wchar_p),('flags',ctypes.c_uint)]
        # OAIF_EXEC only. Do not allow registration or force a new default.
        result=ctypes.windll.shell32.SHOpenWithDialog(None,ctypes.byref(OpenAs(str(path),None,4)))
        if result:
            raise C.SkillError('已取消或系统选择器不可用')
    else:
        raise C.SkillError('未知文件操作')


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
