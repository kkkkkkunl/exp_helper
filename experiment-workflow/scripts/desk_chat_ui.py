"""Conversation panel with explicit session boundaries."""
from pathlib import Path
import uuid
import tkinter as tk
from tkinter import ttk, simpledialog, filedialog, messagebox

import _common as C
import desk_workspace as D
import desk_assistant as A
import desk_records as E
import desk_commands as Actions
from desk_editor import choose, review
from desk_stock_ui import input_fields


class ChatPanel:
    def init_chat(self):
        self.profile = self.cfg.setdefault('models',{})
        self.policy = self.cfg.setdefault('external',{})
        self.session_ids = self.cfg.setdefault('sessions',{})
        self.mode = ttk.Combobox(self.side,values=['确认','自主'],state='readonly',width=10)
        self.mode.current(0)
        self.mode.pack(fill='x')
        self.space = 'global'
        self.chat_title = ttk.Label(self.side,wraplength=265)
        self.chat_title.pack(fill='x')
        bar = ttk.Frame(self.side)
        bar.pack(fill='x')
        for label,fn in [('模型',self.models),('会话',self.sessions),('外发',self.privacy),('附件',self.attach_text)]:
            ttk.Button(bar,text=label,width=5,command=fn).pack(side='left')
        self.log = tk.Text(self.side,width=32,height=10,wrap='word',state='disabled')
        self.log.pack(fill='both',expand=True)
        self.prompt = tk.Text(self.side,width=32,height=4,wrap='word')
        self.prompt.pack(fill='x')
        bar = ttk.Frame(self.side)
        bar.pack(fill='x')
        for label,fn in [('发送',self.ask),('转草稿',self.accept_answer),('操作',self.business)]:
            ttk.Button(bar,text=label,width=7,command=fn).pack(side='left')

    def refresh_chat(self):
        row = self.documents.get(self.tabs.select())
        if row:
            p = next(x for x in self.projects if str(x.root)==row['root'])
            space = A.scope(p,row.get('eid'))
        else:
            space = A.scope(self.selected()[0]) if self.scope.current()>0 and self.selected() else 'global'
        if self.space!=space:
            self.prompt.delete('1.0','end')
        self.space = space
        self.chat_file = A.conversation(self.home,space)
        self.chats = D.read(self.chat_file,{})
        self.chat = self.chats.get(self.session_ids.get(space))
        model = self.profile.get(self.cfg.get('active_model'),{})
        scope = '全局' if space=='global' else space[:8]+(' · '+space.split('/')[1] if '/' in space else ' · 项目')
        self.chat_title.configure(text=scope+' / '+(self.chat or {}).get('title','新会话')+' / '+model.get('model','模型关闭'))
        self.log.configure(state='normal')
        self.log.delete('1.0','end')
        for entry in (self.chat or {}).get('history',[]):
            self.log.insert('end',('我' if entry['role']=='user' else '助手')+'\n'+entry['content']+'\n\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def models(self):
        keys = list(self.profile)
        labels = ['关闭模型','新建配置','测试当前连接']+[self.profile[k]['model']+' · '+self.profile[k]['url'] for k in keys]
        i = choose(self,'模型 · 兼容 Chat Completions 接口',labels)
        if i is None:
            return
        if i==0:
            self.cfg.pop('active_model',None)
        elif i==1:
            data = input_fields(self,'模型配置',dict(url=('服务根地址','http://127.0.0.1:11434/v1'),model=('模型名称','')))
            if not data or not data.get('model'):
                return
            uid = uuid.uuid4().hex
            data.update(id=uid,local=messagebox.askyesno('运行位置','这是本地模型吗？'),enabled=True)
            A.endpoint(data)
            token = simpledialog.askstring('系统凭据','密钥（无需密钥可留空）',show='*')
            if token is None:
                return
            if token:
                A.secret(uid,token)
            self.profile[uid]=data
            self.cfg['active_model']=uid
        elif i==2:
            A.send(self.profile.get(self.cfg.get('active_model')),None,'',{},test=True)
            messagebox.showinfo('模型','连接测试成功')
        else:
            self.cfg['active_model']=keys[i-3]
        self.persist()
        self.refresh_chat()

    def sessions(self):
        keys = list(self.chats)
        i = choose(self,'会话',['新建','重命名当前会话','删除当前会话']+[self.chats[k]['title'] for k in keys])
        if i is None:
            return
        if i in (0,1):
            title = simpledialog.askstring('会话','会话名称')
            if not title:
                return
            if i==0:
                self.session_ids[self.space] = A.create(self.home,self.space,title)
            elif self.chat:
                self.chat['title']=title
                D.save(self.chat_file,self.chats)
        elif i==2 and self.chat and messagebox.askyesno('删除会话','仅删除当前会话和附件引用？'):
            self.chats.pop(self.session_ids.pop(self.space))
            D.save(self.chat_file,self.chats)
        elif i>=3:
            self.session_ids[self.space]=keys[i-3]
        self.persist()
        self.refresh_chat()

    def ensure_chat(self):
        if not self.chat:
            self.session_ids[self.space] = A.create(self.home,self.space,'新会话')
            self.persist()
            self.refresh_chat()

    def attach_text(self):
        import desk_files as F
        files=(self.chat or {}).get('files',[])
        if files:
            i=choose(self,'附件',['添加本机资料']+[Path(f['path']).name for f in files])
            if i is None:
                return
            if i:
                f=files[i-1]
                action=choose(self,'附件操作',['选择打开程序','打开所在文件夹'])
                if action is not None:
                    if f.get('upload') and not f.get('saved'):
                        raise C.SkillError('暂存资料无法定位，请先保存副本')
                    F.locate(Path(f['path']),f['hash'],('choose','folder')[action])
                return
        path = filedialog.askopenfilename()
        if not path:
            return
        self.ensure_chat()
        item=F.material(path,self.space,self.space.partition('/')[2])
        info=F.read_material(item)
        messagebox.showinfo(Path(path).name,info['status']+' '+info.get('reason',''))
        self.chat['files'].append(item)
        D.save(self.chat_file,self.chats)

    def privacy(self):
        options = [(self.space,'当前范围')]
        if '/' in self.space:
            options.append((self.space.split('/')[0],'所属项目'))
            options.append((self.space.split('/')[1],'当前实验'))
        for file in (self.chat or {}).get('files',[]):
            options.append((file['source'][-1],Path(file['path']).name))
        for p in self.projects:
            if self.space.split('/')[0]==p.source_id():
                for kind,sid in Actions.K.containers(p):
                    options.append((p.source_id()+'/'+kind+'/'+sid,kind+' · '+sid))
        i = choose(self,'点击切换外发权限 · 默认仅本地',[label+(' · 允许远端' if self.policy.get(key) else ' · 仅本地') for key,label in options])
        if i is not None:
            key = options[i][0]
            self.policy[key] = not self.policy.get(key,False)
            self.persist()

    def ask(self):
        text = self.prompt.get('1.0','end-1c').strip()
        if not text:
            return
        if text.startswith('/') and not text.startswith('/检索 '):
            self.business()
            return
        self.ensure_chat()
        model = self.profile.get(self.cfg.get('active_model'))
        snippets = ()
        if model and text.startswith('/检索 '):
            projects = [p for p in self.projects if self.space=='global' or self.space.split('/')[0]==p.source_id()]
            snippets = Actions.fragments(projects,text[4:],self.policy,not model['local'])
        from desk_dialog import shared_reply
        project,_,eid=self.space.partition('/')
        p=next((x for x in self.projects if x.source_id()==project),None)
        reply,skipped,updated,prompt=shared_reply(
            p,eid or None,model,self.chat,text,self.policy,snippets,self.space,uuid.uuid4().hex)
        if prompt:
            import desk_planning
            if desk_planning.parse_reply(reply) is not None:
                self.chat['history'][-1]['content']='规划尚未提交，请在工作台助手中核对预览。'

        D.save(self.chat_file,self.chats)
        self.prompt.delete('1.0','end')
        self.refresh_chat()
        if skipped:
            self.status.configure(text=f'已省略 {skipped} 项受限资料')

    def business(self):
        text=self.prompt.get('1.0','end-1c').strip()
        if not text:
            messagebox.showinfo('业务指令','在输入框填写 /查询 关键词、/记录 目的、/导出 实验号、/删除 实验号、/库存 JSON 清单，或“明天下午创建实验计划 名称”。其他界面命令可通过顶栏命令面板执行。')
            return
        p=next((x for x in self.projects if x.source_id()==self.space.split('/')[0]),None) or self.project_for_new()
        if not p:
            return
        model=self.profile.get(self.cfg.get('active_model'))
        if text.startswith('/检索 ') or (not text.startswith('/') and model and model.get('enabled')):
            return self.ask()
        name,arg=Actions.parse(text)
        intent=Actions.plan(p,name,arg)
        mode=self.mode.get()
        requires=mode!='自主' or name in ('记录','库存','删除')
        confirmed=requires and review(self,'助手 · 核对范围与实际变化',C.json_text(intent))
        token=Actions.K.digest(intent) if (not requires or confirmed) else None
        result=Actions.run(self.home,p,intent,token,confirmed,mode)
        self.prompt.delete('1.0','end')
        self.refresh()
        messagebox.showinfo('助手操作回执',C.json_text(result))

    def accept_answer(self):
        if not self.chat or not self.chat['history']:
            return
        text = self.chat['history'][-1]['content']
        i = choose(self,'接受回答为未确认草稿',['新实验 · 参考方案','新模板 · 方法正文'])
        if i is None:
            return
        p = next((p for p in self.projects if p.source_id()==self.space.split('/')[0]),None) or self.project_for_new()
        if p and i==0:
            self.edit(p,E.fresh(p,reference=[text]))
        elif p:
            self.template_dialog(p,'assistant',candidate=dict(name='',method=text,review={'issues':[]}))
