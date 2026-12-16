"""Version-bound delivery. Office is optional and never needed to edit records."""
from pathlib import Path
import os
import sys
import re
import shutil
import subprocess
import tempfile
import uuid
from urllib.parse import unquote

import _common as C
import _record_metadata as M
import desk_files as F
import desk_workspace as D
import desk_exchange as X
import results

IMAGE = ('.png','.bmp','.jpg','.jpeg','.gif','.tiff')


def office(job):
    import desk_ooxml
    import desk_pdf
    if job['format']=='pdf':
        return desk_pdf.render(job)
    if job['format']=='docx':
        return desk_ooxml.word(job)
    if not job.get('template'):
        return desk_ooxml.ppt(job)
    if sys.platform=='darwin':
        raise C.SkillError('自定义 PowerPoint 模板依赖 Windows Office，请使用默认演示文稿导出')
    with tempfile.TemporaryDirectory() as temp:
        config = Path(temp)/'job.json'
        D.save(config,job)
        run = subprocess.run([shutil.which('pwsh.exe') or 'powershell.exe','-NoProfile','-NonInteractive','-File',
                              str(Path(__file__).with_name('desk_office.ps1')),str(config)],
                             capture_output=True,timeout=100,creationflags=subprocess.CREATE_NO_WINDOW)
        if run.returncode or not Path(job['output']).is_file():
            raise C.SkillError('Office 生成失败，请检查本机 Office 和内容长度。'+run.stderr.decode('utf-8','replace')[:400])


def versions(p,eid):
    for path in results.results_dir(p,eid).glob('*/index.yaml'):
        data = results.load_index(path)
        if data['experiment']!=eid:
            raise C.SkillError('结果归属不一致')
        for version in data['versions']:
            yield data['title'],path.parent,version


def deck(p,row,selected,output):
    original = Path(row['path']).read_text(encoding='utf-8')
    if original!=row['body']:
        raise C.SkillError('记录版本已变化')
    def section(name):
        found = re.search(r'^#{2,3} '+name+r'[ \t]*\n(.*?)(?=^#{1,3} |\Z)',original,re.S|re.M)
        return found[1].strip() if found else ''
    title,folder,version = selected
    if selected not in list(versions(p,row['eid'])):
        raise C.SkillError('未登记的结果版本')
    slides = []
    for entry in version['files']:
        src = (folder/entry['path']).resolve()
        if not src.is_relative_to((folder/('v'+str(version['version']))).resolve()) or C.sha256_file(src)!=entry['sha256']:
            raise C.SkillError('结果文件路径或版本校验失败')
        content = dict(title=title+' · v'+str(version['version']),caption=entry['name'])
        if src.suffix.lower() in IMAGE:
            content['image']=str(src)
        elif src.suffix.lower() in ('.md','.txt'):
            content['caption']=src.read_text(encoding='utf-8-sig')
        else:
            raise C.SkillError('无法直接呈现此结果文件 '+src.name)
        slides.append(content)
    if not slides:
        raise C.SkillError('所选版本无可用结果')
    template = p.cfg.get('ppt_template')
    office(dict(format='pptx',output=str(output),title=row['title'],identity=row['eid']+'   '+row['actual'],
                purpose='目的\n'+section('目的'),method='方法\n'+section('实验方法'),results=slides,
                template=str(p.root/template) if template else None))


def blocks(text):
    table = []
    for line in [*text.splitlines(),'']:
        if line.startswith('|') and line.rstrip().endswith('|'):
            cells = [s.strip() for s in line.strip()[1:-1].split('|')]
            if not all(re.fullmatch(':?-+:?',s) for s in cells):
                table.append(cells)
            continue
        if table:
            yield dict(kind='table',rows=table,cols=max(map(len,table)))
            table=[]
        if line.strip():
            heading = line.startswith('#')
            yield dict(kind='text',text=line.lstrip('# '),size=15 if heading else 10,bold=int(heading))


