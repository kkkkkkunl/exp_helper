"""Desktop record tabs and local recovery."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from pathlib import Path
import re

import _common as C
import desk_workspace as D
import desk_records as E


def choose(parent,title,items):
    if not items:
        raise C.SkillError('没有可选项')
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    box = tk.Listbox(dialog,width=75,height=min(18,len(items)),exportselection=False)
    box.pack(fill='both',expand=True)
    box.insert('end',*items)
    box.selection_set(0)
    result = []
    def accept(*args):
        if box.curselection():
            result.append(box.curselection()[0])
            dialog.destroy()
    ttk.Button(dialog,text='选择',command=accept).pack()
    box.bind('<Double-1>',accept)
    dialog.bind('<Return>',accept)
    dialog.grab_set()
    dialog.wait_window()
    return result[0] if result else None


def review(parent,title,text):
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    output = tk.Text(dialog,wrap='word',width=85,height=30,padx=14,pady=10)
    output.insert('1.0',text)
    output.configure(state='disabled')
    output.pack(fill='both',expand=True)
    accepted = []
    def confirm():
        accepted.append(True)
        dialog.destroy()
    ttk.Button(dialog,text='确认提交',command=confirm).pack(side='right')
    ttk.Button(dialog,text='返回修改',command=dialog.destroy).pack(side='right')
    dialog.grab_set()
    dialog.wait_window()
    return bool(accepted)


class Editor:
    def project_for_new(self):
        projects = self.selected()
        if len(projects)==1:
            return projects[0]
        i = choose(self,'选择项目',[str(p.root) for p in projects])
        return projects[i] if i is not None else None

    def new_record(self):
        p = self.project_for_new()
        if not p:
            return
        templates = p.cfg.get('method_templates') or []
        i = choose(self,'新建实验',['空白实验']+['模板 · '+t['name'] for t in templates])
        if i is not None:
            self.edit(p,E.fresh(p,templates[i-1]['name'] if i else None))

    def copy_record(self):
        row = self.documents.get(self.tabs.select())
        if not row or not row.get('eid'):
            return
        p = next(p for p in self.projects if str(p.root)==row['root'])
        source = Path(row['path']).read_text(encoding='utf-8')
        selected = [line for line in E.references(source) if messagebox.askyesno('带入此参考条件？',line)]
        state = D.W.peek_state(p,row['eid'])
        template = state.get('template_snapshot') or {}
        name = template.get('name')
        if name and not any(t['name']==name for t in p.cfg.get('method_templates',[])):
            name = None
        self.edit(p,E.fresh(p,name,template.get('version'),selected))

    def edit(self,p,session,row=None):
        eid = session['experiment']
        for tab in self.documents:
            old = getattr(self.nametowidget(tab),'session',{})
            if old.get('id')==session['id'] or (eid and old.get('experiment')==eid and old.get('root')==str(p.root)):
                self.tabs.select(tab)
                return
        frame = ttk.Frame(self.tabs)
        frame.session,frame.project = session,p
        self.documents[str(frame)] = row or dict(root=str(p.root),eid=eid,
            path=str(p.experiment_dir(eid)/C.RECORD_NAME) if eid else '')
        bar = ttk.Frame(frame)
        bar.pack(fill='x')
        def add(label,fn):
            ttk.Button(bar,text=label,command=fn,width=0).pack(side='left',padx=2,pady=3)
        add('确认保存',self.save_current)
        add('暂停',lambda:self.save_current('pause'))
        add('阶段引导',lambda:self.guide(frame))
        add('附件',lambda:self.attachments(frame))
        add('最终结果',lambda:self.save_current('final_results'))
        add('分节表单',lambda:self.form(frame))
        add('Markdown / 所见即所得',lambda:self.format_view(frame))
        add('丢弃草稿',lambda:self.discard(frame))
        add('关闭',self.close_tab)
        if eid:
            bar = ttk.Frame(frame)
            bar.pack(fill='x')
            for name in ('系统打开','定位目录','Obsidian','复制实验','导出与打印'):
                add(name,self.actions[name])
            for key,label in [('completed','完成'),('important','重要')]:
                add(('取消' if E.M.blocks(E.M.split(session['text'])[0])[1].get(key,'').strip().endswith('true') else '标记')+label,
                    lambda k=key:self.flag(k))
        frame.note = ttk.Label(frame,text='本地草稿 · 确认保存后才写入项目' if not eid else '编辑中的修改仅存于本地恢复副本')
        frame.note.pack(anchor='w',padx=8)
        text = frame.reader = tk.Text(frame,wrap='word',undo=True,padx=18,pady=10,bg=self.colors[0],
                                      fg=self.colors[1],insertbackground=self.colors[1],font=('Microsoft YaHei UI',11))
        text.pack(fill='both',expand=True)
        text.insert('1.0',session['text'])
        text.edit_reset()
        text.edit_modified(False)
        frame.pretty = False
        from desk_media import enable_drop
        frame.drop_callback = enable_drop(text,lambda paths:self.add_files(frame,paths))
        frame.tools = ttk.Frame(frame)
        for title,opening,closing in [('粗体','**','**'),('行内代码',chr(96),chr(96)),('链接','[',']')]:
            def wrap(a=opening,b=closing):
                if not text.tag_ranges('sel'):
                    raise C.SkillError('请先选择一段文字')
                if a=='[':
                    href = simpledialog.askstring('链接','地址')
                    if not href:
                        return
                    b += '('+href+')'
                text.replace('sel.first','sel.last',a+text.get('sel.first','sel.last')+b)
            ttk.Button(frame.tools,text=title,command=wrap).pack(side='left')
        def changed(event):
            if text.edit_modified():
                text.edit_modified(False)
                self.checkpoint(frame)
                if frame.pretty:
                    self.decorate(frame)
        text.bind('<<Modified>>',changed)
        self.tabs.add(frame,text=p.name+' · '+(eid or '新草稿'))
        self.tabs.select(frame)
        if not eid:
            self.checkpoint(frame)

    def checkpoint(self,frame):
        session = frame.session
        session['text'] = frame.reader.get('1.0','end-1c')
        path = E.recovery(self.home,session)
        if session['experiment'] and session['text']==session['base'] and not session['entry']:
            path.unlink(missing_ok=True)
        else:
            D.save(path,session)

    def discard(self,frame):
        if messagebox.askyesno('丢弃恢复副本','确定丢弃未提交的修改？'):
            E.recovery(self.home,frame.session).unlink(missing_ok=True)
            self.documents.pop(str(frame))
            frame.destroy()

    def recover_draft(self):
        drafts = [D.read(f) for f in (self.home/'drafts').glob('*.json')]
        available = [(p,s) for s in drafts for p in self.projects if s['root']==str(p.root) and s['project']==D.identity(p)]
        i = choose(self,'恢复本地草稿',[str(p.root)+' · '+(s['experiment'] or s['id'][:8]) for p,s in available])
        if i is not None:
            p,s = available[i]
            receipt = D.read(E.S.receipt_path(p,s['id']))
            if receipt:
                if s.get('files') and review(self,'核对并续办附件',C.json_text(s['files'])):
                    if s['files']!=receipt['draft'].get('desktop_files'):
                        raise C.SkillError('附件与已确认清单不一致')
                    E.commit(p,receipt['draft'],None)
                    E.recovery(self.home,s).unlink(missing_ok=True)
                    self.refresh()
                    return
                raise C.SkillError('该请求已保存，请打开记录 '+receipt['experiment'])
            self.edit(p,s)

    def form(self,frame):
        self.checkpoint(frame)
        text = frame.session['text']
        parts = list(E.sections(text))
        i = choose(self,'选择字段 · 未映射内容保留原文',[item[0] for item in parts])
        if i is None:
            return
        name,start,end = parts[i]
        win = tk.Toplevel(self)
        win.title(name)
        field = tk.Text(win,width=72,height=16,wrap='word')
        field.pack(fill='both',expand=True)
        field.insert('1.0',text[start:end])
        def apply():
            updated = field.get('1.0','end-1c')
            if updated and not updated.endswith('\n'):
                updated += '\n'
            frame.reader.replace(f'1.0+{start}c',f'1.0+{end}c',updated)
            win.destroy()
        ttk.Button(win,text='应用到草稿',command=apply).pack()
        win.grab_set()
        win.wait_window()

    def format_view(self,frame):
        frame.pretty = not frame.pretty
        if frame.pretty:
            frame.tools.pack(before=frame.reader,fill='x')
            frame.note.configure(text='标题、粗体和链接可直接编辑，表格与扩展块保留原文')
        else:
            frame.tools.pack_forget()
            frame.note.configure(text='Markdown 源码 · 仅保存本地恢复副本')
        self.decorate(frame)

    def decorate(self,frame):
        text = frame.reader
        for tag in ('heading','marker','bold','table','link'):
            text.tag_remove(tag,'1.0','end')
        if not frame.pretty:
            return
        text.tag_configure('marker',elide=True)
        text.tag_configure('heading',font=('Microsoft YaHei UI',15,'bold'),spacing1=9)
        text.tag_configure('bold',font=('Microsoft YaHei UI',11,'bold'))
        text.tag_configure('table',font=('Consolas',11))
        text.tag_configure('link',underline=True,foreground='#428ab5')
        fenced = False
        for i,line in enumerate(text.get('1.0','end-1c').splitlines(),1):
            if line.lstrip().startswith(('~~~',chr(96)*3)):
                fenced = not fenced
                continue
            if fenced:
                continue
            for m in re.finditer(r'\[([^\]]+)\]\([^)]+\)',line):
                text.tag_add('marker',f'{i}.{m.start()}',f'{i}.{m.start(1)}')
                text.tag_add('link',f'{i}.{m.start(1)}',f'{i}.{m.end(1)}')
                text.tag_add('marker',f'{i}.{m.end(1)}',f'{i}.{m.end()}')
            match = re.match(r'#{1,4} ',line)
            if match:
                text.tag_add('marker',f'{i}.0',f'{i}.{match.end()}')
                text.tag_add('heading',f'{i}.{match.end()}',f'{i}.end')
            if line.startswith('|'):
                text.tag_add('table',f'{i}.0',f'{i}.end')
            for m in re.finditer(r'\*\*(.+?)\*\*',line):
                text.tag_add('marker',f'{i}.{m.start()}',f'{i}.{m.start(1)}')
                text.tag_add('bold',f'{i}.{m.start(1)}',f'{i}.{m.end(1)}')
                text.tag_add('marker',f'{i}.{m.end(1)}',f'{i}.{m.end()}')

    def watch(self):
        try:
            if self.grab_current():
                return
            for tab in list(self.documents):
                frame = self.nametowidget(tab)
                s = getattr(frame,'session',None)
                if not s or not s['experiment']:
                    continue
                try:
                    self.sync_editor(frame)
                except (OSError,ValueError,RuntimeError) as exc:
                    frame.note.configure(text='外部变化 · '+str(exc))
        finally:
            self.timer = self.after(2500,self.watch)

    def sync_editor(self,frame,resolve=False):
        def decide(left,right):
            return messagebox.askyesnocancel('合并冲突',f'是 · 本地\n{left}\n否 · 磁盘\n{right}\n取消 · 暂不处理')
        session = frame.session
        session['text'] = frame.reader.get('1.0','end-1c')
        if E.reconcile(frame.project,session,decide if resolve else None):
            frame.reader.replace('1.0','end-1c',session['text'])
            frame.note.configure(text='已合并外部修改，请核对后提交')
            self.checkpoint(frame)

    def save_current(self,action='confirm'):
        if self.tabs.select() not in self.documents:
            return
        frame = self.nametowidget(self.tabs.select())
        if not hasattr(frame,'session'):
            raise C.SkillError('当前为只读记录')
        self.sync_editor(frame,True)
        self.checkpoint(frame)
        p,s = frame.project,frame.session
        data = E.draft(p,s,action)
        view = E.preview(p,data)
        warning = '手动完成标记与整理状态不同，保留人工选择。\n' if view['completion_conflict'] else ''
        if s.get('files'):
            warning += '确认后按清单处理附件，移动会删除源文件。\n'+C.json_text(s['files'])
        if action=='final_results':
            warning += '明确提交最终结果，满足库存和证据条件后自动归档。\n'
        if view['calculations'] or view['conditions'] or data.get('inventory_review'):
            warning += C.json_text([view['calculations'],view['conditions'],data.get('inventory_review')])
        if not review(self,'核对正式记录 · '+p.name,warning+view['record']):
            return
        receipt = E.commit(p,data,view['preview_hash'])
        E.recovery(self.home,s).unlink(missing_ok=True)
        self.documents.pop(str(frame))
        frame.destroy()
        self.refresh()
        row = next(r for r in D.records(p) if r['eid']==receipt['experiment'])
        self.open_record(row)
        self.status.configure(text=f"已保存 {row['eid']}  ·  库存 {receipt['inventory']}  ·  "+('已归档' if receipt['archived'] else '未归档'))

    def guide(self,frame):
        import copy
        p,s = frame.project,frame.session
        self.sync_editor(frame,True)
        entry = copy.deepcopy(s['entry'])
        def check():
            return E.preview(p,E.draft(p,dict(s,entry=entry)))
        view = check()
        stages = E.S._stages(view['template'])
        actions = ['查看进度与校验','添加计算请求','核对库存变化']
        if stages:
            actions += ['添加样本','记录当前步骤']
        index = choose(self,'阶段引导',actions)
        if index is None:
            return
        if index==1:
            if not entry.get('experiment_type') and not s['experiment']:
                kind = simpledialog.askstring('实验类型','项目中绑定本地计算工具的实验类型')
                if not kind:
                    return
                entry['experiment_type'] = kind
            value = simpledialog.askstring('本地计算','输入已绑定计算的 JSON 请求，含 id、calculation、sample、stage、step、inputs、params')
            if not value:
                return
            import json
            entry.setdefault('calculations',[]).append(json.loads(value))
        if index==2:
            reason = simpledialog.askstring('本轮无库存变化','仅在已核对无变化时填写依据。涉及实际取用请取消，另走库存清单。')
            if not reason:
                return
            entry['inventory_review'] = {'mode':'none','reason':reason}
        if index==3:
            ids = simpledialog.askstring('关联已登记样本','样本编号，以逗号分开')
            if not ids:
                return
            roots = [k for k,v in stages.items() if v['entry']]
            selected = choose(self,'选择入口阶段',[stages[k]['title'] for k in roots])
            if selected is None:
                return
            entry['entry'] = roots[selected]
            entry['samples'] = sorted(set(entry.get('samples',[])+re.split('[，, ]+',ids.strip())))
        if index==4:
            prompts = view['prompts']
            sel = choose(self,'按样本继续',[x['sample']+' · '+x['stage']+' · '+(x.get('title') or str(x.get('conditions') or x.get('choose_next_stage'))) for x in prompts])
            if sel is None:
                return
            item = prompts[sel]
            if 'step' not in item:
                raise C.SkillError(C.json_text(item))
            values = {}
            for f in item['fields']:
                value = simpledialog.askstring(item['title'],f['label']+' '+str(f.get('unit',''))+'（留空待补）')
                if value is None:
                    return
                if value:
                    values[f['id']] = dict(value=float(value) if f['type']=='number' else value,source='user',unit=f.get('unit'))
            executed = messagebox.askyesnocancel('实际状态','该样本已实际执行本步骤？')
            if executed is None:
                return
            op = dict(sample=item['sample'],stage=item['stage'],step=item['step'],values=values,executed=executed)
            entry.setdefault('operations',[]).append(op)
        view = check()
        summary = {k:view[k] for k in ('prompts','conditions','calculations','remaining','skill')}
        if review(self,'核对后仅加入草稿',C.json_text(summary)+'\n'+view['record']):
            s['entry'] = entry
            self.checkpoint(frame)
            frame.note.configure(text='已保留阶段草稿 · 正式提交前请核对预览')

    def filter_view(self):
        win = tk.Toplevel(self)
        win.title('筛选实验')
        inputs = {}
        for key,label in [('tags','标签'),('kind','类型'),('samples','关联样本'),('start','起始日期'),('end','截止日期'),('days','最近天数'),('sort','排序')]:
            row = ttk.Frame(win)
            row.pack(fill='x',padx=10,pady=4)
            ttk.Label(row,text=label,width=12).pack(side='left')
            field = ttk.Combobox(row,values=['实际日期','重要','更新']) if key=='sort' else ttk.Entry(row)
            field.insert(0,self.filters.get(key,''))
            field.pack(side='left')
            inputs[key] = field
        def apply():
            from datetime import date
            new = {k:v.get().strip() for k,v in inputs.items()}
            for k in ('start','end'):
                if new[k]:
                    date.fromisoformat(new[k])
            if new['days'] and int(new['days'])<=0:
                raise C.SkillError('最近天数应为正整数')
            win.destroy()
            self.show({**self.filters,**new})
        ttk.Button(win,text='应用',command=apply).pack()
        win.grab_set()

    def save_view(self):
        name = simpledialog.askstring('保存视图','名称')
        if name:
            self.cfg.setdefault('views',{})[name] = dict(filters=self.filters,query=self.query.get(),
                project=D.identity(self.selected()[0]) if self.scope.current()>0 else None)
            self.persist()

    def load_view(self):
        views = self.cfg.get('views',{})
        i = choose(self,'打开视图',list(views))
        if i is None:
            return
        view = list(views.values())[i]
        ids = [None]+[D.identity(p) for p in self.projects]
        if view['project'] not in ids:
            raise C.SkillError('视图关联项目未打开')
        self.scope.current(ids.index(view['project']))
        self.query.delete(0,'end')
        self.query.insert(0,view['query'])
        self.filters = dict(view['filters'])
        self.current = '实验'
        self.refresh()
