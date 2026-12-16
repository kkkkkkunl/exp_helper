"""Native desktop shell. Only this layer imports Tk."""
import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from pathlib import Path
import uuid
import _common as C
import desk_workspace as D
from desk_editor import Editor, choose
import desk_records as E
from desk_schedule_ui import Planner
from desk_stock_ui import Stock
from desk_templates import Templates
from desk_chat_ui import ChatPanel
from desk_media import Media
from desk_recovery_ui import Recovery
from desk_delivery_ui import Delivery

MODULES = ['近期安排','待办','最近访问','重要记录','库存预警']
NAV = ['工作台','实验','日历','样本','引物','抗体','储存','模板','设置']


def button(parent, label, action):
    widget = ttk.Button(parent, text=label, command=action, width=0)
    widget.pack(side='left', padx=3, pady=4)
    return widget


class Window(Editor,Planner,Stock,Templates,ChatPanel,Media,Recovery,Delivery,tk.Tk):
    def __init__(self, projects=(), home=None):
        super().__init__()
        self.title('实验工作台')
        self.geometry('1130x730')
        self.minsize(640,460)
        self.home = home or D.home()
        self.file = self.home / 'layout.json'
        self.cfg = D.read(self.file, {})
        self.db = self.home / 'index.sqlite'
        self.projects, self.documents = [], {}
        self.filters = {}
        self.style = ttk.Style(self)
        self.style.theme_use('clam')
        top = ttk.Frame(self)
        top.pack(fill='x', padx=6)
        button(top,'打开项目',self.choose)
        button(top,'新建项目',lambda:self.choose(True))
        button(top,'新实验',self.new_record)
        button(top,'恢复草稿',self.recover_draft)
        self.scope = ttk.Combobox(top,state='readonly',width=21)
        self.scope.pack(side='left',padx=4)
        self.scope.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        button(top,'命令',self.palette)
        button(top,'助手',self.assistant)
        self.query = ttk.Entry(top,width=10)
        self.query.pack(fill='x',expand=True,padx=5,pady=6)
        self.query.bind('<Return>',lambda e:self.global_search())
        self.status = ttk.Label(self, anchor='w')
        self.status.pack(side='bottom',fill='x',padx=8,pady=4)
        nav = ttk.Frame(self)
        nav.pack(side='left',fill='y',padx=5)
        for name in NAV:
            ttk.Button(nav,text=name,width=8,command=lambda n=name:self.navigate(n)).pack(fill='x',pady=2)
        self.side = ttk.Frame(self)
        bar = ttk.Frame(self.side)
        bar.pack(fill='x')
        button(bar,'折叠',self.assistant)
        button(bar,'关闭助手',lambda:self.assistant(False))
        self.init_chat()
        if self.cfg.get('assistant'):
            self.side.pack(side='right',fill='y')
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill='both',expand=True)
        self.page = ttk.Frame(self.tabs)
        self.tabs.add(self.page,text='工作台')
        self.tabs.bind('<<NotebookTabChanged>>',lambda e:self.context())
        self.actions = {'打开项目':self.choose,'刷新':self.refresh,'助手':self.assistant,
                        '关闭当前标签':self.close_tab,'系统打开':lambda:self.launch('文件'),
                        '定位目录':lambda:self.launch('目录'),'Obsidian':lambda:self.launch('Obsidian'),
                        '命令面板':self.palette,'重置布局':self.reset}
        self.actions.update({'保存当前记录':self.save_current,'新实验':self.new_record,
                             '导出与打印':self.export_view,
                             '备份与恢复':self.backup_menu,'历史版本':self.history,'移至回收站':self.trash_record,
                             '恢复草稿':self.recover_draft,'复制实验':self.copy_record})
        self.actions.update({n:lambda n=n:self.navigate(n) for n in NAV})
        modifier = 'Command-' if sys.platform=='darwin' else 'Control-'
        self.keys = self.cfg.setdefault('keys',{'命令面板':modifier+'k','关闭当前标签':modifier+'w','刷新':'F5'})
        if '保存当前记录' not in self.keys and modifier+'s' not in self.keys.values():
            self.keys['保存当前记录'] = modifier+'s'
        for name,key in self.keys.items():
            self.shortcut(name,key)
        self.theme(self.cfg.get('theme','随系统'))
        for root in [*self.cfg.get('projects',[]),*projects]:
            try:
                self.add(C.Project(C.find_project_root(root)))
            except (C.SkillError,OSError,ValueError) as error:
                messagebox.showwarning('项目不可用',str(error))
        self.scope.configure(values=['全部项目']+[p.name+' · '+str(p.root) for p in self.projects])
        self.scope.current(0)
        self.current = '工作台'
        self.refresh()
        self.protocol('WM_DELETE_WINDOW',self.quit_app)
        self.timer = self.after(2500,self.watch)
        self.daily_timer = self.after(30000,self.daily)

    def report_callback_exception(self,typ,value,tb):
        messagebox.showerror('操作未完成',str(value))

    def persist(self):
        self.cfg['projects'] = [str(p.root) for p in self.projects]
        D.save(self.file,self.cfg)

    def quit_app(self):
        for tab in self.documents:
            frame = self.nametowidget(tab)
            if hasattr(frame,'session'):
                self.checkpoint(frame)
        self.after_cancel(self.timer)
        self.after_cancel(self.daily_timer)
        self.persist()
        self.destroy()

    def theme(self,name):
        self.cfg['theme'] = name
        dark = name == '深色'
        if name == '随系统' and os.name == 'nt':
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
                    dark = not winreg.QueryValueEx(key,'AppsUseLightTheme')[0]
            except OSError:
                pass
        bg,fg,card = ('#202930','#e0e9ed','#303e48') if dark else ('#edf2f3','#203943','#ffffff')
        self.configure(bg=bg)
        font = 'PingFang SC' if sys.platform=='darwin' else 'Microsoft YaHei UI'
        self.style.configure('.',background=bg,foreground=fg,fieldbackground=card,font=(font,10))
        self.style.configure('TButton',background=card,padding=6)
        self.style.configure('Treeview',rowheight=29,background=card)
        self.style.map('TButton',background=[('active','#43786f')],foreground=[('active','white')])
        self.style.map('TCombobox',fieldbackground=[('readonly',card)],foreground=[('readonly',fg)])
        self.style.map('TNotebook.Tab',background=[('selected','#286961')],foreground=[('selected','white')])
        self.style.configure('TNotebook.Tab',padding=(10,6))
        self.style.configure('Count.TButton',font=(font,12,'bold'),padding=10)
        self.colors = card,fg
        for tab in self.documents:
            self.nametowidget(tab).reader.configure(bg=card,fg=fg)

    def add(self,p):
        for old in self.projects:
            if old.root == p.root:
                return
            if D.identity(old)==D.identity(p):
                raise C.SkillError('重复项目身份，请核实迁移或副本')
        self.projects.append(p)

    def choose(self,new=False):
        root = filedialog.askdirectory(title='选择空目录' if new else '选择项目目录')
        if root:
            p = D.create(root) if new else C.Project(C.find_project_root(root))
            self.add(p)
            if new:
                self.calendar_setup(p)
            self.scope.configure(values=['全部项目']+[x.name+' · '+str(x.root) for x in self.projects])
            self.scope.current(1+next(i for i,x in enumerate(self.projects) if x.root==p.root))
            self.persist()
            self.refresh()
            if D.inspect(p)['upgrade']:
                self.navigate('设置')

    def selected(self):
        i = self.scope.current()
        return self.projects[i-1:i] if i>0 else self.projects

    def refresh(self):
        D.rebuild(self.db,self.selected())
        self.navigate(self.current)

    def context(self):
        self.refresh_chat()
        row = self.documents.get(self.tabs.select())
        self.status.configure(text=(row['path'] or row['root']+' · 草稿') if row else self.scope.get())

    def global_search(self):
        from desk_stock import containers,alerts
        term = self.query.get().strip().casefold()
        self.current = '实验'
        self.refresh()
        if not term:
            return
        results,seen = [],set()
        for p in self.selected():
            if p.samples in seen:
                continue
            seen.add(p.samples)
            try:
                for (kind,sid),obj in containers(p).items():
                    if term in C.json_text(obj).casefold():
                        label = f"{kind}   {p.name}   {sid}   {obj.get('name','')}   "+' · '.join(alerts(obj))
                        results.append((label,p,kind,obj))
            except (C.SkillError,OSError,ValueError) as exc:
                self.status.configure(text=str(exc))
        if results:
            i = choose(self,'库存匹配 · 实验结果已显示在列表中',[x[0] for x in results])
            if i is not None:
                self.stock_detail(*results[i][1:])

    def close_tab(self):
        tab = self.tabs.select()
        if tab in self.documents:
            frame = self.nametowidget(tab)
            if hasattr(frame,'session'):
                self.checkpoint(frame)
            self.documents.pop(tab)
            self.nametowidget(tab).destroy()

    def launch(self,mode):
        row = self.documents.get(self.tabs.select())
        if row and row['path']:
            D.open_item(D.locate(row['path'],mode))

    def open_record(self,row):
        for tab,old in self.documents.items():
            if old['path']==row['path']:
                self.tabs.select(tab)
                return
        self.cfg['recent'] = [row['path']]+[x for x in self.cfg.get('recent',[]) if x!=row['path']][:19]
        if not row['readonly']:
            p = next(p for p in self.projects if str(p.root)==row['root'])
            self.edit(p,E.open_existing(p,row['eid']),row)
            return
        text = Path(row['path']).read_text(encoding='utf-8')
        frame = ttk.Frame(self.tabs)
        bar = ttk.Frame(frame)
        bar.pack(fill='x')
        for name in ('系统打开','定位目录','Obsidian','关闭当前标签'):
            button(bar,name,self.actions[name])
        ttk.Label(frame,text=row['warning'] or '只读预览').pack(anchor='w')
        frame.reader = tk.Text(frame,wrap='word',padx=20,pady=14,bg=self.colors[0],fg=self.colors[1])
        frame.reader.insert('1.0',text)
        frame.reader.configure(state='disabled')
        frame.reader.pack(fill='both',expand=True)
        self.documents[str(frame)] = row
        self.tabs.add(frame,text=row['name']+' · '+row['eid'])
        self.tabs.select(frame)

    def flag(self,key):
        frame = self.nametowidget(self.tabs.select())
        row = self.documents[str(frame)]
        p = next(p for p in self.projects if str(p.root)==row['root'])
        path = Path(row['path'])
        with C.FileLock(p.state/'workflow.lock'):
            D.guard(p)
            if path.read_text(encoding='utf-8') != frame.reader.get('1.0','end-1c'):
                raise C.SkillError('记录已变化，请关闭后刷新并重新打开')
            fn = D.W.set_completed if key=='completed' else D.W.set_important
            fields = E.M.blocks(E.M.split(frame.session['base'])[0])[1]
            current = C._yamlish.loads(fields.get(key,key+': false'))[key]
            fn(p,row['eid'],not current)
        self.close_tab()
        self.refresh()
        self.open_record(next(r for r in D.records(p) if r['eid']==row['eid']))

    def assistant(self,show=None):
        if show is False:
            self.cfg.pop('active_model',None)
            self.refresh_chat()
        show = not self.side.winfo_manager() if show is None else show
        if show:
            self.side.pack(side='right',fill='y',before=self.tabs)
        else:
            self.side.pack_forget()
        self.cfg['assistant'] = bool(show)
        self.persist()

    def shortcut(self,name,key):
        key = key.strip().replace('+','-').replace('Ctrl-','Control-')
        if any(k.casefold()==key.casefold() and n!=name for n,k in self.keys.items()):
            raise C.SkillError('快捷键冲突')
        if not key or '<' in key or '>' in key:
            raise C.SkillError('请输入 Control-k 或 F5 等键位')
        self.bind('<'+key+'>',lambda e:self.actions[name]())
        if name in self.keys and self.keys[name]!=key:
            self.unbind('<'+self.keys[name]+'>')
        self.keys[name] = key

    def palette(self):
        win = tk.Toplevel(self)
        win.title('命令面板')
        query = ttk.Entry(win)
        query.pack(fill='x')
        query.focus_set()
        box = tk.Listbox(win,width=46,height=16)
        box.pack(fill='both',expand=True)
        fav = self.cfg.setdefault('favorites',[])
        names = []
        def render(*args):
            names[:] = sorted((n for n in self.actions if query.get().lower() in n.lower()),key=lambda n:n not in fav)
            box.delete(0,'end')
            for n in names:
                box.insert('end',('★ ' if n in fav else '    ')+n+'    '+self.keys.get(n,''))
            box.selection_set(0)
        def act(mode):
            if not names:
                return
            n = names[box.index('active') if not box.curselection() else box.curselection()[0]]
            if mode=='run':
                win.destroy()
                self.actions[n]()
                return
            if mode=='fav':
                fav.remove(n) if n in fav else fav.append(n)
            else:
                key = simpledialog.askstring('快捷键','如 Control-j',parent=win)
                if key:
                    self.shortcut(n,key)
            self.persist()
            render()
        query.bind('<KeyRelease>',render)
        box.bind('<Double-1>',lambda e:act('run'))
        win.bind('<Return>',lambda e:act('run'))
        button(win,'执行',lambda:act('run'))
        button(win,'收藏 / 取消',lambda:act('fav'))
        button(win,'快捷键',lambda:act('key'))
        render()

    def reset(self):
        for k in ('order','hidden','sizes'):
            self.cfg.pop(k,None)
        if self.side.winfo_manager():
            self.assistant()
        self.navigate('工作台')

    def navigate(self,name):
        self.current = name
        self.tabs.tab(self.page,text=name)
        self.tabs.select(self.page)
        for child in self.page.winfo_children():
            child.destroy()
        self.context()
        if name in ('样本','引物','抗体','储存'):
            self.inventory_page(name)
            return
        if name=='日历':
            self.agenda()
            return
        if name=='模板':
            self.templates_page()
            return
        if name=='设置':
            bar = ttk.Frame(self.page)
            bar.pack(fill='x')
            for theme in ('浅色','深色','随系统'):
                button(bar,theme,lambda t=theme:self.theme(t))
            button(bar,'重置布局',self.reset)
            button(bar,'备份与恢复',self.backup_menu)
            import desk_update
            if sys.platform=='darwin':
                ttk.Label(bar,text='Mac 预览版 '+desk_update.VERSION).pack(side='left')
            else:
                button(bar,'版本 '+desk_update.VERSION,lambda:desk_update.update_ui(self))
            for p in self.selected():
                report = D.inspect(p)
                ttk.Button(self.page,text=p.name+' · 本地 Skill（只读）',command=lambda p=p:self.local_skills(p)).pack(anchor='w')
                ttk.Label(self.page,text=f'{p.name}   {p.root}\n知识库   {p.kb}\n样本库   {p.samples}\n'+
                          (report['blocked'] or str(report['errors']) if report['errors'] or report['blocked'] else '兼容检查完成')).pack(anchor='w',pady=8)
                if report['upgrade']:
                    ttk.Button(self.page,text='预览迁移',command=lambda p=p:self.upgrade(p)).pack(anchor='w')
            return
        if name not in ('工作台','实验'):
            ttk.Label(self.page,text=name+' · 尚未接入').pack(pady=30)
            return
        scope = {k:v for k,v in self.filters.items() if k not in ('important','completed')}
        rows = D.search(self.db,self.query.get(),**scope)
        if name=='工作台':
            bar = ttk.Frame(self.page)
            bar.pack(fill='x',pady=8)
            for label,count,flags in zip(('全部','进行中','重要','已完成'),D.counts(rows),
                                         ({},{'completed':False},{'important':True},{'completed':True})):
                b = button(bar,f'{label}  {count}',lambda f=flags:self.show({**scope,**f}))
                b.configure(style='Count.TButton')
                b.pack_configure(expand=True,fill='x')
            bad = sum(bool(r['warning']) for r in rows)
            if bad:
                ttk.Label(self.page,text=f'{bad} 条记录需核对，请在全部列表查看原因').pack(anchor='w')
            if not self.projects:
                ttk.Label(self.page,text='打开已有项目，或选择空目录新建项目').pack(pady=20)
            self.modules(rows)
            return
        bar = ttk.Frame(self.page)
        bar.pack(fill='x')
        button(bar,'清除筛选',lambda:self.show({}))
        for key,value,title in [('important',True,'重要'),('completed',True,'已完成'),('completed',False,'进行中')]:
            button(bar,('✓ ' if self.filters.get(key)==value else '')+title,
                   lambda k=key,v=value:self.show(dict(self.filters,**{k:v})))
        button(bar,'刷新',self.refresh)
        button(bar,'更多筛选',self.filter_view)
        button(bar,'保存视图',self.save_view)
        button(bar,'打开视图',self.load_view)
        button(bar,'导出与打印',self.export_view)
        self.table(self.page,D.search(self.db,self.query.get(),**self.filters))

    def upgrade(self,p):
        preview = D.inspect(p)
        dest = self.home/'migration'/uuid.uuid4().hex
        if messagebox.askyesno('升级至 v4',C.json_text(preview)+f'\n备份到 {dest} 后升级？'):
            D.migrate(p,preview,dest,True)
            self.refresh()

    def show(self,flags):
        self.filters = flags
        self.navigate('实验')

    def table(self,parent,rows):
        tree = ttk.Treeview(parent,columns=('日期','项目','实验编号','标题','提示'),show='headings')
        for col,width in zip(tree['columns'],(96,90,145,220,175)):
            tree.heading(col,text=col)
            tree.column(col,width=width,minwidth=40)
        for i,r in enumerate(rows):
            tree.insert('','end',iid=str(i),values=(r['actual'],r['name'],r['eid'],
                ('★ ' if r['important'] else '')+str(r['title']),r['warning']))
        def open_row(event):
            i = tree.identify_row(event.y)
            if i:
                self.open_record(rows[int(i)])
        tree.bind('<ButtonRelease-1>',open_row)
        tree.pack(fill='both',expand=True)

    def modules(self,rows):
        order = self.cfg.setdefault('order',MODULES.copy())
        hidden = self.cfg.setdefault('hidden',[])
        sizes = self.cfg.setdefault('sizes',{})
        recent = self.cfg.get('recent',[])
        data = D.dashboard(self.selected(),rows)
        pane = ttk.Panedwindow(self.page,orient='vertical')
        pane.pack(fill='both',expand=True)
        visible = [n for n in order if n not in hidden]
        frames = {}
        def hide(n):
            hidden.append(n)
            self.navigate('工作台')
        def drop(e,n):
            for other,f in frames.items():
                if f.winfo_rooty() <= e.y_root < f.winfo_rooty()+f.winfo_height() and n!=other:
                    i = order.index(other)
                    order.remove(n)
                    order.insert(i,n)
                    self.navigate('工作台')
                    break
        def resize(e):
            for n,f in frames.items():
                sizes[n] = f.winfo_height()
        pane.bind('<ButtonRelease-1>',resize)
        for n in visible:
            f = frames[n] = ttk.Frame(pane,height=sizes.get(n,95))
            f.pack_propagate(False)
            pane.add(f,weight=1)
            bar = ttk.Frame(f)
            bar.pack(fill='x')
            label = ttk.Label(bar,text='  ≡   '+n,cursor='fleur')
            label.pack(side='left',fill='x',expand=True)
            label.bind('<ButtonRelease-1>',lambda e,n=n:drop(e,n))
            ttk.Button(bar,text='隐藏',width=5,command=lambda n=n:hide(n)).pack(side='right')
            if n in ('最近访问','重要记录'):
                items = sorted(rows,key=lambda r:recent.index(r['path']) if r['path'] in recent else 999) if n=='最近访问' else [r for r in rows if r['important']]
                self.table(f,items)
            else:
                listing = tk.Listbox(f,bg=self.colors[0],fg=self.colors[1],borderwidth=0)
                listing.insert('end',*(data[n] or ['暂无数据']))
                listing.pack(fill='both',expand=True,padx=8)
