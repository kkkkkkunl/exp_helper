"""Single-tab and filtered-list export commands."""
from pathlib import Path
import os
from tkinter import filedialog, messagebox, simpledialog
import desk_workspace as D
import desk_export as X
import desk_backup as B
from desk_editor import choose,review
from desk_stock_ui import input_fields
import _common as C


class Delivery:
    def export_view(self):
        row = self.documents.get(self.tabs.select())
        if row and not row.get('eid'):
            raise C.SkillError('请先正式保存')
        rows = [row] if row else D.search(self.db,self.query.get(),**self.filters)
        if not rows:
            raise C.SkillError('没有匹配的正式记录')
        records = [(next(p for p in self.projects if str(p.root)==r['root']),r) for r in rows]
        formats = ['md','xlsx','docx','pdf','pptx','资料','记录包']
        i = choose(self,'导出范围 · 当前标签或筛选列表',['Markdown','Excel','Word','A4 PDF 预览与打印','可编辑 PPT','实验资料包','记录包'])
        if i is None:
            return
        fmt = formats[i]
        dest = filedialog.askdirectory(title='输出目录')
        if not dest:
            return
        if not review(self,'只导出下列已保存记录','\n'.join(str(p.root)+' / '+r['eid'] for p,r in records)):
            return
        if fmt in ('资料','记录包'):
            projects = list(dict.fromkeys(p for p,r in records))
            path,m = B.snapshot(projects,dest,'实验资料' if fmt=='资料' else '记录',
                                [(p.source_id(),r['eid']) for p,r in records])
        elif fmt=='pptx':
            m = dict(missing=[])
            path = Path(dest)
            for p,r in records:
                versions = list(X.versions(p,r['eid']))
                j = choose(self,r['eid']+' · 指定结果版本',[title+' · v'+str(v['version']) for title,folder,v in versions])
                if j is None:
                    return
                result = versions[j]
                output = path/(p.source_id()[:10]+'-'+r['eid']+'-'+result[1].name+'-v'+str(result[2]['version'])+'.pptx')
                if output.exists():
                    raise C.SkillError('输出已存在 '+str(output))
                X.deck(p,r,result,output)
        else:
            settings = {}
            if fmt in ('docx','pdf'):
                settings = input_fields(self,'A4 连续排版',dict(header=('页眉',''),footer=('页脚','')))
                if settings is None:
                    return
                settings['signature']=messagebox.askyesno('打印','添加签字栏？')
            settings['hide']=messagebox.askyesno('隐私','隐藏内部属性与路径？')
            path,m = X.delivery(records,dest,fmt,**settings)
            if fmt=='pdf':
                os.startfile(str(path/'实验记录.pdf'))
        messagebox.showinfo('存在缺件' if m['missing'] else '导出完成',str(path)+'\n'+'\n'.join(m['missing']))
