"""Authenticated chat adapter. Keep credentials and business authorizations server-side."""
from pathlib import Path
import uuid
import re
import json

import _common as C
import desk_assistant as AI
import desk_commands as commands
import desk_workspace as D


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
    def sources():
        labels = {space:'当前范围'}
        if eid:
            labels.update({p.source_id():'所属项目',eid:'实验 '+eid})
        for f in (chat or {}).get('files',[]):
            labels[f['source'][-1]]=Path(f['path']).name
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
    if op=='configure':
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
            path=Path(a['path'].strip().strip('"')).resolve()
            if not path.is_file() or path.suffix.lower() not in ('.md','.txt','.csv'):
                raise C.SkillError('请指定文本附件的完整路径')
            fingerprint=C.sha256_file(path)
            chat['files'].append(dict(path=str(path),hash=fingerprint,source=[space,'file:'+fingerprint]))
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
            reply, skipped=AI.send(model,chat,text,policy,fragments,instruction=prompt)
            if prompt:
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
                permissions=[[k,v,policy.get(k) is True] for k,v in sources().items()],
                history=[dict(role=m['role'],content=m['content']) for m in chat.get('history',[])])
