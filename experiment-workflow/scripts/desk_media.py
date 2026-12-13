"""Native file drop, clipboard and non-destructive gallery."""
import ctypes as ct
from pathlib import Path
import os
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog
import _common as C
import desk_files as F
import desk_exchange as X
import desk_workspace as D
from desk_editor import choose
from desk_stock_ui import input_fields


def file_names(handle):
    query = ct.windll.shell32.DragQueryFileW
    query.argtypes = [ct.c_void_p,ct.c_uint,ct.c_wchar_p,ct.c_uint]
    query.restype = ct.c_uint
    names = []
    for i in range(query(handle,0xffffffff,None,0)):
        n = query(handle,i,None,0)+1
        buf = ct.create_unicode_buffer(n)
        query(handle,i,buf,n)
        names.append(buf.value)
    return names


def enable_drop(widget,callback):
    if os.name!='nt':
        return
    user = ct.windll.user32
    shell = ct.windll.shell32
    hwnd = ct.c_void_p(widget.winfo_id())
    subtype = ct.WINFUNCTYPE(ct.c_ssize_t,ct.c_void_p,ct.c_uint,ct.c_size_t,ct.c_ssize_t,ct.c_size_t,ct.c_size_t)
    controls = ct.windll.comctl32
    controls.DefSubclassProc.restype = ct.c_ssize_t
    controls.DefSubclassProc.argtypes = subtype._argtypes_[:4]
    @subtype
    def receive(h,msg,w,l,ident,ref):
        if msg==0x233:
            try:
                names = file_names(w)
                widget.after_idle(lambda:callback(names))
            finally:
                shell.DragFinish(ct.c_void_p(w))
            return 0
        if msg==0x82:
            controls.RemoveWindowSubclass(hwnd,receive,1)
        return controls.DefSubclassProc(h,msg,w,l)
    if controls.SetWindowSubclass(hwnd,receive,1,0):
        shell.DragAcceptFiles(hwnd,True)
    def paste(event):
        if not user.IsClipboardFormatAvailable(15) or not user.OpenClipboard(hwnd):
            return
        try:
            user.GetClipboardData.restype = ct.c_void_p
            paths = file_names(user.GetClipboardData(15))
        finally:
            user.CloseClipboard()
        callback(paths)
        return 'break'
    widget.bind('<Control-v>',paste)
    return receive


class Media:
    def add_files(self,frame,paths):
        files = frame.session.setdefault('files',[])
        for path in paths:
            files.append(F.stage(path,self.cfg.get('transfer','移动')))
        self.checkpoint(frame)
        frame.note.configure(text='确认后处理 · '+'  '.join(x['mode']+' '+Path(x['source']).name for x in files))

    def attachments(self,frame):
        s,p = frame.session,frame.project
        eid = s['experiment']
        rows = D.read(F.index(p,eid),{}) if eid else {}
        files = s.get('files',[])
        actions = ['添加文件 · 支持拖入或粘贴文件','默认方式 · '+self.cfg.get('transfer','移动'),'图片画廊 / 并排']
        pending = ['待'+f['mode']+' · '+f['source'] for f in files]
        listed = [f.get('title',Path(f['source']).name)+' · '+f.get('sample','') for f in rows.values()]
        i = choose(self,'附件',actions+pending+listed)
        if i is None:
            return
        if i==0:
            self.add_files(frame,filedialog.askopenfilenames())
        elif i==1:
            mode = choose(self,'默认导入方式',F.MODES)
            if mode is not None:
                self.cfg['transfer']=F.MODES[mode]
                self.persist()
        elif i==2:
            pictures = [F.file_path(p,eid,f) for f in rows.values() if Path(f['source']).suffix.lower() in ('.png','.gif','.ppm','.pgm','.jpg','.jpeg','.bmp','.tiff')]
            self.gallery(pictures)
        elif i<3+len(files):
            mode = choose(self,'此文件的处理方式',[*F.MODES,'从草稿移除'])
            if mode==3:
                files.pop(i-3)
            elif mode is not None:
                files[i-3]['mode']=F.MODES[mode]
            self.checkpoint(frame)
        else:
            item = list(rows.values())[i-3-len(files)]
            path = F.file_path(p,eid,item)
            action = choose(self,str(path),['预览','系统打开','定位目录','编辑说明','重连引用'])
            if action is None:
                return
            if action==4:
                replacement = filedialog.askopenfilename()
                if replacement:
                    F.annotate(p,eid,item['id'],dict(source=replacement))
                return
            if action==3:
                values = input_fields(self,'说明',dict(title=('标题',item.get('title','')),
                    description=('说明',item.get('description','')),sample=('样本',item.get('sample',''))))
                if values:
                    F.annotate(p,eid,item['id'],values)
                return
            if not F.verified(path,item):
                raise C.SkillError('附件不可用或内容变化，请核对')
            if action==0 and path.suffix.lower() in ('.png','.gif','.ppm','.pgm','.jpg','.jpeg','.bmp','.tiff'):
                self.gallery([path])
            elif action==0 and path.suffix.lower() in ('.xlsx','.csv'):
                win = tk.Toplevel(self)
                box = tk.Text(win,wrap='none')
                box.insert('1.0','\n'.join('\t'.join(row) for row in X.read(path)))
                box.configure(state='disabled')
                box.pack(fill='both',expand=True)
            else:
                os.startfile(str(path.parent if action==2 else path))

    def gallery(self,images):
        i = choose(self,'选择图片',[p.name for p in images])
        if i is None:
            return
        win = tk.Toplevel(self)
        win.geometry('880x600')
        win.title(images[i].name)
        bar = ttk.Frame(win)
        bar.pack(fill='x')
        body = ttk.Frame(win)
        body.pack(fill='both',expand=True)
        def render(index,zoom=1,compare=False):
            for child in (*body.winfo_children(),*bar.winfo_children()):
                child.destroy()
            for title,fn in [('上一张',lambda:render((index-1)%len(images))),('下一张',lambda:render((index+1)%len(images))),
                        ('并排',lambda:render(index,zoom,not compare)),('放大',lambda:render(index,min(zoom+1,3),compare)),
                        ('缩小',lambda:render(index,max(-4,zoom-1),compare)),('全屏',lambda:win.attributes('-fullscreen',True))]:
                ttk.Button(bar,text=title,command=fn).pack(side='left')
            for n in range(2 if compare else 1):
                path = images[(index+n)%len(images)]
                if path.suffix.lower() in ('.jpg','.jpeg','.bmp','.tiff'):
                    import desk_pdf
                    image = tk.PhotoImage(data=desk_pdf.thumbnail(path))
                else:
                    image = tk.PhotoImage(file=str(path))
                view = image.zoom(zoom) if zoom>0 else image.subsample(2-zoom)
                label = ttk.Label(body,image=view,text=path.name,compound='top')
                label.image=view
                label.pack(side='left',expand=True,fill='both')
        win.bind('<Escape>',lambda e:win.attributes('-fullscreen',False))
        render(i)
