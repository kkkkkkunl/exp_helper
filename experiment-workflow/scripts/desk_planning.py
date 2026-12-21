"""Adapt scoped, transient desktop proposals to the same operations used by the host."""
import copy
import json
import uuid

import _common as C
import desk_commands as commands
import progress_planning as P


def instruction():
    from conversation_skill import load
    return load(['preview'])


def materials(p,eid,space,local,reference_template=None):
    """Keep project data in local reference messages, separate from trusted rules."""
    if not local:
        return [], {}
    request = dict(eid=eid,reference_template=reference_template)
    ctx = P.context(p,request)
    data = {k:ctx[k] for k in ('status','tasks','reference','reference_error','stage_status','branches') if k in ctx}
    if ctx['status']=='identify':
        data['candidate_count']=len(ctx['candidates'])
    binding = {k:ctx[k] for k in ('eid','plan') if ctx.get(k)}
    if ctx.get('reference') and binding:
        binding['reference_hash']=ctx['reference']['sha256']
        if reference_template is not None:
            binding['reference_template']=reference_template
    return [dict(source=[space],content=C.json_text(data))], binding


def parse_reply(reply):
    try:
        value=json.loads(reply.strip().removeprefix('```json').removesuffix('```'))
    except ValueError:
        return None
    if isinstance(value,dict) and isinstance(value.get('planning'),dict):
        # A model cannot grant a move, select a scope, supply credentials or accept a proposal.
        return {k:v for k,v in value['planning'].items() if k in
                ('kind','fact','actual_date','executed','completed','suggestions','start','delay','times')}


def preview(p,eid,r):
    r=copy.deepcopy(r)
    if eid:
        r.update(eid=eid)
        r.pop('plan',None)
        r.pop('candidates',None)
    ctx=P.context(p,r)
    if ctx['status']=='identify':
        return dict(request=r,view=ctx)
    r.pop('candidates',None)
    if ctx['eid']:
        r.pop('plan',None)
        r['eid']=ctx['eid']
    else:
        r['plan']=ctx['plan']
    tasks=ctx['tasks']
    def resolve(key):
        if key in tasks:
            return key
        matches=[k for k,t in tasks.items() if t['title']==key]
        if len(matches)!=1:
            raise C.SkillError('请核对步骤归属或名称：'+key)
        return matches[0]
    for name in ('completed','delay'):
        if name in r:
            r[name]={resolve(k):v for k,v in r[name].items()}
    for opt in r.get('suggestions',[]):
        if 'with' in opt:
            opt['with']=resolve(opt['with'])
        if 'depends' in opt:
            opt['depends']=[resolve(k) if any(t['title']==k for t in tasks.values()) else k for k in opt['depends']]
    view=P.preview(p,r)
    return dict(request=r,view=view)


def handle(desk,p,eid,space,a,mode):
    op=a['action']
    owner=(space,a.get('session'))
    key=a.get('proposal')
    if op=='preferences':
        ctx=P.context(p,dict(eid=eid,plan=a.get('plan'),method=a.get('method')))
        owners={ctx.get('owner'),'method/'+(ctx.get('method') or '')}
        prefs={k:v for k,v in P.ledger(p)['preferences'].items() if v['owner'] in owners}
        if a.get('revoke') in prefs:
            P.revoke(p,a['revoke'])
            prefs.pop(a['revoke'])
        return dict(preferences=prefs)
    if op=='recover':
        entry=P.ledger(p)['actions'][a['id']]
        if eid and entry['owner']!='experiment/'+eid:
            raise C.SkillError('操作不属于当前实验')
        return dict(receipt=P.recover(p,a['id']))
    if op=='command':
        name,arg=commands.parse(a['text'])
        intent=commands.plan(p,name,arg,a['request_id'])
        if mode=='自主' and name not in ('库存','记录','删除'):
            return dict(receipt=commands.run(desk.home,p,intent,commands.K.digest(intent),False,mode))
        packet=dict(intent=intent)
    elif op=='preview':
        r=copy.deepcopy(a['request'])
        r.setdefault('action_id',uuid.uuid4().hex)
        packet=preview(p,eid,r)
    else:
        pending=desk.proposals.get(key)
        if not pending or pending[0]!=owner:
            raise C.SkillError('预览已失效，请重新核对')
        packet=pending[1]
        decision=a['decision']
        if 'intent' in packet:
            intent=packet['intent']
            confirmed=decision=='确认'
            result=commands.run(desk.home,p,intent,commands.K.digest(intent) if confirmed else None,confirmed,mode)
        elif decision=='修改后再预览':
            request=dict(packet['request'],**a['changes'])
            packet=preview(p,eid,request)
            result=None
        else:
            view=packet['view']
            result=P.confirm(p,packet['request'],view,decision,
                inventory_hash=(view.get('inventory') or {}).get('hash') if a.get('inventory') is True else None,
                merge_hash=view['versions']['record'] if a.get('merge') is True else None)
        if result is not None:
            if result.get('status')=='reconfirm' and result.get('preview'):
                packet=dict(packet,view=result['preview'],differences=result['differences'])
            else:
                if result.get('status')=='cancelled':
                    desk.proposals.pop(key,None)
                return dict(receipt=result)
        desk.proposals.pop(key,None)
    key=uuid.uuid4().hex
    # Replacing the visible preview invalidates the old authorization.
    desk.proposals={k:v for k,v in desk.proposals.items() if v[0]!=owner}
    desk.proposals[key]=(owner,packet)
    return dict(proposal=key,**packet)
