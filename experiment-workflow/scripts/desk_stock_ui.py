"""Shared inventory and location views."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, simpledialog, filedialog, messagebox
import uuid

import _common as C
import desk_stock as K
import desk_exchange as X
import desk_workspace as D
from desk_editor import choose,review


def input_fields(parent,title,fields):
    win = tk.Toplevel(parent)
    win.title(title)
    widgets,result = {},[]
    for key,(label,default) in fields.items():
        bar = ttk.Frame(win)
        bar.pack(fill='x',padx=8,pady=3)
        ttk.Label(bar,text=label,width=22).pack(side='left')
        field = widgets[key] = ttk.Entry(bar,width=44)
        field.insert(0,str(default))
        field.pack()
    def apply():
        result.append({k:v.get().strip() for k,v in widgets.items() if v.get().strip()})
        win.destroy()
    ttk.Button(win,text='继续',command=apply).pack(pady=6)
    win.grab_set()
    win.wait_window()
    return result[0] if result else None


class Stock:
    def inventory_page(self,kind):
        projects = self.selected()
        if not projects:
            ttk.Label(self.page,text='请先打开项目').pack()
            return
        p = projects[0]
        diff = K.difference(projects)
        if diff:
            text = tk.Text(self.page,wrap='word')
            text.insert('1.0','库位置不同，未合并。请切换到单个项目核对。\n'+C.json_text(diff))
            text.configure(state='disabled')
            text.pack(fill='both',expand=True)
            return
        ttk.Label(self.page,text=kind+'   ·   '+str(K.paths(p)[kind])).pack(anchor='w',padx=6)
        if (p.samples/'.desk-journal.json').exists():
            def resume():
                with K.locked(p):
                    K.recover(p)
                self.refresh()
            ttk.Button(self.page,text='库存待恢复 · 核对并续写',command=resume).pack()
            return
        if kind=='储存':
            self.storage_page(p)
            return
        bar = ttk.Frame(self.page)
        bar.pack(fill='x')
        def add(label,fn):
            ttk.Button(bar,text=label,width=0,command=fn).pack(side='left',padx=2)
        add('独立入库',lambda:self.stock_action(p,kind))
        add('库存操作',lambda:self.stock_action(p,kind,selected()))
        add('实验用量',lambda:self.actual_stock(self.project_for_new()))
        add('标准表',lambda:self.exchange(p,kind,[]))
        add('导入',lambda:self.exchange(p,kind))
        add('导出 Excel',lambda:self.exchange(p,kind,displayed))
        selector = ttk.Combobox(bar,values=['全部','在库','耗尽','未知量','低余量','临期'],state='readonly',width=7)
        selector.current(0)
        selector.pack(side='left')
        cols = ('容器','名称','资料','批次','余量','位置','状态')
        tree = ttk.Treeview(self.page,columns=cols,show='headings')
        for col in cols:
            tree.heading(col,text=col)
            tree.column(col,width=100)
        tree.pack(fill='both',expand=True)
        total = ttk.Label(self.page)
        total.pack(anchor='w')
        displayed = []
        def render(*args):
            tree.delete(*tree.get_children())
            displayed.clear()
            for (k,sid),x in K.containers(p).items():
                if k!=kind or (not K.available(x) and selector.get()!='耗尽'):
                    continue
                if self.query.get().casefold() not in (K.display_name(x,k)+C.json_text(x)).casefold():
                    continue
                flags = K.alerts(x)
                if selector.current() and selector.get() not in flags:
                    continue
                qty = '未知' if x.get('quantity') is None else str(x['quantity'])+' '+str(x.get('unit',''))
                tree.insert('','end',iid=str(len(displayed)),values=(sid,K.display_name(x,k),x.get('product',''),
                    x.get('batch',''),qty,x.get('location') or '未定位',' · '.join(flags)))
                displayed.append(x)
            total.configure(text=f'{len(displayed)} 个容器   ·   按单位汇总 '+str(K.totals(displayed)))
        def selected():
            if not tree.selection():
                raise C.SkillError('请先选择容器')
            return displayed[int(tree.selection()[0])]
        tree.bind('<Double-1>',lambda e:self.stock_detail(p,kind,selected()))
        selector.bind('<<ComboboxSelected>>',render)
        render()

    def stock_detail(self,p,kind,obj):
        win = tk.Toplevel(self)
        win.title(kind+' · '+obj['id'])
        text = tk.Text(win,wrap='word')
        downstream = [key for key,x in K.containers(p).items() if obj['id'] in x.get('sources',[])]
        text.insert('1.0','下游 '+str(downstream)+'\n'+C.json_text(obj))
        text.configure(state='disabled')
        text.pack(fill='both',expand=True)
        for event in obj.get('history',[]):
            if event.get('experiment'):
                def open_link(h=event):
                    for project in self.projects:
                        if project.source_id()==h.get('project'):
                            for row in D.records(project):
                                if row['eid']==h['experiment']:
                                    self.open_record(row)
                                    win.destroy()
                                    return
                    raise C.SkillError('原项目或记录未接入，未按同名匹配')
                ttk.Button(win,text=event['experiment'],command=open_link).pack()

    def post_stock(self,p,lines,eid=None):
        plan = K.preview(p,uuid.uuid4().hex,lines,eid)
        if review(self,'核对容器、单位及前后余额',C.json_text(plan)):
            receipt = K.commit(p,plan,plan['hash'])
            if eid and messagebox.askyesno('本轮库存核查','本轮所有实际用量是否均已核对？'):
                K.confirm_review(p,eid,receipt['order'])
            messagebox.showinfo('库存已提交',receipt['order'])
            self.refresh()

    def stock_action(self,p,kind,obj=None):
        op = '入库'
        if obj:
            i = choose(self,'独立库存单',K.OPS[1:-1])
            if i is None:
                return
            op = K.OPS[i+1]
        fields = {}
        if not obj:
            fields.update(id=('容器编号',''),product=('资料编号',''),batch=('批次',''),name=('名称',''),
                          unit=('单位',''),low_threshold=('预警量',''),expiry=('有效期 YYYY-MM-DD',''))
        if op not in ('报废','转移'):
            fields['quantity']=('数量','')
        if op in ('转移','入库'):
            fields['location']=('位置描述','')
        if op=='分装':
            fields['child']=('新容器编号','')
        if not obj:
            fields['details']=('资料详情 JSON','{}')
        fields['note']=('说明','')
        values = input_fields(self,kind+' · '+op,fields)
        if values is None:
            return
        for k in ('quantity','low_threshold'):
            if k in values:
                values[k]=float(values[k])
        if obj:
            values.update(id=obj['id'],unit=obj['unit'])
        else:
            values['details']=json.loads(values.get('details','{}'))
        self.post_stock(p,[dict(values,kind=kind,op=op)])

    def actual_stock(self,p):
        if not p:
            return
        records = [r for r in D.records(p) if not r['readonly']]
        i = choose(self,'选择正式实验',[r['eid']+' '+r['title'] for r in records])
        if i is None:
            return
        lines = []
        while True:
            options = [(key,x) for key,x in K.containers(p).items() if K.available(x)]
            j = choose(self,'实际取用容器',[k+' '+sid+' '+str(x.get('quantity'))+' '+str(x.get('unit')) for (k,sid),x in options])
            if j is None:
                return
            (k,sid),x = options[j]
            values = input_fields(self,'实际量或已记账单号（二选一）',dict(quantity=('实际取用量 '+str(x['unit']),''),order=('已有独立单号',''),event_id=('事件号',uuid.uuid4().hex)))
            if not values:
                return
            if bool(values.get('order'))==bool(values.get('quantity')):
                raise C.SkillError('实际量和已记账单号只能填写一项')
            op = '关联' if values.get('order') else '取用'
            if op=='取用':
                values['quantity']=float(values['quantity'])
            lines.append(dict(values,op=op,kind=k,id=sid,unit=x['unit'],actual=True))
            if not messagebox.askyesno('清单','继续添加其他容器？'):
                break
        self.post_stock(p,lines,records[i]['eid'])

    def exchange(self,p,kind,objs=None):
        if objs is not None:
            path = filedialog.asksaveasfilename(defaultextension='.xlsx')
            if path:
                X.export(path,objs)
            return
        path = filedialog.askopenfilename(filetypes=[('表格','*.xlsx *.csv')])
        if not path:
            return
        rows = X.read(path)
        mapping = input_fields(self,'源列名 · '+', '.join(rows[0]),{k:(v,v) for k,v in X.FIELDS.items()})
        if mapping is None:
            return
        lines,errors,duplicates = X.validate(p,kind,rows,mapping)
        if errors:
            raise C.SkillError('\n'.join(errors))
        if duplicates:
            messagebox.showinfo('已跳过相同记录',str(duplicates))
        if lines:
            self.post_stock(p,lines)

    def storage_page(self,p):
        grid = K.boxes(p)
        rows = K.containers(p)
        used = K.occupied(rows)
        def size():
            fields = input_fields(self,'新增或调整盒规格',dict(box=('盒编号',''),fridge=('冰箱',''),level=('层',''),rack=('架',''),rows=('行数','8'),cols=('列数','12')))
            if fields:
                fields.update(rows=int(fields['rows']),cols=int(fields['cols']))
                K.resize(p,**fields)
                self.refresh()
        ttk.Button(self.page,text='新增 / 调整盒规格',command=size).pack(anchor='w')
        picker = ttk.Combobox(self.page,values=list(grid),state='readonly')
        picker.pack(anchor='w')
        body = ttk.Frame(self.page)
        body.pack(fill='both',expand=True)
        def click(slot):
            if slot in used:
                k,sid = used[slot]
                self.stock_detail(p,k,rows[k,sid])
                return
            options = list(rows)
            i = choose(self,'移动到 '+str(slot),[k+' '+sid+' '+str(rows[k,sid].get('location') or '未定位') for k,sid in options])
            if i is not None:
                k,sid = options[i]
                self.post_stock(p,[dict(kind=k,id=sid,op='转移',slot=list(slot))])
        def render(*args):
            for widget in body.winfo_children():
                widget.destroy()
            box = picker.get()
            info = grid[box]
            ttk.Label(body,text=' / '.join(info[k] for k in ('fridge','level','rack'))).grid(row=0,column=0,columnspan=info['cols'])
            for r in range(1,info['rows']+1):
                for c in range(1,info['cols']+1):
                    slot = (box,r,c)
                    label = used[slot][1] if slot in used else f'{r},{c} 空'
                    ttk.Button(body,text=label,width=8,command=lambda s=slot:click(s)).grid(row=r,column=c-1)
        picker.bind('<<ComboboxSelected>>',render)
        if grid:
            picker.current(0)
            render()
