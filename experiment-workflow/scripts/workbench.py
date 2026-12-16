"""Labfolio local entry points. Only an explicit launch exposes an authenticated loopback session."""
import argparse
import base64
from calendar import monthrange
from contextlib import ExitStack
from datetime import datetime
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, unquote
import uuid
import webbrowser

import _common as C
import desk_calendar as A
import desk_exchange as X
import desk_records as E
import desk_stock as K
import desk_resources as R
import desk_steps as S
import desk_workspace as D
import workflow as W
import desk_sync
import desk_connector as connector

ASSETS = Path(__file__).resolve().parents[1]/'assets'/'workbench'
MARKER = '<!DOCTYPE html><!-- labfolio:1 -->'
IMAGE = {'.jpg','.jpeg','.gif','.png','.webp','.bmp','.avif','.tif','.tiff'}


def html(data=None):
    page = (ASSETS/'index.html').read_text(encoding='utf8')
    js = '\n'.join((ASSETS/f).read_text(encoding='utf8') for f in
                   (['marked.js','editor.js','planning.js','dialog.js','connection.js',
                     'resources.js','templates.js','updates.js','app.js'] if data is None else ['connection.js','app.js']))
    # Keep the local page and the offline snapshot self-contained.
    css = (ASSETS/'style.css').read_text(encoding='utf8')
    cells = ASSETS/'cells.webp'
    if cells.is_file():
        css = css.replace('url(cells.webp)', 'url(data:image/webp;base64,' +
                          base64.b64encode(cells.read_bytes()).decode('ascii') + ')')
    else:
        css = css.replace('url(cells.webp)', 'none')
    return (page.replace('/*CSS*/',css)
            .replace('/*CODE*/',js.replace('</script',r'<\/script'))
            .replace('/*SNAPSHOT*/',json.dumps(data,ensure_ascii=False,default=str).replace('<',r'\u003c')))


def docs():
    if os.name=='nt':
        import ctypes
        buf=ctypes.create_unicode_buffer(1024)
        if not ctypes.windll.shell32.SHGetFolderPathW(None,5,None,0,buf):
            return Path(buf.value)
    return Path.home()/'Documents'


def short_link(page, desktop=None):
    if os.name!='nt':
        return
    if desktop is None:
        import ctypes
        buf=ctypes.create_unicode_buffer(1024)
        if ctypes.windll.shell32.SHGetFolderPathW(None,16,None,0,buf):
            raise C.SkillError('无法定位用户桌面')
        desktop=Path(buf.value)
    link=desktop/'Labfolio.url'
    if link.exists():
        lines=link.read_text(encoding='utf8',errors='replace').splitlines()
        if '; Labfolio' not in lines and 'URL='+page.as_uri() not in lines:
            raise C.SkillError('已有同名桌面快捷方式，请保留或移走后重试')
    C.atomic_write_text(link,'[InternetShortcut]\nURL='+page.as_uri()+'\n; Labfolio\n')


def signature(p):
    paths=[p.root/C.CONFIG_NAME,p.state/'agenda.json',p.state/'key-steps.json',p.state/'planning.json']
    paths.extend(p.experiments.glob('*/'+C.RECORD_NAME))
    paths.extend(p.experiments.glob('*/'+C.STATE_DIR+'/workflow.json'))
    for folder in (p.samples,p.primers,p.antibodies):
        paths.extend(folder.glob('*.md'))
    return K.digest(sorted((str(f),f.stat().st_mtime_ns,f.stat().st_size) for f in paths if f.exists()))


def task_bin_until(value):
    """One calendar month from completion, in the workflow's recording timezone."""
    if not isinstance(value,str) or len(value)<16:
        return None
    try:
        stamp=datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            stamp=stamp.replace(tzinfo=C.CN_TZ)
        stamp=stamp.astimezone(C.CN_TZ)
        year,month=stamp.year+(stamp.month==12),stamp.month%12+1
        day=min(stamp.day,monthrange(year,month)[1])
        return stamp.replace(year=year,month=month,day=day).isoformat()
    except (ValueError,OverflowError):
        return None


def compact(item):
    out={k:item[k] for k in ('name','id','root','alerts','stamp','asOf','resources') if k in item}
    for field,keys in [('rows','eid title actual important completed updated uri obsidian path recent'),
                       ('events','id title date period time end kind experiment plan status_label locked conflict'),
                       ('tasks','id title due eid plan group stage_key event done bin_until skipped cancelled status_label slots')]:
        out[field]=[{k:x.get(k) for k in keys.split()} for x in item.get(field,[])]
    if item.get('error'):
        out['error']='项目离线'
    for summary,row in zip(out['rows'],item.get('rows',[])):
        if 'explicit_title' in row:
            summary['title']=row['explicit_title'] or row['eid']
    return out


