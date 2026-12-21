"""Authenticated chat adapter. Keep credentials and business authorizations server-side."""
from pathlib import Path
import uuid
import re
import json
import sys

import _common as C
import desk_assistant as AI
import desk_commands as commands
import desk_workspace as D
import desk_files as F
import base64
import conversation_calendar as CC
from conversation_skill import load as skill_rules


def pick_file():
    if sys.platform == 'darwin':
        import desk_macos
        return desk_macos.choose('file','选择助手资料（默认仅本地）')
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


def shared_reply(p,eid,model,chat,text,policy,fragments,space,request_id):
    import copy
    working=copy.deepcopy(chat)
    result=_reply(p,eid,model,working,text,policy,fragments,space,request_id)
    chat['history']=working['history']
    return result


def _reply(p,eid,model,chat,text,policy,fragments,space,request_id):
    prompt=None
    binding={}
    automatic=False
    if p and model and not text.startswith('/检索 '):
        D.guard(p)
        import desk_planning
        automatic=CC.enabled(p)
        if automatic:
            prompt=skill_rules(['automation'])
        else:
            prompt=desk_planning.instruction()
            if eid:
                materials,binding=desk_planning.materials(p,eid,space,model['local'])
                fragments=[*fragments,*materials]
    reply, skipped=AI.send(model,F.model_files(chat,model,policy),text,policy,fragments,instruction=prompt)
    if prompt:
        try:
            route=json.loads(reply.strip().removeprefix("```json").removesuffix("```"))
        except ValueError:
            route=None
        if isinstance(route,dict) and route.get('modules')==['preview']:
            if set(route)-{'modules','reference_template'}:
                raise C.SkillError('请核对规划预览范围')
            materials,binding=desk_planning.materials(p,eid,space,model['local'],route.get('reference_template'))
            del chat['history'][-2:]
            reply,skipped=AI.send(model,F.model_files(chat,model,policy),text,policy,materials,
                                  instruction=desk_planning.instruction())
            return reply,skipped,False,binding or True
        if not automatic:
            return reply,skipped,False,binding or True
        if isinstance(route,dict) and 'domain' in route:
            from conversation_skill import DOMAINS
            domain=route['domain']
            if not isinstance(domain,str) or domain not in DOMAINS or 'modules' in route:
                raise C.SkillError('请核对专业规则范围')
            if model['local']:
                del chat['history'][-2:]
                reply,skipped=AI.send(model,F.model_files(chat,model,policy),text,policy,
                                      instruction=skill_rules(['automation',domain]))
                reply='规则说明（未执行操作）\n'+reply
            else:
                reply='专业规则仅在本地加载。请切换本地模型或使用对应 Skill，未执行操作。'
            chat['history'][-1]['content']=reply
            return reply,skipped,False,False
        if isinstance(route,dict) and route.get('modules'):
            ctx=CC.dispatch(p,'context',modules=route['modules'],local=model['local'])
            rules=ctx.pop('rules')
            version=ctx.pop('skill')
            if model['local']:
                ctx['eid']=eid
            del chat['history'][-2:]
            reply, skipped=AI.send(model,F.model_files(chat,model,policy),text,policy,
                [dict(source=[space],content=C.json_text(ctx))],instruction=rules)
            q=json.loads(reply.strip().removeprefix("```json").removesuffix("```"))
            from conversation_skill import bundle
            if bundle(list(version['modules']))['skill']!=version:
                raise C.SkillError('规则已变化，请重新核对')
            outcome=CC.dispatch(p,'apply',message=text,proposal=q,local=model['local'],
                                request=request_id or uuid.uuid4().hex)
            from conversation_actions import summary
            chat['history'][-1].update(content=summary(outcome))
            chat['history'][-1]['source']=['local-receipt']

            return reply, skipped, True, False
    return reply, skipped, False, bool(prompt)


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

    if op=='automation' and p:
        CC.dispatch(p,'setting',value=a['value'])
        op='show'
    if op=='command' and not a.get('text','').strip().startswith('/'):
        op='send'
    if op in ('preview','decide','preferences','recover','command'):
        return planning(a)
    if op=='send':
        text=a['text'].strip()
        if re.search(r'安装|更新|升级',text) and re.search(r'skill|技能|三件套|工作台软件',text,re.I):
            raise C.SkillError('助手不能代为授权。初装请使用外部工具，已有部署请在设置的更新窗口确认。子 Skill 支持单独或批量确认。')
        if text.startswith('/规划 '):
            return planning(dict(a,action='preview',request=json.loads(text[4:])))
        try:
            # Offline compatibility: only the existing explicit command grammar.
            if model and model.get('enabled') and not text.startswith('/'):
                raise C.SkillError('普通对话交给共享 Skill')
            command,arg=commands.parse(text)
        except C.SkillError:
            pass
        else:
            if command=='排期' and p and CC.enabled(p) and (model and model.get('enabled') or cfg.get('dialog_mode')=='自主'):
                intent=commands.plan(p,command,arg,a.get('request_id'))
                item=dict(op='plan',standalone=True,evidence=text,kind=intent['kind'],
                          title=intent['title'],slot=intent['slot'])
                out=CC.dispatch(p,'apply',message=text,request=intent['request'],proposal=dict(items=[item]))
                return dict(receipt=dict(out,calendar='saved' if out.get('calendar') else 'unchanged',
                                         todo='saved' if out.get('tasks') else 'unchanged',external='未同步'))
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
            reply, skipped, updated, prompt=shared_reply(
                p,eid,model,chat,text,policy,fragments,space,a.get('request_id'))
            if updated:
                D.save(file,chats)
                D.save(layout,cfg)
                return dict(dispatch(desk,dict(project=a['project'],eid=eid)),updated=True)
            if prompt:
                import desk_planning
                request=desk_planning.parse_reply(reply)
                if request is not None:
                    if isinstance(prompt,dict):
                        request.update(prompt)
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
    return dict(automatic=CC.enabled(p) if p else False,session=uid, sessions=[[k,c['title']] for k,c in chats.items()],
                title=chat.get('title','新会话'),notice=notice,
                mode=cfg.get('dialog_mode','确认'),model=key if models.get(key,{}).get('enabled') else '',
                models=[[k,m['model']+' · '+m['url']] for k,m in models.items()],
                files=[f['path'] for f in chat.get('files',[])],
                materials=[details(f) for f in chat.get('files',[])],
                permissions=[[k,v,policy.get(k) is True] for k,v in sources().items()],
                history=[dict(role=m['role'],content=m['content']) for m in chat.get('history',[])])
