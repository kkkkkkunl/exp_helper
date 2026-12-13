"""Paired method / layout editor. Project skills are strictly read-only."""
import difflib
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox

import _common as C
import desk_records as E
import desk_workspace as D
from desk_editor import choose, review
import skill_store
import template_publish as P
import template_review as R


def versions(p,name):
    D.guard(p)
    current = E.T.select(p,name)
    found = {current['version']:current}
    folder = p.root/'templates'/C.sha256_text(name)
    for manifest in folder.rglob('pair.json'):
        if manifest.is_symlink() or not manifest.resolve().is_relative_to(folder.resolve()):
            continue
        entry = D.read(manifest)
        if entry.get('name')==name:
            v = str(entry['version'])
            found[v] = E.T.select(p,name,v)
    return found


def skills(p):
    index = skill_store.read_index(p)['skills']
    bindings = {}
    for tpl in p.cfg.get('method_templates',[]):
        names = tpl.get('experiment_skill') or []
        for name in names if isinstance(names,list) else [names]:
            bindings.setdefault(name,[]).append(tpl['name'])
    for key in ('analysis_map','experiment_skill_map'):
        for rule in p.cfg.get(key,[]):
            if rule.get('skill'):
                bindings.setdefault(rule['skill'],[]).append(str(rule.get('experiment_type',rule.get('match'))))
    for name in sorted(set(index)|set(bindings)):
        try:
            item = skill_store.resolve(p,name)
            files = []
            if item.get('skill_path'):
                root = Path(item['skill_path']).parent.resolve()
                files = [str(f) for f in root.rglob('*') if f.is_file() and not f.is_symlink()
                         and f.resolve().is_relative_to(root) and '__pycache__' not in f.parts]
            yield dict(name=name,bindings=bindings.get(name,[]),files=files,**item)
        except (C.SkillError,KeyError,OSError,TypeError) as exc:
            yield dict(name=name,available=False,message=str(exc),files=[],bindings=bindings.get(name,[]))


def preview(p,candidate):
    D.guard(p)
    staged = P.validate_content(candidate,require_catalog=True)
    return R.preview(p.root,candidate,staged)


def publish(p,candidate,report):
    if preview(p,candidate)!=report or report['blockers']:
        raise C.SkillError('审阅内容已变化或存在阻断项')
    approved = dict(candidate,review=dict(candidate['review'],confirmation={
        'candidate_hash':report['candidate_hash'],'accepted':[x['id'] for x in report['confirmable']]}))
    return P.publish(p.root,approved,require_catalog=True,require_review=True)


