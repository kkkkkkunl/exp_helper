"""Release-bound rules shared by the host and both desktop adapters."""
from pathlib import Path
import hashlib
import json
import _common as C

ROOT = Path(__file__).resolve().parents[1] / 'references'
DOMAINS = {'record':'record-module','inventory':'inventory-module',
           'template':'template-generation','analysis':'result-module','report':'report-rules'}
MODULES = ('automation','preview','tasks','facts','schedule','history','contract')


def bundle(names):
    if not isinstance(names, (list,tuple)) or not names or any(not isinstance(n,str) or (n not in MODULES and n not in DOMAINS) for n in names):
        raise C.SkillError('未知对话模块')
    parts, used = [], {}
    manifest = ROOT / 'conversation-v1.json'
    if ROOT.resolve()!=ROOT or manifest.resolve()!=manifest or not manifest.is_file():
        raise C.SkillError('共享 Skill 清单缺失或路径异常')
    expected = json.loads(manifest.read_text(encoding='utf8'))
    for name in dict.fromkeys(names):
        path=ROOT/(DOMAINS.get(name,'conversation-'+name)+'.md')
        if path.resolve()!=path or not path.is_file():
            raise C.SkillError('共享 Skill 缺失：'+name)
        body=path.read_text(encoding='utf8')
        digest=hashlib.sha256(body.encode('utf8')).hexdigest()
        if not body.strip() or (name in MODULES and (not body.startswith('# conversation-v1\n') or not body.split('\n',1)[1].strip())):
            raise C.SkillError('共享 Skill 版本不兼容：'+name)
        if expected.get(name)!=digest:
            raise C.SkillError('共享 Skill 内容与发布清单不符：'+name)
        used[name]=digest
        parts.append(body)
    return dict(rules='\n'.join(parts), skill=dict(version='conversation-v1', modules=used))


def load(names):
    return bundle(names)['rules']
