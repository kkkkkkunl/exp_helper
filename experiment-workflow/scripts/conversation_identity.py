"""Resolve evidence-backed items independently before applying any mutation."""
from copy import deepcopy
from difflib import SequenceMatcher

import _common as C
from stage_workflow import digest


def owner(item):
    if item.get('eid'):
        return 'experiment/'+C.safe_id(item['eid'])
    if item.get('plan'):
        return 'plan/'+C.safe_id(item['plan'])
    if item.get('standalone') or (item.get('id') and not item.get('eid') and not item.get('plan')):
        return 'standalone'
    return None


def resolve(tasks, item, request, position):
    target = owner(item)
    if not target or (item.get('standalone') and target!='standalone') or (item.get('eid') and item.get('plan')):
        raise C.SkillError('请核对任务归属')
    pool = {k:t for k,t in tasks.items() if owner(t)==target}
    key = item.get('id')
    op = item.get('op','plan')
    if key and key not in pool:
        raise C.SkillError('原任务与归属不符')
    # A different request ID does not create a distinct work instance.
    if not key:
        for fields in [('stage_key','step'), ('source','source_step'), ('work',)]:
            if not all(item.get(f) for f in fields):
                continue
            if fields==('work',) and target=='standalone' and not item.get('context_id'):
                continue
            matches = [k for k,t in pool.items() if all(t.get(f)==item[f] for f in fields)
                       and (not item.get('context_id') or t.get('context_id')==item['context_id'])
                       and (not item.get('samples') or set(item['samples'])<=set(t.get('samples',{})))]
            if op=='new':
                # Distinct stages, source steps or contexts can legitimately share a work label.
                scope=('stage_key','step','source','source_step','context_id')
                matches=[k for k in matches if all(pool[k].get(f)==item.get(f) for f in scope)]
                if matches and any(set(pool[k].get('samples',{}))!=set(item.get('samples') or [])
                                   or pool[k].get('title')!=item.get('title') for k in matches):
                    raise C.SkillError('任务标识已存在，请核对名称与范围或指定独立实例')
            if len(matches)>1:
                raise C.SkillError('存在多个适用范围或执行实例')
            if matches:
                key = matches[0]
                break
    if op=='redo':
        if not key:
            raise C.SkillError('请指定重做的原任务')
        return dict(id=digest([target,key,request,position]),attempt_of=key)
    if key:
        return dict(id=key)
    if op not in ('plan','new'):
        raise C.SkillError('请核对原任务')
    title = item.get('title','').strip()
    if not title:
        raise C.SkillError('缺少任务名称')
    if op!='new' and any(SequenceMatcher(None,title,t['title']).ratio()>=0.8 for t in pool.values()):
        raise C.SkillError('仅名称相似，请核对原任务')
    return dict(id=digest([target,request,position]))


def split(tasks, items, request):
    pending = deepcopy(tasks)
    groups, review = {}, []
    for position, item in enumerate(items):
        try:
            ref = resolve(pending,item,request,position)
            key = ref['id']
            if key not in pending:
                base = pending.get(ref.get('attempt_of'),{})
                pending[key] = {**base,**item,**ref}
            groups.setdefault(owner(item),[]).append({**item,**ref})
        except (C.SkillError,ValueError,TypeError,KeyError,AttributeError) as exc:
            review.append(dict(position=position,reason=str(exc)))
    return groups, review
