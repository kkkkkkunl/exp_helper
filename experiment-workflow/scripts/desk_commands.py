"""Explicit assistant operations. Only typed user commands can create intents."""
from datetime import datetime,timedelta
import json
from pathlib import Path
import re
import uuid

import _common as C
import desk_workspace as D
import desk_records as E
import desk_calendar as A
import desk_stock as K
import desk_backup as B
import desk_export as X
import desk_assistant as AI

OPERATIONS = ('查询','排期','记录','库存','导出','删除')


def parse(text):
    match = re.fullmatch(r'(?:请)?(?:在)?(今天|明天|后天)(上午|下午)(?:创建|安排|新建)(?:实验计划|实验|计划)[：: ]*(.+)',text.strip())
    if match:
        return '排期',dict(day=match[1],period=match[2],title=match[3])
    name,_,argument = text.partition(' ')
    if not name.startswith('/') or name[1:] not in OPERATIONS:
        raise C.SkillError('请选择支持的业务命令。Skill 维护请在软件外完成。')
    return name[1:],argument.strip()


def plan(p,command,argument,request=None):
    if command not in OPERATIONS:
        raise C.SkillError('不支持此操作')
    request = C.safe_id(request or uuid.uuid4().hex)
    intent = dict(command=command,request=request,project=p.source_id(),root=str(p.root))
    if command=='查询':
        intent['query']=argument
    elif command=='排期':
        if isinstance(argument,str):
            argument = json.loads(argument)
        info = dict(argument)
        if 'day' in info:
            now = datetime.now(A.B.tz(p.cfg.get('timezone','Asia/Shanghai')))
            info['date'] = str(now.date()+timedelta(days=['今天','明天','后天'].index(info.pop('day'))))
        intent.update(title=info.pop('title'),kind=info.pop('kind','实验计划'),slot=info)
    elif command=='库存':
        data = json.loads(argument)
        intent['plan']=K.preview(p,request,data['lines'],data.get('experiment'))
    elif command=='记录':
        session = E.fresh(p)
        session['id']=request
        session['text'] = E.R.render('pending-experiment',project=p.name,purpose=argument)
        data = E.draft(p,session)
        intent.update(data=data,token=E.preview(p,data)['preview_hash'])
    else:
        eid = C.safe_id(argument)
        path=p.experiment_dir(eid)/C.RECORD_NAME
        intent.update(eid=eid,version=C.sha256_file(path))
        if command=='删除':
            intent['snapshot']=K.digest([(str(f),C.sha256_file(f)) for f in sorted(path.parent.rglob('*')) if f.is_file()])
    return intent


def run(home,p,intent,authorized,confirmed=False,mode='确认'):
    """Decision must come from the UI, not user-supplied JSON or assistant text."""
    command = intent['command']
    if (intent['project']!=p.source_id() or intent['root']!=str(p.root) or command not in OPERATIONS):
        raise C.SkillError('操作范围已变化')
    token=K.digest(intent)
    path=home/'operations'/p.source_id()/(C.safe_id(intent['request'])+'.json')
    if path.exists():
        prior=D.read(path)
        if prior['token']!=token:
            raise C.SkillError('不能重新解释既有请求')
        return prior
    report=dict(command=command,token=token,at=C.ts_now(),source='桌面助手',project=p.source_id(),
                request=intent['request'],mode=mode)
    if authorized!=token or (not confirmed and (mode!='自主' or command in ('库存','记录','删除'))):
        report['status']='cancelled'
    else:
        D.guard(p)
        if command=='查询':
            hits = [r['eid'] for r in D.records(p) if intent['query'].casefold() in C.json_text(r).casefold()]
            result=dict(experiments=hits)
        elif command=='排期':
            result=A.put(p,intent['title'],intent['kind'],intent['slot'],key=intent['request'])
        elif command=='库存':
            order=intent['plan']
            result=K.commit(p,order,order['hash'])
        elif command=='记录':
            result=E.commit(p,intent['data'],intent['token'])
        else:
            eid=intent['eid']
            check=plan(p,command,eid,intent['request'])
            if check!=intent:
                raise C.SkillError('记录已变化，请重新确认')
            if command=='删除':
                B.recycle(p,eid)
                result=dict(trash=str(p.state/'trash'/eid))
            else:
                row=next(r for r in D.records(p) if r['eid']==eid)
                out,m=X.delivery([(p,row)],home/'exports','md')
                result=dict(path=str(out),missing=m['missing'])
        report.update(status='done',result=result)
    D.save(path,report)
    return report


def fragments(projects,query,policy,remote):
    for p in projects:
        pid=p.source_id()
        if remote and not AI.allowed([pid],policy):
            continue
        for (kind,sid),obj in K.containers(p).items():
            source=[pid,pid+'/'+kind+'/'+sid]
            if remote and not AI.allowed(source,policy):
                continue
            if query.casefold() in C.json_text(obj).casefold():
                yield dict(source=source,content=C.json_text(obj))
