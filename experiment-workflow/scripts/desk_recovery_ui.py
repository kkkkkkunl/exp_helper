"""Recovery UI. Always restore snapshots into a separate directory."""
from pathlib import Path
from datetime import date
import difflib
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox
import uuid
import desk_workspace as D
import desk_backup as B
import desk_records as E
import _common as C
from desk_editor import choose,review


class Recovery:
    def backup_menu(self):
        i = choose(self,'备份与恢复',['手动完整备份','设置每日备份','关闭定时备份','快照恢复预演','回收站','回退项目状态迁移'])
        if i is None:
            return
        if i in (0,1):
            path = filedialog.askdirectory(title='独立备份目录')
            if not path:
                return
            if i==1:
                days = simpledialog.askinteger('保留策略','保留天数（至少保留一个有效版本）',minvalue=1,initialvalue=30)
                if days:
                    self.cfg['backup']=dict(folder=path,days=days,projects=[p.source_id() for p in self.selected()])
                    self.persist()
                return
            dest,m = B.snapshot(self.selected(),path,home=self.home)
            messagebox.showinfo('快照有缺件' if m['missing'] else '已核验快照',str(dest)+'\n'+'\n'.join(m['missing']))
        elif i==2:
            self.cfg.pop('backup',None)
            self.persist()
        elif i==3:
            path = filedialog.askopenfilename(filetypes=[('快照','*.zip')])
            if path and review(self,'恢复到独立副本 · 不改动现有项目与共享余额',C.json_text(B.restore_preview(path,self.projects))):
                folder = filedialog.askdirectory(title='选择恢复副本的上级目录')
                if folder:
                    target = B.restore_copy(path,Path(folder)/('恢复-'+uuid.uuid4().hex[:8]))
                    messagebox.showinfo('已校验副本，请复核外部路径与关联',str(target))
        elif i==4:
            p = self.project_for_new()
            if not p:
                return
            ids = [f.name for f in (p.state/'trash').glob('*') if f.is_dir()]
            j = choose(self,'选择恢复记录',ids)
            if j is not None and messagebox.askyesno('恢复记录','恢复至 '+str(p.experiment_dir(ids[j]))+'，不重放库存？'):
                B.recycle(p,ids[j],True)
                self.refresh()
        elif i==5:
            p = self.project_for_new()
            folder = filedialog.askdirectory(initialdir=self.home/'migration',title='选择迁移备份')
            if p and folder and review(self,'回退未修改的迁移状态',C.json_text(D.read(Path(folder)/'manifest.json'))):
                D.rollback(p,Path(folder))
                self.refresh()

    def daily(self):
        try:
            settings = self.cfg.get('backup')
            day = date.today().isoformat()
            if settings and settings.get('last')!=day:
                projects = [p for p in self.projects if p.source_id() in settings['projects']]
                if len(projects)!=len(settings['projects']):
                    raise C.SkillError('定时备份缺少已登记项目')
                dest,m = B.snapshot(projects,settings['folder'],home=self.home)
                if m['missing']:
                    raise C.SkillError('快照缺件，请核对 '+str(dest))
                B.prune(settings['folder'],projects,settings['days'])
                settings['last']=day
                self.persist()
        except Exception as exc:
            self.status.configure(text='定时备份未完成 '+str(exc))
        finally:
            self.daily_timer = self.after(3600000,self.daily)

    def history(self):
        frame = self.nametowidget(self.tabs.select())
        if not hasattr(frame,'session') or not frame.session.get('experiment'):
            raise C.SkillError('请先打开正式记录')
        p,eid = frame.project,frame.session['experiment']
        entries = D.W.peek_state(p,eid)['record_history']
        i = choose(self,'选择历史记录',[x['modified_at'] for x in entries])
        if i is not None:
            text = B.historical_text(p,eid,entries[i])
            delta = difflib.unified_diff(frame.reader.get('1.0','end-1c').splitlines(True),text.splitlines(True))
            if review(self,'历史内容仅恢复到编辑草稿 · 请复核库存和附件',''.join(delta)):
                frame.reader.replace('1.0','end-1c',text)
                self.checkpoint(frame)

    def trash_record(self):
        frame = self.nametowidget(self.tabs.select())
        if not hasattr(frame,'session') or not frame.session.get('experiment'):
            raise C.SkillError('请先打开正式记录')
        p,eid = frame.project,frame.session['experiment']
        self.checkpoint(frame)
        if messagebox.askyesno('移至项目回收站',str(p.experiment_dir(eid))+'\n库存和历史保留。'):
            B.recycle(p,eid)
            self.close_tab()
            self.refresh()
