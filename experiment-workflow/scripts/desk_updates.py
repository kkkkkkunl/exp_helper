"""Authenticated workbench update operations. Remote requests use public assets only."""
import hashlib
import json
from pathlib import Path
import secrets
import sys
import threading
import urllib.request
from urllib.parse import urlsplit

import _common as C
import desk_catalog as R
import desk_workspace as D
import desk_update as U
import skill_store as S

API = 'https://api.github.com/repos/kkkkkkunl/exp_helper/releases?per_page=100'


class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.netloc not in ('github.com', 'release-assets.githubusercontent.com',
                                                             'objects.githubusercontent.com'):
            raise ValueError('发行重定向无效')
        return super().redirect_request(req, fp, code, msg, headers, url)


def fetch(url, limit=4_000_000):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), PublicRedirect())
    with opener.open(url, timeout=6) as response:
        data = response.read(limit+1)
        if len(data) > limit:
            raise ValueError('发行文件过大')
        return data


def discover():
    rows = []
    for release in json.loads(fetch(API)):
        if release['draft'] or release['prerelease']:
            continue
        tag = release['tag_name']
        for asset in release['assets']:
            if asset['name'] != 'components.json':
                continue
            url = asset['browser_download_url']
            if url != R.SOURCE + tag + '/components.json':
                raise ValueError('来源不符')
            raw = fetch(url)
            if asset.get('digest') and asset['digest'] != 'sha256:' + hashlib.sha256(raw).hexdigest():
                raise ValueError('清单校验失败')
            rows.extend(R.catalog(json.loads(raw), tag))
    if not rows:
        raise ValueError('未找到可核验发行清单')
    return rows


def program_digest(base):
    path = base/'program.sha256'
    for line in path.read_text(encoding='utf8').splitlines():
        digest, name = line.split('  ', 1)
        if not (base/name).resolve().is_relative_to(base) or C.sha256_file(base/name) != digest:
            raise ValueError('程序文件已修改')
    return C.sha256_file(path)


