"""Shared storage. All batch members are validated under the same ordered locks."""
from contextlib import ExitStack,contextmanager
from datetime import date, timedelta
import json
import math
from pathlib import Path
import _common as C
import desk_workspace as D

KINDS = ('样本','引物','抗体')
OPS = ('入库','取用','归还','转移','分装','盘点','报废','关联')


def roots(p):
    locations = dict(zip(KINDS,(p.samples,p.primers,p.antibodies)))
    paths = [*locations.values(),p.storage]
    if len(set(paths))!=4 or any(x.is_relative_to(y) for x in paths for y in paths if x!=y):
        raise C.SkillError('三库与储存目录必须互相独立')
    return locations


def paths(p):
    return {**roots(p),'储存':p.storage}


def difference(projects):
    sources = {}
    for p in projects:
        for kind,path in paths(p).items():
            sources.setdefault(kind,{}).setdefault(str(path),[]).append(str(p.root))
    return {k:v for k,v in sources.items() if len(v)>1}


def containers(p):
    if any(path.exists() for path in (p.samples/'.transaction.json',p.samples/'.desk-journal.json')):
        raise C.SkillError('库存日志待恢复')
    result = {}
    for kind,path in roots(p).items():
        for file in path.glob('*.md'):
            if file.name.startswith('_'):
                continue
            obj,_ = C.read_md(file)
            if not obj.get('id'):
                continue
            if C.safe_id(obj['id'])!=file.stem:
                raise C.SkillError(f'编号与文件不符 {file}')
            result[(kind,file.stem)] = obj
    return result


REMOVED = ('discarded','invalid','disposed','removed')


def available(obj):
    return obj.get('status') not in REMOVED and obj.get('quantity') != 0


def display_name(obj,kind='样本'):
    name = str(obj.get('name') or '').strip()
    if name:
        return name
    if kind!='样本':
        return obj.get('product') or obj['id']
    details = obj.get('details') or {}
    parts = []
    for keys in [('material_type','material','材料'),('source','sources','来源'),('group','分组')]:
        for key in keys:
            value = obj.get(key) or details.get(key)
            if value:
                parts.append('、'.join(map(str,value)) if isinstance(value,list) else str(value))
                break
    return ' · '.join(parts) or '材料待补充'


def rename(p,sid,name):
    with locked(p):
        D.guard(p)
        containers(p)
        path = p.samples/(C.safe_id(sid)+'.md')
        obj,body = C.read_md(path)
        obj['name'] = name.strip()
        C.write_md(path,obj,body)


def alerts(obj,today=None):
    today = today or C.now_cn().date()
    quantity = obj.get('quantity')
    flags = ['未知量' if quantity is None else '耗尽' if quantity==0 else '在库']
    if quantity and quantity<=obj.get('low_threshold',0):
        flags.append('低余量')
    if obj.get('expiry') and date.fromisoformat(obj['expiry'])<=today+timedelta(days=30):
        flags.append('临期')
    return flags


def totals(rows):
    units,unknown = {},0
    for row in rows:
        if row.get('quantity') is None:
            unknown+=1
        else:
            unit = row['unit']
            units[unit] = units.get(unit,0)+row['quantity']
    return dict(known=units,unknown=unknown)


def boxes(p):
    return D.read(p.storage/'boxes.json',{})


def occupied(rows):
    used = {}
    for key,obj in rows.items():
        if obj.get('slot'):
            slot = tuple(obj['slot'])
            if slot in used:
                raise C.SkillError('孔位冲突 '+str(slot))
            used[slot] = key
    return used


def check_slots(grid,rows):
    for (box,r,c),key in occupied(rows).items():
        size = grid.get(box,{})
        if not (1<=r<=size.get('rows',0) and 1<=c<=size.get('cols',0)):
            raise C.SkillError(f'{key} 超出盒规格，请先调整位置')


@contextmanager
def locked(p):
    with ExitStack() as stack:
        for folder in sorted(paths(p).values(),key=lambda s:str(s).casefold()):
            stack.enter_context(C.FileLock(folder/'.stock.lock'))
        yield


def resize(p,box,fridge,level,rack,rows,cols):
    if not all((box,fridge,level,rack)) or not (1<=rows<=100 and 1<=cols<=100):
        raise C.SkillError('请完整指定冰箱、层、架、盒和行列')
    with locked(p):
        D.guard(p)
        grid = boxes(p)
        grid[box] = dict(fridge=fridge,level=level,rack=rack,rows=rows,cols=cols)
        check_slots(grid,containers(p))
        D.save(p.storage/'boxes.json',grid)


def amount(q):
    if type(q) not in (float,int) or not math.isfinite(q) or q<0:
        raise C.SkillError('数量须为非负有限值')
    return q


def digest(value):
    return C.sha256_text(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False))