def describe(p,cfg):
    rows=sorted(D.records(p), key=lambda r:(r['completed'] is True,-r['updated'],r['eid']))
    data=S.public(p,rows)
    for task in data['tasks']:
        if task.get('done'):
            task['bin_until']=task_bin_until(task.get('completed_at'))
    for r in rows:
        file=Path(r['path'])
        r['actual']=W.actual_date_from_record(r['body']) or ''
        r.update(uri=file.as_uri(),obsidian=D.locate(file,'Obsidian'),
                 recent=cfg.get('recent',{}).get(D.identity(p)+'/'+r['eid'],cfg.get('recent',{}).get(str(file),0)))
        for k in ('body','todo','root','samples','attachments'):
            r.pop(k,None)
    alerts,stock,ledger=[],[],[]
    try:
        for (kind,sid),s in K.containers(p).items():
            flags=K.alerts(s)
            row=dict(kind=kind,id=sid,name=K.display_name(s,kind),qty=s.get('quantity'),
                     uid=K.digest([str(K.roots(p)[kind].resolve()).casefold(),kind,sid]),
                     manual=s.get('name',''),history=s.get('history',[]),active=K.available(s),
                     status=s.get('status'),unit=s.get('unit',''),location=s.get('location',''),flags=flags)
            ledger.append(row)
            if not row['active']:
                continue
            stock.append(row)
            if flags!=['在库']:
                alerts.append(dict(kind=kind,id=sid,label=row['name'],flags=flags,
                                   uri=(K.roots(p)[kind]/(sid+'.md')).as_uri()))
    except (OSError,ValueError,RuntimeError,KeyError) as exc:
        data['stockError']=str(exc)
    try:
        D.guard(p)
    except C.SkillError as exc:
        data['readonly']=str(exc)
    return dict(data,name=p.name,id=D.identity(p),root=str(p.root),rows=rows,stock=stock,ledger=ledger,
                asOf=C.now_cn().strftime('%Y-%m-%d %H:%M'),
                resources={k:sum(s['kind']==k for s in stock) for k in K.KINDS},
                templates=[t['name'] for t in p.cfg.get('method_templates',[]) if t.get('name')],alerts=alerts)


def target(p,session,value):
    """Resolve only explicit project material; never pass shell commands from a note."""
    from desk_files import index
    eid=session['experiment']
    folder=p.experiment_dir(C.safe_id(eid)) if eid else p.root
    value=value.strip().strip('<>')
    if value.startswith('file:'):
        parts=urlsplit(value)
        if parts.netloc:
            raise C.SkillError('不打开网络路径')
        value=unquote(parts.path).lstrip('/') if os.name=='nt' else unquote(parts.path)
    else:
        value=unquote(value.split('#')[0])
    if not value or value.startswith(('\\\\','//')) or re.match('^[a-zA-Z]{2,}:',value):
        raise C.SkillError('链接无效')
    files=D.read(index(p,eid),[]) if eid else []
    if isinstance(files,dict):
        files=list(files.values())
    allowed={Path(f['source']).resolve() for f in files if isinstance(f,dict) and f.get('source') and f.get('mode')=='引用'}
    roots={p.root.resolve(),p.kb.resolve()}
    matches=set()
    for base in (folder,p.root,p.kb):
        for name in ([value] if Path(value).suffix else [value,value+'.md']):
            item=(base/name).resolve()
            if item not in allowed and not any(item.is_relative_to(r) for r in roots):
                continue
            if item.is_file():
                matches.add(item)
    if len(matches)>1:
        raise C.SkillError('找到同名文件，请核对原件路径')
    if matches:
        return matches.pop()
    if '/' not in value and '\\' not in value and not any(ch in value for ch in '*?[]'):
        candidates=set()
        for root in roots:
            legacy=(root/'90_Attachments'/Path(C.RECORD_NAME).stem/value).resolve()
            if legacy.is_relative_to(root) and legacy.is_file():
                candidates.add(legacy)
        if len(candidates)==1:
            return candidates.pop()
        for base in (folder/C.ATTACH_DIR,p.root/'90_Attachments',p.kb/'90_Attachments'):
            for f in base.rglob(value):
                if f.is_file() and any(f.resolve().is_relative_to(r) for r in roots):
                    candidates.add(f.resolve())
        if len(candidates)==1:
            return candidates.pop()
        if candidates:
            raise C.SkillError('找到同名文件，请补全相对路径')
    raise C.SkillError('原件缺失或不在已登记项目内，请核对路径')


