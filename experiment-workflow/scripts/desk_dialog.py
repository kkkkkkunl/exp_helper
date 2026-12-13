"""Authenticated chat adapter. Keep credentials and business authorizations server-side."""
from pathlib import Path
import uuid
import re
import json

import _common as C
import desk_assistant as AI
import desk_commands as commands
import desk_workspace as D
import desk_files as F
import base64


def pick_file():
    import tkinter as tk
    from tkinter import filedialog
    root=tk.Tk()
    root.withdraw()
    try:
        return filedialog.askopenfilename(parent=root,title='选择助手资料（默认仅本地）')
    finally:
        root.destroy()


def incoming(home,a,space,eid):
    if 'data' not in a:
        path=pick_file()
        return F.material(path,space,eid) if path else None
    name=a['name']
    if (not name or Path(name).name!=name or name in ('.','..') or Path(name).is_reserved()
            or re.search(r'[<>:"/\\|?*\x00-\x1f]|[. ]$',name)):
        raise C.SkillError('无法保留原文件名，请用本机选择')
    raw=base64.b64decode(a['data'],validate=True)
    if len(raw)>F.LIMIT:
        raise C.SkillError('文件过大，请用本机选择')
    folder=home/'chat-uploads'/uuid.uuid4().hex
    folder.mkdir(parents=True)
    path=folder/name
    with path.open('xb') as stream:
        stream.write(raw)
    return F.material(path,space,eid,True)


def details(f):
    try:
        info=F.read_material(f)
    except (C.SkillError,OSError):
        info=dict(status='无法解析',reason='原件缺失或变化，请重新选择',content='')
    return dict(info,id=f.get('id',''),name=Path(f['path']).name,target=f.get('target',''),
                mode=f.get('mode','移动'),upload=f.get('upload',True),saved=f.get('saved',False),
                digest=f['hash'],error=f.get('error',''),pending=f.get('pending',False))