class Updates:
    def __init__(self, desk):
        self.desk = desk
        self.path = desk.home/'update-settings.json'
        self.lock = threading.RLock()
        self.checked = False
        self.offers = {}

    def targets(self):
        if sys.platform!='darwin':
            yield 'desktop', 'Labfolio', Path(__file__).resolve().parents[2], (), None, None
        personal = Path.home()/'.agents/skills'
        if (personal/'.update-exp.json').exists() or any((personal/n).exists() for n in R.TRIO):
            yield 'workflow', '个人全局', personal, R.TRIO, None, None
        for key in list(self.desk.cfg['roots']):
            try:
                project = self.desk.project(key)
                base = project.root/'.agents/skills'
                if (base/'.update-exp.json').exists() or any((base/n).exists() for n in R.TRIO):
                    yield 'workflow', project.root.name, base, R.TRIO, key, None
                for name, entry in S.read_index(project)['skills'].items():
                    repo = S.repository(project)
                    if (not R.re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name)
                            or S.inside(project.root,entry['path']) != repo/name/'SKILL.md'):
                        raise ValueError('子技能登记位置异常')
                    yield 'skill-'+name, project.root.name, repo, (name,), key, entry
            except (OSError, KeyError, ValueError, C.SkillError) as exc:
                yield 'error', str(exc), Path(self.desk.cfg['roots'][key]), (), key, None

    def recover(self):
        import desk_replace as tx
        self.errors={}
        if not (self.desk.home/'update-recovery').is_dir():
            return
        for key, _, base, names, project, entry in self.targets():
            if not names or base.resolve()!=base or not tx.marker(base,names).is_file():
                continue
            try:
                with tx.lock(base,names):
                    tx.restore(base,names,self.desk.project(project) if entry else None,self.desk.home)
            except Exception as exc:
                self.errors[str(tx.marker(base,names))]=str(exc)

    def check(self, manual):
        with self.lock:
            prefs = D.read(self.path,{})
            if not manual and (self.checked or not prefs.get('auto',True)):
                return []
            self.checked = True
        try:
            rows = discover()
        except Exception as exc:
            raise ValueError('检查失败，无法核验公开发行清单') from exc
        if not manual and not D.read(self.path,{}).get('auto',True):
            return []
        self.desk.reload()
        result = []
        versions = {}
        for target in self.targets():
            key, label, base, names, project, entry = target
            location = str(base/names[0] if len(names)==1 else base)
            item = dict(key=key, label=label, location=location, members=names)
            try:
                if key=='error':
                    raise ValueError('无法读取项目部署')
                if key=='workflow':
                    versions[project]='0.0'
                if base.resolve()!=base:
                    raise ValueError('部署路径已重定向')
                if names and (base/('.update-'+names[0]+'.json')).exists():
                    raise ValueError('更新恢复未完成，暂停调用')
                digest = R.fingerprint(base,names) if names else program_digest(base)
                current, row = R.identify(rows,key,digest)
                if entry and (entry.get('version') not in (None,'unspecified',current)
                              or entry['sha256']!=C.sha256_file(base/names[0]/'SKILL.md')):
                    raise ValueError('登记信息与本地版本不一致')
                if key=='workflow':
                    versions[project] = current
                skip = key+'|'+location
                if R.number(current)>=R.number(row['version']):
                    continue
                if not manual and R.number(prefs.get('skip',{}).get(skip,'0.0'))>=R.number(row['version']):
                    continue
                item.update(current=current, version=row['version'], summary=row['summary'])
                if key=='desktop':
                    projects=self.projects()
                    reports=[D.inspect(p) for p in projects]
                    if (row['stateVersion']!=D.W.STATE_VERSION or
                            any(r['blocked'] or r['errors'] for r in reports) or
                            row['planningVersion']!=1 and any((p.state/'planning.json').exists() for p in projects)):
                        raise ValueError('软件与当前项目不兼容')
                    item['summary']+=' · 已核对 '+str(len(projects))+' 个项目 · 独立安装至 '+str(self.desk.home/'versions')
                    row=dict(row,reports=reports)
                if entry and R.number(versions.get(project,versions.get(None,'0.0')))<R.number(row['minimumWorkflow']):
                    raise ValueError('需要工作流 '+row['minimumWorkflow'])
                token = secrets.token_urlsafe()
                with self.lock:
                    self.offers[token] = (target, digest, dict(row, sources=rows), skip)
                item['token'] = token
            except (ValueError, OSError, KeyError) as exc:
                item['error'] = str(exc)
            if manual or 'version' in item:
                result.append(item)
        return result

    def dispatch(self, a):
        action = a['action']
        if sys.platform=='darwin' and action in ('local','previous'):
            raise ValueError('请使用对应架构的 macOS 应用包更换版本')
        if action=='install':
            return self.install(a['tokens'])
        if action=='local':
            return self.local()
        if action=='previous':
            import os
            previous=Path(D.read(self.desk.home/'versions.json',{}).get('previous',''))
            if not previous.is_file() or previous.name!='ExperimentDesk.exe':
                raise ValueError('未找到旧版程序，请使用原安装目录')
            os.startfile(str(previous.parent))
            return dict(path=str(previous.parent))
        if action=='check':
            return self.check(a.get('manual') is True)
        with self.lock:
            prefs = D.read(self.path,{})
            if action=='prefs':
                return prefs.get('auto',True)
            if action=='auto' and type(a['value']) is bool:
                prefs['auto'] = a['value']
            elif action=='skip':
                if self.offers[a['token']][0] is None:
                    raise ValueError('本地包无需跳过')
                _, _, row, key = self.offers[a['token']]
                prefs.setdefault('skip',{})[key] = row['version']
            else:
                raise ValueError('无效的更新操作')
            D.save(self.path,prefs)
            return True

    def projects(self):
        self.desk.reload()
        return [self.desk.project(k) for k in self.desk.cfg['roots']]

    def local(self):
        from tkinter import Tk, filedialog
        root = Tk()
        try:
            root.withdraw()
            selected = filedialog.askopenfilename(parent=root,filetypes=[('便携发行包','*.zip')])
        finally:
            root.destroy()
        if not selected:
            return {}
        package = Path(selected)
        report = U.preview(package,self.projects())
        item = dict(key='desktop',local=True,label='Labfolio',location=str(self.desk.home/'versions'),
                    current=report['current'],version=report['candidate'],
                    summary='本地包 '+str(package)+' SHA-256 '+report['sha256']+' · '+
                            '、'.join(p['project'] for p in report['projects']))
        if not report['compatible']:
            item['error']='不兼容，请核对项目及规划模块'
        else:
            item['token']=secrets.token_urlsafe()
            self.offers[item['token']]=(None,package,report,None)
        return item

    def apply(self, offer):
        import tempfile
        import desk_replace as transaction
        target, digest, row, _ = offer
        if target is None:
            if C.sha256_file(digest)!=row['sha256']:
                raise ValueError('本地包发生变化')
            return '已安装，原程序保留，请从新目录启动 '+str(U.install(digest,self.projects(),row,self.desk.home))
        key, label, base, names, project, entry = target
        def verify():
            self.desk.reload()
            if target not in self.targets() or base.resolve()!=base:
                raise ValueError('部署位置或索引已变更，请重新检查')
            if entry and R.number(row['minimumWorkflow'])>R.number('0.0'):
                workflows={t[4]:t[2] for t in self.targets() if t[0]=='workflow'}
                host=workflows.get(project,workflows.get(None))
                if not host:
                    raise ValueError('未找到所需工作流')
                version,_=R.identify(row['sources'],'workflow',R.fingerprint(host,R.TRIO))
                if R.number(version)<R.number(row['minimumWorkflow']):
                    raise ValueError('工作流版本不兼容')
            actual = R.fingerprint(base,names) if names else program_digest(base)
            if actual!=digest:
                raise ValueError('预览后目标变化，请重新检查')
        verify()
        with tempfile.TemporaryDirectory(dir=self.desk.home) as tmp:
            package = Path(tmp)/'asset.zip'
            package.write_bytes(fetch(row['url'],128_000_000))
            if C.sha256_file(package)!=row['sha256']:
                raise ValueError('更新包校验失败，请重新检查')
            if not names:
                projects = self.projects()
                report = U.preview(package,projects)
                if report['candidate']!=row['version'] or not report['compatible'] or report['projects']!=row['reports']:
                    raise ValueError('软件版本或项目不兼容')
                verify()
                return '已安装，请从新目录启动 '+str(U.install(package,projects,report,self.desk.home))
            transaction.replace(base,names,self.desk.project(project) if entry else None,entry,
                                digest,row,package,verify,self.desk.home)
            return '已核验，重新打开项目或重启宿主后生效'

    def install(self, tokens):
        if not isinstance(tokens,list) or not tokens or len(tokens)!=len(set(tokens)):
            raise ValueError('需要明确选择更新项')
        with self.lock:
            offers = [self.offers[t] for t in tokens]
            if len(tokens)>1 and any(not o[0] or not o[0][0].startswith('skill-') for o in offers):
                raise ValueError('批量确认仅限子 Skill')
            for token in tokens:
                del self.offers[token]
        results = []
        for offer in offers:
            try:
                results.append(dict(status=self.apply(offer),done=True))
            except Exception as exc:
                retry = secrets.token_urlsafe()
                with self.lock:
                    self.offers[retry]=offer
                results.append(dict(status=str(exc) or '更新失败',done=False,token=retry))
        return results
