"""Day/week/month native planner."""
from datetime import date,datetime,timedelta
from tkinter import ttk, simpledialog, messagebox
import tkinter as tk
import desk_calendar as A
import desk_workspace as D
import desk_steps as S
import calendar_bridge as B
import _common as C
from desk_editor import choose


class Planner:
    def calendar_setup(self,p):
        if not p:
            return
        result = choose(self,'选择日历 · '+p.name,['仅本地','Google Calendar','Outlook','其他插件 / MCP'])
        if result==0:
            with C.FileLock(p.state/'workflow.lock'):
                D.guard(p)
                B.configure(p,'local','',[],p.cfg.get('timezone','Asia/Shanghai'))
        elif result is not None:
            messagebox.showinfo('宿主连接', '在宿主中连接所选日历插件或 MCP，选择目标日历并验证创建、读取、查找与更新权限。连接前日程保留本地。')

    def agenda(self):
        projects = self.selected()
        if not projects:
            ttk.Label(self.page,text='请先打开项目').pack()
            return
        zone = projects[0].cfg.get('timezone','Asia/Shanghai')
        today = datetime.now(B.tz(zone)).date()
        day = self.day = getattr(self,'day',today)
        mode = self.mode = getattr(self,'mode','周')
        days = A.window(day,mode)
        bar = ttk.Frame(self.page)
        bar.pack(fill='x')
        def action(text,fn):
            ttk.Button(bar,text=text,width=0,command=fn).pack(side='left',padx=2,pady=5)
        def show(target,view):
            self.day,self.mode = target,view
            self.navigate('日历')
        def advance(n):
            if mode=='月':
                target = day.replace(day=1)+timedelta(days=32 if n>0 else -1)
                target = target.replace(day=1)
            else:
                target = day+timedelta(days=len(days)*n)
            show(target,mode)
        action('‹',lambda:advance(-1))
        action('今天',lambda:show(today,mode))
        action('›',lambda:advance(1))
        for label in ('日','周','月'):
            action(label,lambda m=label:show(day,m))
        action('新建事项',lambda:self.schedule(day))
        action('日历连接',lambda:self.calendar_setup(self.project_for_new()) if projects else None)
        action('待办排期',self.schedule_followup)
        ttk.Label(self.page,text=f"{day}  ·  {mode}视图  ·  各项目当地时间   点击空白新建，拖动事项改期").pack(anchor='w',padx=8)
        grid = ttk.Frame(self.page)
        grid.pack(fill='both',expand=True)
        cells = {}
        cols = min(7,len(days))
        for i,d in enumerate(days):
            grid.columnconfigure(i%cols,weight=1,uniform='dates')
            grid.rowconfigure(i//cols,weight=1,uniform='weeks')
            cell = cells[d] = ttk.Frame(grid,relief='ridge',borderwidth=1)
            cell.grid(row=i//cols,column=i%cols,sticky='nsew',padx=1,pady=1)
            cell.grid_propagate(False)
            cell.pack_propagate(False)
            ttk.Button(cell,text=d.strftime('%m/%d')+' 周'+'一二三四五六日'[d.weekday()],
                       command=lambda d=d:show(d,'日')).pack(fill='x')
            cell.bind('<Button-1>',lambda e,d=d:self.schedule(d))
        def drop(e,p,item,origin):
            for d,cell in cells.items():
                if (0<=e.x_root-cell.winfo_rootx()<cell.winfo_width() and
                        0<=e.y_root-cell.winfo_rooty()<cell.winfo_height()):
                    if d==origin:
                        self.details(p,item)
                    else:
                        A.move(p,item,date.fromisoformat(item['date'])+(d-origin))
                        self.navigate('日历')
                    break
        for p in projects:
            view = S.public(p,list(D.records(p)))
            labels = {e['id']:e.get('status_label','') for e in view['events']}
            for item in sorted(A.items(p).values(),key=lambda x:x.get('time') or ('00' if x.get('period')=='上午' else '12')):
                if item.get('cancelled'):
                    continue
                start = date.fromisoformat(item['date'])
                end = (datetime.fromisoformat(item['end'])-timedelta(seconds=1)).date() if 'end' in item else start
                for d in days:
                    if not start<=d<=end:
                        continue
                    when = item.get('period') or item['time']+'–'+item['end'][-5:]
                    group = [t for t in view['tasks'] if S.related(t,dict(item,eid=item.get('experiment')))]
                    progress = ''
                    if group:
                        n = sum(bool(t.get('done')) for t in group)
                        progress = f' {n}/{len(group)} ({100*n/len(group):.1f}%)'
                    caption = item['title']+progress+' '+labels.get(item['id'],'')
                    label = tk.Label(cells[d],text=when+'  '+p.name+'\n'+caption,anchor='w',justify='left',
                                     bg='#d4e9e4' if item['kind']=='实验计划' else '#e2e8fa',fg='#1b3940',cursor='hand2')
                    label.pack(fill='x',padx=2,pady=2)
                    label.bind('<ButtonRelease-1>',lambda e,p=p,x=item,d=d:drop(e,p,x,d))

    def schedule_followup(self):
        options = [(p,r,t) for p in self.selected() for r in D.records(p) for t in r['todo'] if not t.get('completed')]
        i = choose(self,'选择阶段',[p.name+' '+r['eid']+' '+t['title'] for p,r,t in options])
        if i is None:
            return
        p,r,t = options[i]
        key = C.sha256_text(r['eid']+'/'+t['id'])
        self.schedule(self.day,p,A.items(p).get(key),r['eid'],t)

    def schedule(self,day,p=None,item=None,eid=None,stage=None):
        p = p or self.project_for_new()
        if not p:
            return
        old = item or {}
        title = simpledialog.askstring('事项','标题',initialvalue=old.get('title') or (stage or {}).get('title',''))
        if not title:
            return
        kind = old.get('kind') or ('实验计划' if stage else None)
        if not kind:
            index = choose(self,'类型',A.KINDS)
            if index is None:
                return
            kind = A.KINDS[index]
        value = simpledialog.askstring('项目当地日期','YYYY-MM-DD',initialvalue=old.get('date',str(day)))
        if not value:
            return
        index = choose(self,'时间精度',['上午','下午','具体时刻'])
        if index is None:
            return
        slot = {'date':value}
        if index<2:
            slot['period'] = A.PERIODS[index]
        else:
            slot['time'] = simpledialog.askstring('开始','HH:MM',initialvalue=old.get('time',''))
            slot['end'] = simpledialog.askstring('结束','HH:MM、YYYY-MM-DDTHH:MM 或时长（整数分钟）',initialvalue=old.get('end',''))
            if not slot['time'] or not slot['end']:
                return
            if slot['end'].isdigit():
                slot['minutes']=int(slot.pop('end'))
        A.put(p,title,kind,slot,item,eid,(stage or {}).get('id'))
        self.day = date.fromisoformat(value)
        self.refresh()

    def details(self,p,item):
        choices = ['编辑排期','取消日程']
        if item['kind']=='实验计划':
            choices.append('继续原记录' if item.get('experiment') else '开始草稿')
        i = choose(self,item['title']+' · '+item['kind']+' · '+A.sync_status(p,item),choices)
        if i==0:
            self.schedule(self.day,p,item)
        elif i==1 and messagebox.askyesno('取消日程','保留所有实验记录，仅取消此日程？'):
            A.cancel(p,item)
            self.refresh()
        elif i==2:
            if item.get('experiment'):
                row = next(r for r in D.records(p) if r['eid']==item['experiment'])
                if item.get('stage'):
                    messagebox.showinfo('阶段进度',C.json_text(next(x for x in row['todo'] if x['id']==item['stage'])))
                self.open_record(row)
            else:
                self.edit(p,A.start(p,item,self.home))