def dispatch(desk, a):
    p = desk.project(a['project']) if a.get('project') else None
    eid = a.get('eid')
    if eid and (not p or not (p.experiment_dir(C.safe_id(eid))/C.RECORD_NAME).is_file()):
        raise C.SkillError('实验归属不可用')
    space = AI.scope(p,eid)
    layout = desk.home/'layout.json'
    cfg = D.read(layout,{})
    models = cfg.setdefault('models',{})
    policy = cfg.setdefault('external',{})
    active = cfg.setdefault('sessions',{})
    file = AI.conversation(desk.home,space)
    chats = D.read(file,{})
    uid = active.get(space)
    chat = chats.get(uid)
    model = models.get(cfg.get('active_model'))
    op = a.get('action','show')
    if op!='show' and a.get('session')!=uid:
        raise C.SkillError('会话已切换，请重新打开助手')
    if chat and chat['scope']!=space:
        raise C.SkillError('会话来源不一致')
    for i,f in enumerate((chat or {}).get('files',[])):
        if 'id' not in f:
            # Legacy path entries have no native picker proof. Keep them copy-only.
            f.update(id=uuid.uuid5(uuid.NAMESPACE_URL,f"{uid}/{i}/{f['hash']}").hex,
                     target=eid or '',mode='复制',upload=True)
            if Path(f['path']).is_file():
                f['identity']=F.source_identity(Path(f['path']))
    def sources():
        labels = {space:'当前范围'}
        if eid:
            labels.update({p.source_id():'所属项目',eid:'实验 '+eid})
        for f in (chat or {}).get('files',[]):
            labels[f['source'][-1]]=Path(f['path']).name
            if p and f.get('target'):
                labels[f['target']]='目标实验 '+f['target']
                labels.setdefault(AI.scope(p,f['target']),'目标会话 '+f['target'])
        return labels

    def planning(data):
        if not p:
            raise C.SkillError('请先选择项目或实验，原消息尚未提交')
        D.guard(p)
        import desk_planning
        return desk_planning.handle(desk,p,eid,space,data,cfg.get('dialog_mode','确认'))

    if op in ('preview','decide','preferences','recover','command'):
        return planning(a)
    if op=='send':
        text=a['text'].strip()
        if text.startswith('/规划 '):
            return planning(dict(a,action='preview',request=json.loads(text[4:])))
        try:
            commands.parse(text)
        except C.SkillError:
            pass
        else:
            return planning(dict(a,action='command'))
        if re.match(r'^(?:请)?(?:暂停|提交最终结果|勾选)',text):
            raise C.SkillError('请使用编辑器暂停、原最终结果提交或待办勾选入口，未提交规划')
    notice = ''
    if op in ('fileTarget','fileSave','fileOpen','filePreview','fileDraft'):
        f=next((x for x in (chat or {}).get('files',[]) if x.get('id')==a['id']),None)
        if not f:
            raise C.SkillError('附件已变化，请刷新')
        if op=='fileOpen':
            if f.get('upload') and not f.get('saved'):
                raise C.SkillError('无法核验原件路径，请先复制到实验或重新选择本机文件')
            F.locate(Path(f['path']),f['hash'],a['operation'])
        elif op=='filePreview':
            info=F.read_material(f)
            raw=Path(f['path']).read_bytes()
            import hashlib
            if hashlib.sha256(raw).hexdigest()!=f['hash'] or not info.get('preview'):
                raise C.SkillError('预览不可用')
            if info['preview']=='image/tiff':
                import desk_pdf
                raw=desk_pdf.thumbnail(Path(f['path']))
                info['preview']='image/png'
            return dict(mime=info['preview'],data=base64.b64encode(raw).decode('ascii'))
        elif op=='fileTarget':
            if f.get('saved') or f.get('pending') or a['mode'] not in F.MODES:
                raise C.SkillError('不能更改已登记附件')
            if a['target']:
                F.record_path(p,a['target'])
            f.update(target=a['target'],mode=a['mode'],error='')
            if a['target']:
                f['source']=list(dict.fromkeys([*f['source'][:-1],p.source_id(),a['target'],
                                                AI.scope(p,a['target']),f['source'][-1]]))
            D.save(file,chats)
        else:
            if not p or not f.get('target') or a.get('target')!=f['target'] or a.get('mode')!=f['mode']:
                raise C.SkillError('请明确选择并核对目标实验和保存方式')
            if op=='fileDraft':
                D.guard(p)
                F.record_path(p,f['target'])
                return details(f)
            if not f.get('saved'):
                try:
                    F.save_material(p,f,desk.home,desk.cfg['roots'].values())
                    f.update(error='',pending=False)
                    notice='附件已'+f['mode']+'，正文未改动'
                except (C.SkillError,OSError) as exc:
                    f.update(error='保存失败 · '+str(exc))
                    f['pending']=f['id'] in D.read(F.index(p,f['target']),{})
                D.save(file,chats)
    elif op=='configure':
        key = uuid.uuid4().hex
        profile = dict(id=key,model=a['model'].strip(),url=a['url'].strip(),local=a['local'] is True,enabled=True)
        AI.endpoint(profile)
        if not profile['model']:
            raise C.SkillError('请填写模型名称')
        if a.get('token'):
            AI.secret(key,a['token'])
        models[key]=profile
        cfg['active_model']=key
    elif op=='model':
        if a['key'] and a['key'] not in models:
            raise C.SkillError('模型不可用')
        cfg['active_model']=a['key']
    elif op=='test':
        AI.send(model,None,'',{},test=True)
        notice='连接测试成功'
    elif op=='policy':
        if a['key'] not in sources():
            raise C.SkillError('权限范围已变化')
        policy[a['key']]=a['allow'] is True
    elif op=='mode':
        cfg['dialog_mode']='自主' if a['value']=='自主' else '确认'
    elif op=='select':
        if a['key'] not in chats:
            raise C.SkillError('会话不可用')
        active[space]=a['key']
    elif op=='delete' and chat:
        del chats[active.pop(space)]
        D.save(file,chats)
    elif op=='rename' and chat:
        chat['title']=a['title'].strip() or '新会话'
        D.save(file,chats)
    elif op in ('create','attach','detach','send'):
        if not chat or op=='create':
            uid=uuid.uuid4().hex
            chat=chats[uid]=dict(scope=space,title=a.get('title','').strip() or '新会话',history=[],files=[])
            active[space]=uid
        if op=='attach':
            item=incoming(desk.home,a,space,eid or '')
            if item:
                if not item['upload']:
                    for key,root in desk.cfg['roots'].items():
                        if Path(item['path']).is_relative_to(Path(root).resolve()) and key not in item['source']:
                            item['source'].insert(0,key)
                chat['files'].append(item)
        elif op=='detach':
            chat['files'].pop(a['index'])
        elif op=='send':
            text=a['text'].strip()
            fragments=()
            if model and text.startswith('/检索 '):
                projects=[p] if p else [desk.project(k) for k in desk.cfg['roots']]
                fragments=commands.fragments(projects,text[4:],policy,not model['local'])
            prompt=None
            if p and model and not text.startswith('/检索 '):
                D.guard(p)
                import desk_planning
                prompt=desk_planning.instruction(p,eid,model['local'])
            reply, skipped=AI.send(model,F.model_files(chat,model,policy),text,policy,fragments,instruction=prompt)
            if prompt and not chat['files']:
                request=desk_planning.parse_reply(reply)
                if request is not None:
                    request['raw_input']=text
                    return planning(dict(a,action='preview',request=request))
            if skipped:
                notice=f'已省略 {skipped} 项受限资料'
        D.save(file,chats)
    elif op!='show':
        raise C.SkillError('会话操作不可用')
    if op not in ('show','test'):
        D.save(layout,cfg)
    uid=active.get(space)
    chat=chats.get(uid,{})
    key=cfg.get('active_model')
    return dict(session=uid, sessions=[[k,c['title']] for k,c in chats.items()],
                title=chat.get('title','新会话'),notice=notice,
                mode=cfg.get('dialog_mode','确认'),model=key if models.get(key,{}).get('enabled') else '',
                models=[[k,m['model']+' · '+m['url']] for k,m in models.items()],
                files=[f['path'] for f in chat.get('files',[])],
                materials=[details(f) for f in chat.get('files',[])],
                permissions=[[k,v,policy.get(k) is True] for k,v in sources().items()],
                history=[dict(role=m['role'],content=m['content']) for m in chat.get('history',[])])