class Templates:
    def local_skills(self,p):
        rows = list(skills(p))
        i = choose(self,'本地 Skill · 只读',[r['name']+'   '+('可用' if r['available'] else '缺失或索引过期') for r in rows])
        if i is None:
            return
        item = rows[i]
        win = tk.Toplevel(self)
        win.title(item['name']+' · 只读')
        viewer = tk.Text(win,width=90,height=33,wrap='word')
        def display(s):
            viewer.configure(state='normal')
            viewer.delete('1.0','end')
            viewer.insert('1.0',s)
            viewer.configure(state='disabled')
        choices = ttk.Combobox(win,values=['用途 · 版本 · 路径 · 绑定',*item['files']],state='readonly')
        choices.pack(fill='x')
        choices.current(0)
        choices.bind('<<ComboboxSelected>>',lambda e:display(C.json_text(item) if choices.current()==0 else
                    Path(choices.get()).read_text(encoding='utf-8',errors='replace')))
        viewer.pack(fill='both',expand=True)
        display(C.json_text(item))

    def templates_page(self):
        for p in self.selected():
            bar = ttk.Frame(self.page)
            bar.pack(fill='x')
            ttk.Label(bar,text=p.name+' · '+str(p.root)).pack(side='left')
            for label,source in [('新建','new'),('导入','import'),('草稿','draft')]:
                ttk.Button(bar,text=label,command=lambda p=p,s=source:self.template_dialog(p,s)).pack(side='right')
            for entry in p.cfg.get('method_templates',[]):
                name = entry['name']
                ttk.Button(self.page,text=name+'   ·   '+str(entry.get('version',''))+'    版本与差异',
                           command=lambda p=p,n=name:self.template_dialog(p,'existing',n)).pack(anchor='w',pady=3)

    def template_dialog(self,p,source,name=None,candidate=None):
        D.guard(p)
        prior = {}
        if source=='existing':
            options = versions(p,name)
            i = choose(self,'选择版本',list(options))
            if i is None:
                return
            old = list(options.values())[i]
            prior = list(options.values())[0]
            candidate = dict(name=name,method=old['content'],layout=old.get('record_layout') or E.R.template_text(),
                             format=old['format'],expected_version=prior['version'],review={'issues':[]})
        if source=='draft':
            paths = [path for path in (p.state/'template-drafts').glob('*.json')
                     if D.read(path).get('kind', 'pair') == 'pair']
            i = choose(self,'待审草稿',[str(D.read(f).get('name'))+' · '+f.stem[:8] for f in paths])
            if i is None:
                return
            candidate = D.read(paths[i])
            candidate['review'] = D.read(self.home/'template-review'/D.identity(p)/paths[i].name,{'issues':[]})
        if source=='import':
            path = filedialog.askopenfilename(filetypes=[('方法或候选','*.md *.json')])
            if not path:
                return
            if path.lower().endswith('.json'):
                candidate = D.read(Path(path))
            else:
                candidate = dict(name=Path(path).stem,method=Path(path).read_text(encoding='utf-8-sig'))
        if candidate is None:
            candidate = dict(name='',method='# 实验阶段与步骤\n\n# 各步待记录项\n\n~~~json experiment-reagents\n[]\n~~~\n')
        win = tk.Toplevel(self)
        win.title('方法与空白记录 · 发布前核对来源')
        win.geometry('830x630')
        head = ttk.Frame(win)
        head.pack(fill='x')
        title = ttk.Entry(head)
        title.insert(0,candidate['name'])
        title.pack(side='left',fill='x',expand=True)
        fmt = ttk.Combobox(head,state='readonly',values=['plain','staged'])
        fmt.set(candidate.get('format','plain'))
        fmt.pack(side='right')
        tabs = ttk.Notebook(win)
        tabs.pack(fill='both',expand=True)
        fields = {}
        for key,label,initial in [('method','方法 · 章节与字段',candidate['method']),
                                  ('layout','空白表 · Markdown',candidate.get('layout') or E.R.template_text()),
                                  ('issues','来源问题 · JSON',C.json_text(candidate.get('review',{}).get('issues',[])))]:
            box = fields[key] = tk.Text(tabs,undo=True,wrap='word',padx=12,pady=10)
            tabs.add(box,text=label)
            box.insert('1.0',initial)
        def content():
            return dict(name=title.get(),format=fmt.get(),expected_version=candidate.get('expected_version'),
                        method=fields['method'].get('1.0','end-1c'),layout=fields['layout'].get('1.0','end-1c'),
                        review={'issues':json.loads(fields['issues'].get('1.0','end-1c'))})
        def save():
            data = content()
            D.guard(p)
            result = P.save_draft(p.root,data,require_review=True)
            D.save(self.home/'template-review'/D.identity(p)/Path(result['path']).name,data['review'])
            messagebox.showinfo('草稿已保存',result['publication_blocker'] or '可进入发布审阅')
        def release():
            data = content()
            report = preview(p,data)
            if report['blockers']:
                raise C.SkillError(C.json_text(report['blockers']))
            delta = ''
            for k,oldkey in [('method','content'),('layout','record_layout')]:
                delta += ''.join(difflib.unified_diff((prior.get(oldkey) or '').splitlines(True),
                                 data[k].splitlines(True),fromfile='当前 '+k,tofile='候选 '+k))
            if review(win,'逐项确认来源及差异后成对发布',C.json_text(report)+delta):
                result = publish(p,data,report)
                p.cfg = C.Project(p.root).cfg
                messagebox.showinfo('发布成功','版本 '+str(result['version']))
                win.destroy()
                self.refresh()
        for label,func in [('保存草稿',save),('比较并发布',release)]:
            ttk.Button(win,text=label,command=func).pack(side='left')
        if source=='existing':
            def use():
                self.edit(p,E.fresh(p,name,old['version']))
                win.destroy()
            ttk.Button(win,text='按选定已发布版本新建实验',command=use).pack(side='right')