def project_batch(p,order,lines,eid=None):
    C.safe_id(order)
    if eid:
        state = D.W.peek_state(p,eid)
        if not state.get('record'):
            raise C.SkillError('请先正式保存实验记录')
        if D.W.changed(p,state['record']):
            raise C.SkillError('实验有外部修改，请先核对')
    if not lines:
        raise C.SkillError('清单为空')
    locations = roots(p)
    grid = boxes(p)
    rows = containers(p)
    original = digest([grid,sorted(rows.items())])
    touched,events = {},[]
    owner = p.source_id() if eid else C.sha256_text(str(p.storage))
    for i,raw in enumerate(lines):
        op,kind,sid = raw['op'],raw['kind'],C.safe_id(raw['id'])
        if op not in OPS or kind not in locations:
            raise C.SkillError('无效库存操作或库')
        if raw.get('planned') or eid and op=='取用' and raw.get('actual') is not True:
            raise C.SkillError('仅接受明确的实际用量')
        key = (kind,sid)
        obj = rows.get(key)
        event = C.safe_id(raw.get('event_id',str(i+1)))
        unique = digest([owner,eid or order,event])
        if eid and kind=='样本':
            import inventory as I
            unique = I.idempotency_key(eid,{'event_id':event},p)
            legacy = I.idempotency_key(eid,{'event_id':event})
            if any(h.get('key')==legacy for h in (obj or {}).get('history',[])):
                raise C.SkillError('发现同号历史事件，请先核对原单')
        if any(h['key']==unique for h in events):
            raise C.SkillError('单内重复事件')
        if any(h.get('key')==unique for existing in rows.values() for h in existing.get('history',[])):
            raise C.SkillError('该事件已记账，请查原单')
        q = raw.get('quantity')
        if q is not None:
            amount(q)
        if op=='入库':
            if obj is not None:
                raise C.SkillError('容器编号已存在 '+sid)
            if not raw.get('unit') or not raw.get('product') or not raw.get('batch'):
                raise C.SkillError('缺少资料编号、批次或单位')
            obj = rows[key] = dict(id=sid,product=raw['product'],batch=raw['batch'],
                unit=raw['unit'],quantity=None,history=[],location=raw.get('location',''),
                details=raw.get('details',{}),name=raw.get('name',''),
                low_threshold=amount(raw.get('low_threshold',0)),expiry=raw.get('expiry') or None)
            alerts(obj)
        if obj is None:
            raise C.SkillError('未登记容器 '+sid)
        if raw.get('unit') and raw['unit']!=obj.get('unit'):
            raise C.SkillError('单位不一致 '+sid)
        before = after = obj.get('quantity')
        if op in ('入库','盘点'):
            if op=='盘点' and (not raw.get('note') or q is None):
                raise C.SkillError('盘点需要数量和说明')
            after=q
        elif op in ('分装','取用','归还'):
            if obj.get('status') in REMOVED:
                raise C.SkillError('容器已报废')
            if before is None or not q:
                raise C.SkillError('余量未知或未指定正数')
            after = round(before+(q if op=='归还' else -q),12)
            if after<0:
                raise C.SkillError('余量不足 '+sid)
        elif op=='报废':
            after=0
        elif op=='关联':
            if not eid or not any(h.get('order')==raw.get('order') and h.get('order') and
                    h.get('op')=='取用' and not h.get('experiment') for h in obj.get('history',[])):
                raise C.SkillError('须指定已取用的独立单')
        oldloc = obj.get('slot') or obj.get('location')
        if 'slot' in raw or op=='转移':
            obj['slot']=raw.get('slot')
            obj['location']=str(obj['slot']) if obj['slot'] else raw.get('location','')
            if op=='转移' and not obj['location']:
                raise C.SkillError('未指定目标位置')
        record = dict(key=unique,event_id=event,order=order,op=op,project=p.source_id(),
            experiment=eid,kind=kind,container=sid,unit=obj['unit'],before=before,after=after,
            delta=after-before if before is not None and after is not None else None,
            type={'入库':'create','取用':'consume','归还':'return','转移':'transfer','分装':'aliquot_out',
                  '盘点':'adjust','报废':'discard','关联':'link'}[op],note=raw.get('note',''),
            linked=raw.get('order'),from_location=oldloc,to_location=obj.get('location'))
        if op=='分装':
            child = C.safe_id(raw['child'])
            if (kind,child) in rows:
                raise C.SkillError('分装编号已存在')
            record['child']=child
            sub = dict(obj,id=child,quantity=q,slot=None,location='',sources=[sid],experiments=[],
                       history=[dict(record,container=child,type='aliquot_in',before=0,after=q,delta=q,
                                     key=digest([unique,child]),from_location=None,to_location=None)])
            rows[kind,child]=touched[kind,child]=sub
        if eid and kind=='样本' and op=='取用':
            record['fingerprint']=I.event_fingerprint(dict(sample=sid,type='consume',delta=-q,
                                                           unit=obj['unit'],event_id=event))
        obj['quantity']=after
        if op=='报废':
            obj['status']='discarded'
        elif after is not None and op not in ('转移','关联') and obj.get('status') not in REMOVED:
            obj['status']='depleted' if not after else 'in_stock'
        if eid and eid not in obj.setdefault('experiments',[]):
            obj['experiments'].append(eid)
        obj.setdefault('history',[]).append(record)
        touched[key]=obj
        events.append(dict(record))
    check_slots(grid,rows)
    plan = dict(order=order,lines=lines,experiment=eid,events=events,snapshot=original,
                record_hash=state['record']['sha256'] if eid else None,
                record_round=state['record_round'] if eid else None,
                locations={k:str(v) for k,v in paths(p).items()})
    plan['hash']=digest(plan)
    return plan,touched


