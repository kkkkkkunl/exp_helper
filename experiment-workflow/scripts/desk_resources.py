"""Workspace resource metadata. The original container ledgers remain authoritative."""
from datetime import date
import math
import uuid
import _common as C
import desk_workspace as D
import desk_stock as K
import desk_animals as A

BUILTINS = dict(samples='样本',primers='引物',antibodies='抗体',animals='动物')


def load(home):
    libraries = {key:dict(id=key,name=name+'库',icon=icon,kind=name,fields={},filter='')
                 for (key,name),icon in zip(BUILTINS.items(),['🧪','🧬','🔬','🐾'])}
    return D.read(home/'resources.json',dict(libraries=libraries,prefs={},records={},animals={},
                                             litters={},events={},rules={}))


def snapshot(home,projects):
    data = load(home)
    for lot in data['litters'].values():
        lot['numbered'] = sum(r['litter']==lot['id'] for r in data['animals'].values())
        lot['remaining'] = lot['total']-lot['numbered']
    for sid,row in data['animals'].items():
        row['children'] = [k for k,x in data['animals'].items() if sid in x['parents']]
    data['events'] = [v for v in data['events'].values() if not v['cancelled']]
    shared = {}
    for p in projects:
        for s in p.get('ledger',[]):
            row = shared.setdefault(s['uid'],dict(s,owner=p['id'],projects=[]))
            row['projects'].append(p['id'])
            first = next((h.get('project') for h in row['history'] if h.get('project')),None)
            if first==p['id']:
                row['owner'] = first
    data['stock'] = list(shared.values())
    return data


def typed(kind,value):
    if value=='':
        return value
    if kind=='number':
        value = float(value)
        if not math.isfinite(value):
            raise C.SkillError('请输入有限数字')
    elif kind=='date':
        date.fromisoformat(value)
    elif kind=='boolean':
        if value not in ('是','否',True,False):
            raise C.SkillError('请选择是或否')
        return value in ('是',True)
    return value


def change(desk,a):
    data = load(desk.home)
    action = a['action']
    libs = data['libraries']
    if action=='library':
        key = a.get('id') or 'lib_'+uuid.uuid4().hex
        if a.get('id') and key not in libs:
            raise C.SkillError('库不存在')
        lib = libs.setdefault(key,dict(id=key,kind='',fields={}))
        fields = a.get('fields',lib['fields'])
        if not isinstance(fields,dict) or any(not k.strip() or v not in ('text','date','number','boolean')
                and not (isinstance(v,str) and v.startswith('ref:') and v[4:] in libs)
                for k,v in fields.items()):
            raise C.SkillError('字段类型或关联库无效')
        if data['records'].get(key) and any(fields.get(k)!=v for k,v in lib['fields'].items()):
            raise C.SkillError('请保留已登记的字段及类型')
        if not a['name'].strip():
            raise C.SkillError('缺少库名')
        lib.update(name=a['name'].strip(),icon=a.get('icon','') or '📁',fields=fields,
                   filter=a.get('filter',''))
        data['prefs'][key] = dict(hidden=a.get('hidden') is True,order=int(a.get('order',len(libs))))
    elif action in ('record','litter','batch','profile','event','rename'):
        p = desk.project(a['project'])
        D.guard(p)
        if action=='rename':
            return K.rename(p,a['id'],a['name'])
        if action=='record':
            key = a['library']
            lib = libs[key]
            sid = C.safe_id(a['id'])
            if lib['kind']:
                raise C.SkillError('请使用内置库登记入口')
            values = {}
            for field,kind in lib['fields'].items():
                value = typed(kind,a['values'].get(field,''))
                if value and kind.startswith('ref:'):
                    target = kind[4:]
                    if target=='animals':
                        valid = data['animals']
                    elif target in BUILTINS:
                        valid = {s['uid'] for s in desk.snapshot()['catalog']['stock'] if s['kind']==BUILTINS[target]}
                    else:
                        valid = data['records'].get(target,{})
                    if value not in valid:
                        raise C.SkillError('关联资源不存在')
                values[field] = value
            record = dict(id=sid,name=a['name'],values=values,project=a['project'],experiment=a.get('experiment',''))
            if data['records'].setdefault(key,{}).setdefault(sid,record)!=record:
                raise C.SkillError('编号已登记')
        elif action=='event':
            A.calendar(data,a)
        else:
            A.register(data,a)
    else:
        A.calendar(data,a)
    D.save(desk.home/'resources.json',data)