def shell_open(f,mode):
    if mode=='目录':
        D.open_item(f.parent)
    elif mode=='Obsidian':
        D.open_item(D.locate(f,mode))
    elif mode=='Excel' and f.suffix.lower()=='.xlsx':
        if sys.platform=='darwin':
            import desk_macos
            return desk_macos.open_item(f,'-a','Microsoft Excel')
        os.startfile('excel.exe',arguments=subprocess.list2cmdline([str(f)]))
    elif f.suffix.lower() in (IMAGE | set('.md .pdf .csv .doc .docx .xlsx .xls .ppt .pptx .txt .zip .7z .rar .tsv .raw .czi .nd2 .mp4 .mov .avi .mp3 .wav .xml .json .fcs .lif .scn .svs .mzml .rds .opju .pzfx .ab1'.split())):
        D.open_item(f)
    else:
        raise C.SkillError('未识别的文件类型，请在文件夹中核对后打开')


class Desk:
    def __init__(self,home=None,desktop=False):
        self.home=Path(home or D.home()).resolve()
        self.config=self.home/'workbench.json'
        self.desktop=desktop
        self.lock=threading.RLock()
        self.chat_lock=threading.RLock()
        from desk_updates import Updates
        self.updates=Updates(self)
        self.cache={}
        self.sessions={}
        self.proposals={}
        self.last=0
        self.seen=False
        self.access=time.monotonic()
        self.token=secrets.token_urlsafe(32)
        self.cfg=D.read(self.config,{})
        self.isolated=home is not None
        self.cfg.setdefault('roots',{})
        self.cfg.setdefault('dir',str(self.home/'Documents'))
        if not home and (os.name=='nt' or sys.platform=='darwin'):
            self.cfg['dir']=str(connector.destination(self))
        if not self.config.exists():
            for path in D.read(self.home/'layout.json',{}).get('projects',[]):
                try:
                    self.register(path)
                except (OSError,RuntimeError,ValueError):
                    pass

        self.updates.recover()

    @property
    def page(self):
        return Path(self.cfg['dir'])/'实验工作台.html'

    def has_page(self):
        try:
            return self.page.is_file()
        except OSError as error:
            # A denied Desktop must not turn a successful record write into an error.
            self.export_error=str(error)
            return False

    def reload(self):
        current=D.read(self.config)
        if current and current!=self.cfg:
            if not self.isolated and not current.get('customDir') and (os.name=='nt' or sys.platform=='darwin'):
                current['dir']=str(connector.destination(self))
            self.cfg=current
            self.cache.clear()

    def register(self,path,replace=None,create=False):
        self.reload()
        p=D.create(path) if create else C.Project(C.find_project_root(path))
        key=D.identity(p)
        roots=self.cfg['roots']
        if replace and replace!=key:
            raise C.SkillError('该目录与原项目身份不一致，请作为新项目登记')
        if key in roots and Path(roots[key])!=p.root and not replace:
            raise C.SkillError('项目身份重复，请在设置中重新定位')
        roots[key]=str(p.root)
        self.persist()
        return key

    def persist(self):
        D.save(self.config,self.cfg)

    def open_mode(self):
        mode=self.cfg.get('default','内置阅读')
        return '内置阅读' if mode=='系统默认' and not self.cfg.get('explicitDefault') else mode

    def project(self,key):
        p=C.Project(self.cfg['roots'][key])
        p.workbench_home=self.home
        if D.identity(p)!=key:
            raise C.SkillError('该位置的项目身份已变化，请重新登记')
        return p

    def snapshot(self,export=False,summary_only=False):
        self.reload()
        projects=[]
        changed=False
        for key,root in self.cfg['roots'].items():
            cache=self.home/'summary'/(C.safe_id(key)+'.json')
            try:
                p=self.project(key)
                stamp=signature(p)
                if summary_only and cache.is_file():
                    prev=D.read(cache,{})
                    if (prev.get('stamp')==stamp and prev.get('asOf') and prev['asOf'][:10]==str(C.now_cn().date())
                            and all('bin_until' in t for t in prev.get('tasks',[]) if t.get('done'))):
                        projects.append(prev)
                        continue
                old=self.cache.get(key,{})
                if old.get('error') or old.get('stamp')!=stamp or old.get('asOf','')[:10]!=str(C.now_cn().date()):
                    block=describe(p,self.cfg)
                    block['stamp']=stamp
                    self.cache[key]=block
                    changed=True
                    D.save(cache,compact(block))
            except (RuntimeError,ValueError,KeyError,TypeError,OSError) as exc:
                prev=D.read(cache,dict(id=key,root=root,name=Path(root).name,rows=[],events=[],tasks=[],alerts=[]))
                if not self.cache.get(key,{}).get('error'):
                    changed=True
                self.cache[key]=dict(prev,error=str(exc),stock=[],templates=[])
            projects.append(self.cache[key])
        if changed and not summary_only:
            for block in projects:
                if block.get('error'):
                    continue
                try:
                    import planning_calendar
                    _,busy,missing=planning_calendar.calendars(self.project(block['id']))
                    block['coverageIncomplete']=bool(missing)
                    for event in block['events']:
                        event['conflict']=busy.overlaps(event,event['id'])
                except (ImportError,RuntimeError,ValueError,KeyError,OSError):
                    block['coverageIncomplete']=True
        if changed or export or not self.last:
            self.last=C.now_cn().strftime('%Y-%m-%d %H:%M')
        view=dict(projects=projects,at=self.last,default=self.open_mode(),macOS=sys.platform=='darwin',
                  calendarViews=self.cfg.get('calendarViews',{}),
                  layout=self.cfg.get('layout',{}),mode='desktop' if self.desktop else 'browser')
        if export or changed and self.has_page():
            if export and summary_only:
                self.export(view)
            else:
                try:
                    self.export(view)
                except (OSError,RuntimeError,ValueError) as exc:
                    self.export_error=str(exc)
                else:
                    self.export_error=''
        view['exportError']=getattr(self,'export_error','')
        drafts=[]
        for file in (self.home/'web-drafts').glob('*.json'):
            try:
                s=D.read(file)
                if s.get('project') in self.cfg['roots']:
                    drafts.append(dict(id=s['id'],project=s['project'],eid=s['experiment'],time=file.stat().st_mtime))
            except (ValueError,OSError,KeyError):
                pass
        if not summary_only:
            view['catalog']=R.snapshot(self.home,projects)
            active=[s for s in view['catalog']['stock'] if s['active']]
            counts={k:sum(s['kind']==k for s in active) for k in K.KINDS}
            view['projects']=[dict(p,resources=counts) if not p.get('error') else p for p in projects]
        return dict(view,dir=self.cfg['dir'],drafts=drafts,auto=self.cfg.get('auto',False),
                    preferred=self.cfg.get('preferred','自动'),page=str(self.page))

    def export(self,view):
        path=self.page
        if path.exists():
            if not connector.owned(self,path):
                raise C.SkillError('目标文件不是 Labfolio 生成的摘要，请更换目录')
            if self.cfg.get('verifiedPage')!=str(path) or self.cfg.get('pageVersion')!=2:
                import shutil
                folder=self.home/'backups'
                folder.mkdir(parents=True,exist_ok=True)
                shutil.copy2(path,folder/('实验工作台-'+uuid.uuid4().hex+'.html'))
        data=dict(view,projects=[compact(p) for p in view['projects']],mode='offline')
        info=D.read(self.home/'connector.json',{})
        if info and not info.get('disabled'):
            data['bridge']={k:info[k] for k in ('port','public')}
        C.atomic_write_text(path,html(data))
        if self.cfg.get('verifiedPage')!=str(path) or self.cfg.get('pageVersion')!=2:
            self.cfg.update(verifiedPage=str(path),pageVersion=2)
            self.persist()
        if os.name=='nt':
            if not self.isolated and path.parent!=connector.desktop() and self.cfg.get('shortcut')!=str(path):
                short_link(path)
                self.cfg['shortcut']=str(path)
                self.persist()

    def draft_path(self,id):
        return self.home/'web-drafts'/(C.safe_id(id)+'.json')

    def visited(self,p,eid):
        key=D.identity(p)
        recent=self.cfg.setdefault('recent',{})
        recent[key+'/'+eid]=max(time.time(),max(recent.values(),default=0)+0.000001)
        self.persist()
        self.cache.pop(key,None)

    def document(self,p,a):
        op=a['op']
        if op=='resumeDraft':
            eid=C.safe_id(a['eid'])
            s=E.open_existing(p,eid)
            s['readonly']=next(r['readonly'] for r in D.records(p) if r['eid']==eid)
            if s['readonly']:
                raise C.SkillError(s['readonly'])
            s.update(id=C.safe_id(a['sid']),base=a['base'],base_hash=a['base_hash'],text=a['text'])
        elif op in ('restore','discard'):
            s=D.read(self.draft_path(a['sid']))
            if not s or s['root']!=str(p.root) or s['project']!=D.identity(p):
                raise C.SkillError('草稿已失效')
            if op=='discard':
                self.draft_path(s['id']).unlink(missing_ok=True)
                E.recovery(self.home,s).unlink(missing_ok=True)
                self.sessions.pop(s['id'],None)
                return True
        elif op=='new':
            if a.get('event'):
                s=A.start(p,A.items(p)[a['event']],self.home)
                saved=D.read(self.draft_path(s['id']))
                if saved:
                    return self.document(p,dict(op='restore',sid=s['id']))
                if s.get('experiment'):
                    return self.document(p,dict(op='read',eid=s['experiment']))
            else:
                if a.get('template'):
                    import template_center
                    s=template_center.fresh(p,a)
                else:
                    s=E.fresh(p)
            if a.get('title') and not re.search(r'^experiment_title:',s['text'],re.M):
                s['text']=s['text'].replace('---\n','---\nexperiment_title: '+json.dumps(a['title'],ensure_ascii=False)+'\n',1)
        elif op=='read':
            eid=C.safe_id(a['eid'])
            s=E.open_existing(p,eid)
            s['readonly']=next(r['readonly'] for r in D.records(p) if r['eid']==eid)
            if not a.get('background'):
                self.visited(p,eid)
        else:
            s=self.sessions[a['sid']]
            if s['project']!=D.identity(p) or s['root']!=str(p.root):
                raise C.SkillError('文档不属于当前项目')
            if op=='check':
                if s['experiment']:
                    path=p.experiment_dir(s['experiment'])/C.RECORD_NAME
                    if s.get('base_hash')!=C.sha256_file(path):
                        return dict(changed=True)
                return {}
            if s.get('readonly'):
                raise C.SkillError(s['readonly'])
            if op in ('readCompletion','readImportant'):
                eid=C.safe_id(s['experiment'])
                with C.FileLock(p.state/'workflow.lock'):
                    D.guard(p)
                    path=p.experiment_dir(eid)/C.RECORD_NAME
                    if C.sha256_file(path)!=s['base_hash'] or W.changed(p,W.peek_state(p,eid)['record']):
                        raise C.SkillError('原件已变化，请先核对保存')
                    base=W.metadata.blocks(W.metadata.split(s['base'])[0])[1]
                    local=W.metadata.blocks(W.metadata.split(a['text'])[0])[1]
                    if op=='readImportant':
                        if local.get('important')!=base.get('important'):
                            raise C.SkillError('重要属性有未保存修改，请先核对草稿')
                        desk_sync.important(p,eid,a['value'])
                    elif any(local.get(k)!=base.get(k) for k in ('completed','completed_at')):
                        raise C.SkillError('完成属性有未保存修改，请先核对草稿')
                    else:
                        W.set_completed(p,eid,a['value'])
                    disk,digest=E.snapshot(path)
                    merged=E.merge(s['base'],a['text'],disk)
                    s.update(base=disk,base_hash=digest,text=merged)
                    if merged!=disk or self.draft_path(s['id']).exists():
                        D.save(self.draft_path(s['id']),s)
                    self.cache.clear()
                    self.snapshot(self.has_page())
                    return dict(s,dirty=merged!=disk)
            s['text']=a['text']
            s['position']=a.get('position',s.get('position',0))
            D.save(self.draft_path(s['id']),s)
            if op=='draft':
                return True
            conflicts=[]
            choices=a.get('choices',[])
            def decide(left,right):
                index=len(conflicts)
                conflicts.append([left,right])
                return index>=len(choices) or choices[index]=='local'
            candidate=dict(s)
            E.reconcile(p,candidate,decide)
            stale=bool(a.get('hash') and a['hash']!=candidate['base_hash'])
            if conflicts and (stale or len(choices)!=len(conflicts) or
                              any(v not in ('local','disk') for v in choices)):
                return dict(conflicts=conflicts,hash=candidate['base_hash'],stale=stale)
            if stale:
                raise C.SkillError('原件再次变化，请关闭对话框后重新核对保存')
            s=candidate
            if op=='save':
                data=E.draft(p,s,{'pause':'pause','final_results':'final_results'}.get(a.get('action'),'confirm'))
                receipt=E.commit(p,data,E.preview(p,data)['preview_hash'])
                self.draft_path(s['id']).unlink(missing_ok=True)
                E.recovery(self.home,s).unlink(missing_ok=True)
                self.sessions.pop(s['id'],None)
                s=E.open_existing(p,receipt['experiment'])
                s['position']=candidate['position']
                self.cache.clear()
                self.snapshot(self.has_page())
        if op=='new' and not s.get('readonly'):
            D.save(self.draft_path(s['id']),s)
        self.sessions[s['id']]=s
        return dict(s,dirty=s['text']!=s['base'])


    def dispatch(self,a):
        if a.get('op')=='updates':
            return self.updates.dispatch(a)
        if a.get('op')=='chat' and a.get('action') in ('send','test'):
            with self.chat_lock:
                return self._dispatch(a)
        with ExitStack() as stack:
            # Separate from the workspace lock so browsing never blocks normal reads.
            if a.get('op') in ('chooseFolder','create','addProject'):
                try:
                    stack.enter_context(C.FileLock(self.home/'project-picker.lock',timeout=0))
                except C.SkillError as exc:
                    raise C.SkillError('正在选择目录、打开或新建项目，请先完成当前操作再重试。') from exc
                if a['op']=='chooseFolder':
                    return choose_folder(existing=True) if a.get('existing') is True else choose_folder()
            stack.enter_context(C.FileLock(self.home/'workbench.lock'))
            self.reload()
            return self._dispatch(a)

    def _dispatch(self,a):
        op=a['op']
        key=a.get('project')
        if op=='templates':
            import template_center
            result=template_center.dispatch(self.project(key),a)
            self.cache.pop(key,None)
            return result
        if op=='resource':
            R.change(self,a)
            self.cache.clear()
            result=self.snapshot(self.has_page())
            if a['action']=='move':
                result['calendarWarnings']=[x['title']+' · '+x['conflict']
                    for x in result['catalog']['events'] if x.get('conflict')]
            return result
        if op=='recordFiles':
            import desk_files as F
            p=self.project(key)
            eid=C.safe_id(a['eid'])
            F.record_path(p,eid)
            rows=D.read(F.index(p,eid),{})
            visible={k:v for k,v in rows.items() if v.get('status')=='done'}
            if a.get('operation'):
                row=visible[a['id']]
                F.locate(F.file_path(p,eid,row),row['sha256'],a['operation'])
            return [[k,Path(v['source']).name,v['mode']] for k,v in visible.items()]
        if op=='chat':
            import desk_dialog
            result=desk_dialog.dispatch(self,a)
            if result.get('updated') or result.get('receipt',{}).get('status') in ('done','review','pending'):
                self.cache.clear()
                self.snapshot(self.has_page())
            return result
        if op=='connector' and not self.isolated and a['mode'] in ('enable','disable','remove'):
            connector.configure(self,a['mode'])
            return self.snapshot(True)
        if op=='sync':
            return desk_sync.synchronize(self)
        if op=='list':
            return self.snapshot()
        calendar_warnings=[]
        if op=='prefs':
            if 'calendarView' in a:
                surface,mode=a['calendarView']
                if surface not in ('工作台','实验日历') or mode not in ('日','周','月'):
                    raise C.SkillError('日历视图无效')
                self.cfg.setdefault('calendarViews',{})[surface]=mode
            if 'default' in a:
                self.cfg['explicitDefault']=True
            for k in ('layout','auto','preferred','default'):
                if k in a:
                    self.cfg[k]=a[k]
            if a.get('dir') and Path(a['dir']).resolve()!=Path(self.cfg['dir']):
                self.cfg['customDir']=True
                self.cfg['dir']=str(Path(a['dir']).resolve())
            if self.page.exists() and not self.page.read_bytes().startswith(MARKER.encode()):
                self.reload()
                raise C.SkillError('已有同名文件，请更换摘要目录')
            self.persist()
        elif op in ('addProject','create','locate','scan'):
            if op=='create' and not a['path'].strip():
                raise C.SkillError('请输入项目目录')
            path=Path(a['path']).resolve()
            if op=='scan':
                if not path.is_dir():
                    raise C.SkillError('目录不可用')
                for f in path.rglob(C.CONFIG_NAME):
                    if not any(x in f.parts for x in ('history','.experiment-workflow','skills','.git')):
                        self.register(f)
            else:
                self.register(path,key if op=='locate' else None,op=='create')
            return desk_sync.synchronize(self)
        elif op=='remove':
            self.cfg['roots'].pop(key)
            (self.home/'summary'/(C.safe_id(key)+'.json')).unlink(missing_ok=True)
            self.persist()
        elif op=='offline':
            view=self.snapshot(True)
            if view['exportError']:
                raise C.SkillError(view['exportError'])
            D.open_item(self.page)
            return True
        elif op=='tools':
            allowed={'日历','实验','模板','样本','抗体','引物','储存','设置','工作台'}
            if a['tool'] not in allowed or not self.desktop:
                raise C.SkillError('仅桌面端提供此入口')
            subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('desktop.py')),
                              '--tools',a['tool'],*self.cfg['roots'].values()])
            return True
        elif op=='switch':
            if a['mode'] not in ('desktop','serve'):
                raise C.SkillError('未知模式')
            subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),a['mode'],
                              *(['--home',str(self.home)] if self.isolated else [])])
            return True
        else:
            p=self.project(key)
            if op in ('read','resumeDraft','restore','new','save','draft','discard','check','merge','readCompletion','readImportant'):
                return self.document(p,a)
            if op in ('open','visit'):
                eid=C.safe_id(a['eid'])
                f=p.experiment_dir(eid)/C.RECORD_NAME
                if not f.resolve().is_relative_to(p.experiments.resolve()) or f.resolve().parent.name!=eid:
                    raise C.SkillError('原件路径与实验身份不符')
                mode=a.get('mode') or self.open_mode()
                if mode=='目录' and op=='open':
                    if not f.parent.is_dir():
                        raise C.SkillError('原目录不可用')
                    shell_open(f,mode)
                    return True
                if not f.is_file() or D.offline(f):
                    raise C.SkillError('原件缺失或暂不可用，请核对路径')
                if op=='open':
                    if mode=='内置阅读':
                        return self.document(p,dict(op='read',eid=eid))
                    try:
                        shell_open(f,mode)
                    except OSError as exc:
                        raise C.SkillError(f'{mode}打开失败，请检查文件关联。{exc}') from None
                self.visited(p,eid)
                return True
            if op=='options':
                folder=a['folder']
                if not re.fullmatch(r'20_Projects/(00_Project_Index|[^./\\]+/01_Categories)',folder):
                    return []
                for base in (p.root,p.kb):
                    q=(base/folder).resolve()
                    if q.is_relative_to(base) and q.is_dir():
                        return sorted(f.stem for f in q.glob('*.md'))
                return []
            if op in ('file','image','sheet'):
                s=self.sessions[a['sid']]
                if s['project']!=key:
                    raise C.SkillError('项目标识不一致')
                ref=a['ref'].replace('{{title}}',Path(C.RECORD_NAME).stem)
                f=target(p,s,ref)
                suffix=f.suffix.lower()
                if op=='file':
                    shell_open(f,a.get('mode'))
                    return True
                if op=='sheet' and suffix=='.xlsx':
                    return X.read(f,preview=True)[:500]
                if op=='image' and suffix in IMAGE and f.stat().st_size<40_000_000:
                    if suffix in ('.tif','.tiff'):
                        if sys.platform=='darwin':
                            import desk_pdf
                            return 'data:image/png;base64,'+base64.b64encode(desk_pdf.thumbnail(f)).decode()
                        import tempfile
                        with tempfile.TemporaryDirectory(dir=self.home) as tmp:
                            out=Path(tmp)/'view.png'
                            script='Add-Type -AssemblyName System.Drawing; $i=[Drawing.Image]::FromFile($env:LF_INPUT); try {$i.Save($env:LF_OUTPUT,[Drawing.Imaging.ImageFormat]::Png)} finally {$i.Dispose()}'
                            subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
                                creationflags=0x08000000,env=dict(os.environ,LF_INPUT=str(f),LF_OUTPUT=str(out)),check=True)
                            return 'data:image/png;base64,'+base64.b64encode(out.read_bytes()).decode()
                    return 'data:'+mimetypes.guess_type(f.name)[0]+';base64,'+base64.b64encode(f.read_bytes()).decode()
                raise C.SkillError('无法预览此格式或文件过大，请打开原件')
            if op in ('important','completed'):
                eid=C.safe_id(a['eid'])
                with C.FileLock(p.state/'workflow.lock'):
                    D.guard(p)
                    state=W.peek_state(p,eid)
                    if W.changed(p,state['record']):
                        raise C.SkillError('原件已变化，请先打开核对保存')
                    if op=='important':
                        desk_sync.important(p,eid,a['value'])
                    else:
                        W.set_completed(p,eid,a['value'])
            elif op=='stock':
                plan=K.preview(p,uuid.uuid4().hex,[a['line']])
                K.commit(p,plan,plan['hash'])
            else:
                calendar_warnings=S.apply(p,a)
        self.cache.clear()
        result=self.snapshot(self.has_page() or op=='prefs')
        if calendar_warnings:
            result['calendarWarnings']=calendar_warnings
        return result