def preview(p,order,lines,eid=None):
    D.guard(p)
    return project_batch(p,order,lines,eid)[0]


def recover(p):
    journal = p.samples/'.desk-journal.json'
    data = D.read(journal)
    if not data:
        return
    locations = paths(p)
    files = []
    for write in data['writes']:
        kind = write['kind']
        name = C.safe_id(write['id'])
        target = locations[kind]/(name+'.md') if kind in KINDS else p.storage/'receipts'/(name+'.json')
        if kind not in locations or target.is_symlink() or str(target.resolve())!=write['path'] or not target.resolve().is_relative_to(locations[kind]):
            raise C.SkillError('日志目标与当前库不符')
        current = C.sha256_file(target) if target.exists() else None
        if current not in (write['before'],C.sha256_text(write['text'])):
            raise C.SkillError('恢复时发现外部修改 '+name)
        files.append((target,write['text']))
    for path,text in files:
        C.atomic_write_text(path,text)
    journal.unlink()


def commit(p,plan,approved):
    with C.FileLock(p.state/'workflow.lock'):
        return commit_under_workflow_lock(p,plan,approved)


def commit_under_workflow_lock(p,plan,approved):
    if not approved or approved!=plan['hash'] or approved!=digest({k:v for k,v in plan.items() if k!='hash'}):
        raise C.SkillError('需要明确确认当前清单')
    with locked(p):
        recover(p)
        D.guard(p)
        order = C.safe_id(plan['order'])
        target = p.storage/'receipts'/(order+'.json')
        existing = D.read(target)
        if existing:
            if existing['hash']!=approved or existing['project']!=p.source_id():
                raise C.SkillError('单号已使用')
            return existing
        current,rows = project_batch(p,order,plan['lines'],plan['experiment'])
        if current['hash']!=approved:
            raise C.SkillError('库存已变化，须重新预览')
        now = C.ts_now()
        receipt = dict(current,project=p.source_id(True),at=now)
        writes = []
        def add(kind,sid,path,text):
            writes.append(dict(kind=kind,id=sid,path=str(path),text=text,
                               before=C.sha256_file(path) if path.exists() else None))
        for (kind,sid),row in rows.items():
            for h in row['history']:
                if h.get('order')==order:
                    h.setdefault('at',now)
            add(kind,sid,roots(p)[kind]/(sid+'.md'),C.sample_text(row))
        add('储存',order,target,C.json_text(receipt))
        D.save(p.samples/'.desk-journal.json',dict(writes=writes))
        recover(p)
        return receipt


def verify_review(p,state):
    receipt = D.read(p.storage/'receipts'/(C.safe_id(state['shared_order'])+'.json'))
    if not receipt or receipt['project']!=p.source_id() or receipt['experiment']!=state['experiment']:
        raise C.SkillError('共享库存回执缺失或归属不符')
    if receipt['record_round']!=state['record_round'] or receipt['hash']!=state['shared_hash']:
        raise C.SkillError('库存核查未对应当前记录')
    if digest({k:v for k,v in receipt.items() if k not in ('at','hash','project')})!=receipt['hash']:
        raise C.SkillError('共享库存回执发生变化')
    rows = containers(p)
    for event in receipt['events']:
        obj = rows.get((event['kind'],event['container']),{})
        if not any(all(h.get(k)==v for k,v in event.items()) for h in obj.get('history',[])):
            raise C.SkillError('共享流水缺失或内容已变化')


def confirm_review(p,eid,order):
    with C.FileLock(p.state/'workflow.lock'):
        D.guard(p)
        state = D.W.peek_state(p,eid)
        receipt = D.read(p.storage/'receipts'/(C.safe_id(order)+'.json'))
        if receipt['record_hash']!=state['record']['sha256'] or D.W.changed(p,state['record']):
            raise C.SkillError('本轮记录已变化，请重新核对')
        if state['inventory']=='required':
            raise C.SkillError('原工作流库存清单须先单独核对')
        state.update(inventory='shared',shared_order=order,shared_hash=receipt['hash'])
        verify_review(p,state)
        D.W.save_state(p,eid,state)
        return D.W.maybe_archive(p,eid)