def delivery(records,folder,fmt,header='',footer='',signature=False,hide=True):
    root = Path(folder)/('交付-'+uuid.uuid4().hex[:10])
    root.mkdir(parents=True)
    manifest = dict(format=fmt,records=[],missing=[],failed=[])
    document = []
    sheets = []
    for p,row in records:
        eid = row['eid']
        path = p.experiment_dir(eid)/C.RECORD_NAME
        if path.read_text(encoding='utf-8')!=row['body']:
            raise C.SkillError('版本已变化 '+eid)
        identity = p.source_id()[:12]+'-'+eid
        manifest['records'].append(dict(project=p.name,id=identity,sha256=C.sha256_file(path)))
        target = root/identity
        target.mkdir()
        text = row['body']
        if hide:
            text = M.split(text)[1]
            text = re.sub(r'<!--.*?-->','',text,flags=re.S)
            text = re.sub(r'(!?\[[^\]]*\])\([^)]*\)',r'\1',text)
            text = re.sub(r'(?im)^.*(?:模板文件：|file:///|[a-z]:[\\/]).*$','',text)
            text = re.sub(r'\[\[([^\]]*[/\\])([^\]]+)\]\]',r'[[\2]]',text)
        if document:
            document.append(dict(kind='break'))
        document.append(dict(kind='text',text=p.name+'  '+eid+'  '+row['actual'],size=15,bold=1))
        sheets.append([p.name,eid,row['actual']])
        for block in blocks(text):
            document.append(block)
            if block['kind']=='table':
                for nr,cells in enumerate(block['rows']):
                    sheets.append([float(c) if nr and j and j<len(block['rows'][0])
                                   and not re.search(r'编号|条码|批号|ID',block['rows'][0][j],re.I)
                                   and re.fullmatch(r'-?(?:0|[1-9]\d*)(?:\.\d+)?',c) else c
                                   for j,c in enumerate(cells)])
            else:
                sheets.append([block['text']])
        attached = list(D.read(F.index(p,eid),{}).values())
        indexed = {F.file_path(p,eid,item).resolve() for item in attached}
        for ref in re.findall(r'!?\[[^\]]*\]\(<?([^)>]+)>?\)',row['body']):
            if ref.startswith(('http:','https:','#','file:')):
                continue
            src = (path.parent/unquote(ref)).resolve()
            if src in indexed:
                continue
            if not src.is_relative_to(path.parent) or not src.is_file():
                manifest['missing'].append(identity+'/'+src.name)
            elif src.suffix.lower() in IMAGE:
                attached.append(F.stage(src,'引用'))
                indexed.add(src)
        for item in attached:
            src = F.file_path(p,eid,item)
            if not F.verified(src,item):
                manifest['missing'].append(identity+'/'+src.name)
            elif src.suffix.lower() in IMAGE:
                image = target/(C.safe_id(item['id'])+src.suffix)
                shutil.copyfile(src,image)
                if not F.verified(image,item):
                    raise C.SkillError('导出期间原图变化')
                document.append(dict(kind='image',path=str(image)))
                sheets.append(['原图',identity+'/'+image.name])
                text += '\n!['+item.get('title',src.name)+']('+image.name+')\n'
        if signature:
            document.append(dict(kind='text',text='签字 ___________________      日期 ______________',size=11,bold=0))
        if fmt=='md':
            C.atomic_write_text(target/C.RECORD_NAME,text)
    output = root/('实验记录.'+fmt)
    try:
        if fmt=='xlsx':
            X.xlsx(output,sheets)
        elif fmt in ('docx','pdf'):
            office(dict(format=fmt,output=str(output),header=header,footer=footer,blocks=document))
    except Exception as exc:
        manifest['failed'].append(str(exc))
        raise
    finally:
        D.save(root/'manifest.json',manifest)
    return root,manifest