def choose_folder(existing=False):
    try:
        if sys.platform=='darwin':
            import desk_macos
            return desk_macos.choose('folder','选择已有项目文件夹' if existing else '选择新项目空目录')
        from tkinter import Tk, filedialog
        root=Tk()
        try:
            root.withdraw()
            root.attributes('-topmost',True)
            return filedialog.askdirectory(parent=root,title='选择已有项目文件夹' if existing else '选择新项目空目录',mustexist=True) or ''
        finally:
            root.destroy()
    except Exception as exc:
        raise C.SkillError('无法打开系统选择窗口，请手填路径') from exc


def serve(desk,show=True,broker=None):
    def current():
        if not broker:
            return desk
        with broker.lock:
            if not broker.workspace:
                broker.workspace=Desk(broker.file.parent if desk.isolated else None)
            return broker.workspace

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def answer(self,data,code=200,kind='application/json'):
            body=data.encode('utf8')
            self.send_response(code)
            self.send_header('Content-Type',kind+'; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            if broker and self.path.startswith('/verify/') and self.headers.get('Origin')=='null':
                self.send_header('Access-Control-Allow-Origin','null')
                self.send_header('Access-Control-Allow-Private-Network','true')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.answer('{}')

        def do_GET(self):
            if broker and self.headers.get('Host')==address and self.path.startswith('/verify/'):
                return self.answer(json.dumps(broker.challenge(self.path[8:])))
            if self.path!='/' or self.headers.get('Host')!=address:
                return self.answer('{}',404)
            self.answer(page,kind='text/html')

        def do_POST(self):
            if (broker and self.path=='/login' and self.headers.get('Host')==address
                    and self.headers.get('Origin')==origin and self.headers.get('Content-Type')=='application/json'):
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    if 0<n<1024:
                        return self.answer(json.dumps(broker.login(json.loads(self.rfile.read(n)),desk)))
                except (ValueError,KeyError,TypeError,C.SkillError,OSError,subprocess.SubprocessError):
                    pass
                return self.answer('{}',403)
            if (self.path!='/api' or self.headers.get('Host')!=address or
                self.headers.get('Origin')!=origin or
                not (broker.valid(self.headers.get('X-Labfolio','')) if broker else secrets.compare_digest(self.headers.get('X-Labfolio',''),desk.token))):
                return self.answer('{}',403)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<16_000_000:
                    raise ValueError('请求内容长度不符')
                a=json.loads(self.rfile.read(n))
                workspace=current()
                with (threading.RLock() if a.get('op') in ('chat','updates','chooseFolder') else workspace.lock):
                    workspace.seen=True
                    workspace.access=time.monotonic()
                    result=workspace.dispatch(a)
                    if a.get('op')=='chooseFolder' and broker and not broker.valid(self.headers.get('X-Labfolio','')):
                        return self.answer('{}',403)
                data=json.dumps(result,ensure_ascii=False,default=str,allow_nan=False)
            except Exception as exc:
                return self.answer(json.dumps(dict(error=str(exc) or '无法完成操作')),400)
            self.answer(data)

    page=html().replace('const BROKER=false','const BROKER=true') if broker else html()
    server=ThreadingHTTPServer(('127.0.0.1',broker.port if broker else 0),Handler)
    address='127.0.0.1:'+str(server.server_port)
    origin='http://'+address
    url=origin+'/#'+desk.token
    if not show:
        return server,url
    if broker:
        server.timeout=1
        try:
            while broker.active():
                server.handle_request()
        finally:
            server.server_close()
        return
    edge=Path(os.getenv('ProgramFiles(x86)',''))/'Microsoft/Edge/Application/msedge.exe'
    if sys.platform=='darwin' and not desk.desktop:
        D.open_item(url)
    elif desk.desktop and sys.platform=='darwin':
        try:
            import desk_mac_window
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                desk_mac_window.show(url)
            finally:
                server.shutdown()
        except Exception as error:
            print('无法打开独立窗口，改用默认浏览器：',type(error).__name__,file=sys.stderr)
            D.open_item(url)
        else:
            server.server_close()
            return
    elif desk.desktop and edge.exists():
        subprocess.Popen([str(edge),'--app='+url,'--window-size=1440,940'])
    else:
        webbrowser.open(url)
    server.timeout=2
    try:
        while time.monotonic()-desk.access < (900 if desk.seen else 180):
            server.handle_request()
    finally:
        server.server_close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('refresh','desktop','serve','open','enable','disable','remove','listen'))
    parser.add_argument('--project',action='append',default=[])
    parser.add_argument('--quiet',action='store_true')
    parser.add_argument('--home',type=Path)
    a=parser.parse_args()
    desk=Desk(a.home,a.mode=='desktop')
    if a.mode=='listen':
        return serve(desk,broker=connector.Broker(desk.home))
    if not a.home:
        if a.mode in ('enable','disable','remove'):
            connector.configure(desk,a.mode)
            return desk.snapshot(True,summary_only=True)
        connector.prepare(desk)
    with C.FileLock(desk.home/'workbench.lock'):
        desk.reload()
        first=not desk.page.exists()
        for root in a.project:
            desk.register(root)
        if a.mode=='refresh':
            desk.snapshot(True,summary_only=True)
        if a.mode=='open':
            desk.desktop=desk.cfg.get('preferred')=='桌面'
    if a.mode=='refresh':
        if not a.quiet and (first or desk.cfg.get('auto')):
            D.open_item(desk.page)
        C.emit({'html':str(desk.page),'projects':len(desk.cfg['roots'])})
    else:
        serve(desk)


if __name__=='__main__':
    main()
